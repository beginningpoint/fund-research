"""默认临时 SQLite；T4_TEST_DATABASE_URL 只能用于独立的一次性测试库。"""

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator as Validator
from openapi_spec_validator import OpenAPIV31SpecValidator

from app import operations
from app.db import database
from app.main import ROOT, create_app
from app.models import Job, Library, SyncState
from app.seed import seed


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    url = (
        os.getenv("T4_TEST_DATABASE_URL")
        or "sqlite:///" + (tmp_path_factory.mktemp("t4") / "test.sqlite").as_posix()
    )
    factory = database(url)
    seed(factory)
    app = create_app(factory)
    yield app
    factory.kw["bind"].dispose()


def validate(spec, schema, value):
    Validator(
        {"components": spec["components"], **schema}, format_checker=Validator.FORMAT_CHECKER
    ).validate(value)


def test_contract(service):
    spec = service.openapi()
    with TestClient(service) as client:
        assert client.get("/openapi.json").json() == spec
        assert "/_swagger/swagger-ui-bundle.js" in client.get("/docs").text
        assert client.get("/_swagger/swagger-ui-bundle.js").status_code == 200
    OpenAPIV31SpecValidator(spec).validate()
    examples = json.loads((ROOT / "docs/api/examples.json").read_text(encoding="utf-8"))
    for e in examples["operations"]:
        op = spec["paths"][e["path"].removeprefix("/api/v1")][e["method"].lower()]
        assert op["operationId"] == e["operation_id"]
        if e["request_body"] is not None:
            media = op["requestBody"]["content"]["application/json"]
            assert media["example"] == e["request_body"]
            validate(spec, media["schema"], e["request_body"])
        media = op["responses"][str(e["success_status"])]["content"]["application/json"]
        assert media["examples"]["synthetic"]["value"] == e["response"]
        validate(spec, media["schema"], e["response"])


def test_workflow(service):
    spec = service.openapi()
    covered = set()

    def call(c, method, path, status=200, body=None):
        response = c.request(method, "/api/v1" + path, json=body)
        assert response.status_code == status, (path, response.text[:500])
        template = next(
            k for k in spec["paths"] if re.fullmatch(re.sub(r"{[^}]+}", "[^/]+", k), path.split("?")[0])
        )
        op = spec["paths"][template][method.lower()]
        desc = op["responses"][str(status)]
        if "$ref" in desc:
            desc = spec["components"]["responses"][desc["$ref"].split("/")[-1]]
        value = response.json()
        validate(spec, desc["content"]["application/json"]["schema"], value)
        if status < 300:
            covered.add(op["operationId"])
            return value["data"]
        return value["code"]

    r, other, admin = [TestClient(service) for _ in range(3)]
    call(r, "GET", "/funds", 401)
    for c, name in [(r, "researcher"), (other, "researcher2"), (admin, "admin")]:
        call(c, "POST", "/auth/login", body={"username": name, "password": "Demo1234!"})
    assert call(r, "GET", "/auth/me")["role"] == "researcher"
    assert (
        r.post("/api/v1/auth/logout", headers={"Origin": "https://untrusted.invalid"}).status_code == 403
    )
    data = call(r, "GET", "/funds?keyword=0000&manager_id=m2&company_id=c1&max_drawdown=0.900000")
    assert data["total"] == 1 and data["items"][0]["fund_code"] == "000001"
    assert call(r, "GET", "/funds?page=99")["items"] == []
    call(r, "GET", "/funds?max_drawdown=-0.200000", 400)
    call(r, "GET", "/funds?min_size_cny=2.00&max_size_cny=1.00", 400)
    call(r, "GET", "/funds/demo-01/overview?start_date=2026-01-02&end_date=2025-01-02", 400)
    call(r, "GET", "/funds/not-found", 404)
    assert len(call(r, "GET", "/funds/demo-01")["managers"]) == 2
    assert call(r, "GET", "/funds/demo-05")["fund"]["return_1y"] is None
    for key in ("demo-01", "demo-06"):
        for tab in ("overview", "performance", "holdings", "attribution", "announcements"):
            out = call(r, "GET", f"/funds/{key}/{tab}")
            if key == "demo-01" and tab == "performance":
                assert out["period_start"] == "2025-12-18" and float(out["metrics"]["max_drawdown"]) > 0
            if key == "demo-06":
                assert out["meta"]["data_status"] != "ready"
    call(r, "GET", "/announcements/n1")
    watch = "/watchlist/demo-01"
    for note in ["跟踪", "更新"]:
        assert call(r, "PUT", watch, body={"note": note})["fund"]["is_watched"]
    assert call(r, "GET", "/watchlist")["total"] == 1
    assert call(other, "GET", "/watchlist")["total"] == 0
    for _ in range(2):
        call(r, "DELETE", watch)
    call(admin, "PUT", watch, 403, {"note": "test"})

    path = "/library-applications"
    entry = dict(fund_id="demo-01", reason="测试理由", request_type="entry", due_diligence="已完成")
    call(r, "POST", path, 422, {**entry, "due_diligence": "   "})
    assert call(r, "POST", path, 409, {**entry, "fund_id": "demo-03"}) == "COMPLEX_FUND_FORBIDDEN"
    a = call(r, "POST", path, 201, entry)
    key = path + "/" + a["application_id"]
    call(other, "GET", key, 404)
    call(r, "GET", key)
    call(other, "POST", path, 409, entry)
    assert call(other, "GET", path)["total"] == 0
    assert call(r, "GET", "/dashboard")["pending_applications"] == []
    assert call(admin, "GET", "/dashboard")["pending_application_count"] == 1
    call(r, "POST", key + "/decision", 403, {"decision": "approved"})
    call(admin, "POST", key + "/decision", 422, {"decision": "rejected", "comment": " "})

    def approve(_):
        return admin.post("/api/v1" + key + "/decision", json={"decision": "approved"}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(approve, range(2))) == [200, 409]
    result = call(admin, "GET", key)
    assert result["status"] == "approved" and result["reviewer_id"] and result["decided_at"]
    call(r, "POST", path, 409, entry)
    for decision in ("rejected", "approved"):
        out = call(r, "POST", path, 201, dict(fund_id="demo-01", reason="出库测试", request_type="exit"))
        result = call(
            admin,
            "POST",
            path + "/" + out["application_id"] + "/decision",
            body=dict(decision=decision, comment="模拟审批"),
        )
        assert result["status"] == decision
    with service.state.db() as db:
        assert not db.get(Library, "demo-01")
    call(r, "GET", "/audit-logs", 403)
    assert call(admin, "GET", "/audit-logs?action=application_approved")["total"] >= 2
    call(r, "POST", "/sync-jobs", 403, {"job_type": "sync"})
    job = call(admin, "POST", "/sync-jobs", 202, {"job_type": "sync"})
    jp = "/sync-jobs/" + job["job_id"]
    assert call(admin, "GET", jp)["status"] == "succeeded"
    assert call(admin, "GET", jp + "/logs")["total"] >= 2
    assert call(r, "GET", "/sync-status")["active_job_id"] is None
    call(r, "POST", "/auth/logout")
    call(r, "GET", "/auth/me", 401)
    assert covered == {op["operationId"] for group in spec["paths"].values() for op in group.values()}


def test_failed_publication(service, monkeypatch):
    db = service.state.db

    def fail(*args):
        raise RuntimeError("不得回显的内部详情")

    monkeypatch.setattr(operations, "refresh", fail)
    admin = TestClient(service)
    admin.post("/api/v1/auth/login", json={"username": "admin", "password": "Demo1234!"})
    with db() as session:
        before = session.get(SyncState, 1).last_success_at
    job = admin.post("/api/v1/sync-jobs", json={"job_type": "recompute"}).json()["data"]
    with db() as session:
        row = session.get(Job, job["job_id"])
        assert row.status == "failed" and "内部详情" not in row.error_message
        state = session.get(SyncState, 1)
        assert state.last_success_at == before and not state.active_job_id
