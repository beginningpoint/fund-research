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
    call(r, "POST", key + "/decision", 403, {"decision": "approved", "comment": ""})
    call(admin, "POST", key + "/decision", 422, {"decision": "rejected", "comment": " "})

    def approve(_):
        return admin.post(
            "/api/v1" + key + "/decision", json={"decision": "approved", "comment": ""}
        ).status_code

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
    # Validate query capabilities used by the workbench, including period consistency.
    custom = call(r, "GET", "/funds/demo-01/performance?start_date=2026-12-14&end_date=2026-12-18")
    assert custom["metric_period"] == "custom" and len(custom["drawdowns"]) == 5
    assert custom["metric_windows"][0]["period_key"] == "custom"
    call(r, "GET", "/funds?junk=1", 400)
    call(r, "GET", "/funds?max_drawdown=1.000001", 400)
    call(r, "GET", "/funds?as_of_date=2025-01-01", 400)
    call(r, "GET", "/funds?min_return_3m=0.300000&max_return_3m=0.100000", 400)
    call(r, "GET", "/funds/demo-01/performance?start_date=2025-12-18", 400)
    call(
        r,
        "GET",
        "/funds/demo-01/performance?metric_period=1y&start_date=2025-12-18&end_date=2026-12-18",
        400,
    )
    options = "?metric_period=3y&sort_by=max_drawdown&sort_order=desc"
    results = call(r, "GET", "/funds" + options)["items"]
    assert results[-1]["max_drawdown"] is None
    assert all(row["metric_period"] == "3y" for row in results)
    three = call(r, "GET", "/funds/demo-01/portrait?metric_period=3y")
    assert three["profile"]["metrics"]["max_drawdown"] == three["performance"]["metrics"]["max_drawdown"]
    assert three["profile"]["metrics"]["return_3y"] is not None
    assert three["holdings"]["top10_concentration"] == "0.080000"
    assert call(r, "GET", "/funds/demo-02?metric_period=3y")["metrics"]["max_drawdown"] is None
    assert call(r, "GET", "/funds/demo-04/kline?period=week")["bars"]
    assert call(admin, "GET", "/benchmarks/b1/kline?period=month")["bars"]
    assert call(r, "GET", "/funds/demo-01/kline")["status"] == "unsupported"
    assert call(r, "GET", "/funds/demo-01/diagnosis")["status"] == "unavailable"
    assert call(r, "GET", "/companies?min_manager_count=2")["items"][0]["fund_count"] == 6
    assert (
        call(r, "GET", "/managers?education=博士&min_managed_size_cny=100.00")["items"][0]["manager_id"]
        == "m2"
    )
    assert call(r, "GET", "/managers?representative_fund_keyword=稳健")["total"] == 1
    comparison = call(r, "POST", "/comparison", body={"fund_ids": ["demo-01", "demo-02"]})
    assert comparison["observation_count"] > 250 and comparison["pairs"][0]["overlap"] is None
    assert set(comparison["series"][0]["normalized_nav"].values()) == {"1.000000"}
    call(r, "POST", "/comparison", 422, {"fund_ids": ["demo-01", "demo-01"]})
    assert call(r, "GET", "/dashboard")["pending_application_count"] is None
    call(r, "POST", path, 503, {**entry, "fund_id": "demo-06"})

    def excel(route):
        from io import BytesIO

        from openpyxl import load_workbook

        resp = r.get("/api/v1" + route)
        assert resp.status_code == 200, resp.text[:200]
        data = list(load_workbook(BytesIO(resp.content)).active.values)
        name = "/funds/export" if route.startswith("/funds/") else "/portfolios/{portfolio_id}/export"
        covered.add(spec["paths"][name]["get"]["operationId"])
        return [x[0] for x in data[1:]]

    assert excel("/funds/export?manager_id=m2&page=2&page_size=1") == ["000001"]
    portfolio = call(
        r, "POST", "/portfolios", 201, {"name": "筛选快照", "criteria": {"manager_id": "m2"}}
    )
    pp = "/portfolios/" + portfolio["portfolio_id"]
    assert portfolio["description"] == ""
    assert call(r, "GET", "/portfolios")["total"] == 1
    assert call(r, "GET", pp)["fund_ids"] == ["demo-01"]
    call(other, "GET", pp, 404)
    call(r, "PUT", pp, body={"fund_ids": ["demo-02", "demo-01"], "version": 1})
    call(r, "PUT", pp, 409, {"name": "覆盖", "version": 1})
    note = "一行说明\n第二行"
    updated = call(r, "PUT", pp, body={"description": "  " + note + "  ", "version": 2})
    assert updated["version"] == 3 and updated["description"] == note
    assert call(r, "GET", "/portfolios")["items"][0]["description"] == note
    call(other, "PUT", pp, 404, {"version": 3, "description": "修改"})
    call(r, "PUT", pp, 409, {"version": 2, "description": ""})
    call(r, "PUT", pp, body={"name": "改名", "version": 3})
    assert call(r, "GET", pp)["description"] == note
    for invalid in (None, "超" * 501):
        call(r, "PUT", pp, 422, {"description": invalid, "version": 4})
    assert call(r, "PUT", pp, body={"version": 4, "description": ""})["description"] == ""
    assert excel(pp + "/export") == ["000002", "000001"]
    selected = call(
        r,
        "POST",
        "/portfolios",
        201,
        {
            "name": "选定基金",
            "fund_ids": ["demo-02"],
            "description": "基" * 500,
        },
    )
    assert selected["description"] == "基" * 500
    call(r, "DELETE", "/portfolios/" + selected["portfolio_id"])
    call(r, "DELETE", pp)
    call(r, "GET", pp, 404)
    history = call(r, "GET", "/fund-library/history?fund_id=demo-01")
    assert history["items"][0]["exited_at"] and history["items"][0]["exit_application_id"]
    current = call(r, "GET", "/fund-library?has_alert=true")["items"][0]
    key = current["library_entry_id"]
    assert call(r, "GET", "/fund-library/" + key)["due_diligence"] is None
    assert call(admin, "GET", "/fund-library/" + key)["due_diligence"]
    assert current["active_alert_count"] == 1
    rules = "/alert-rules"
    call(r, "GET", rules, 403)
    assert call(admin, "GET", rules)["total"] == 1
    body = dict(metric_key="rating", comparison="eq", threshold="A", enabled=True)
    call(admin, "POST", rules, 422, {**body, "comparison": "gte"})
    call(admin, "POST", rules, 422, {**body, "metric_key": "max_drawdown", "threshold": "1.000001"})
    rule = call(admin, "POST", rules, 201, body)
    rid = rule["rule_id"]
    rp = rules + "/" + rid
    assert call(admin, "POST", "/alerts/scan")["created"] == 1
    assert call(admin, "POST", "/alerts/scan")["created"] == 0
    dash = call(admin, "GET", "/dashboard")
    assert dash["active_alert_count"] == 2 and dash["active_alert_fund_count"] == 1
    alert = call(r, "GET", "/alerts?status=active&rule_id=" + rid)["items"][0]
    ap = "/alerts/" + alert["alert_id"]
    call(admin, "PUT", rp, body={**body, "threshold": "B", "version": 1})
    call(admin, "PUT", rp, 409, {**body, "version": 1})
    assert call(r, "GET", ap)["evidence"]["threshold"] == "A"
    call(admin, "DELETE", rp + "?version=2")
    call(r, "POST", ap + "/resolve", 403, {"resolution_note": "跟踪"})
    call(admin, "POST", ap + "/resolve", body={"resolution_note": "已复核"})
    call(admin, "POST", ap + "/resolve", 409, {"resolution_note": "重复"})
    assert call(r, "GET", "/fund-library")["total"] == 1
    logs = call(admin, "GET", "/audit-logs?action=alert_resolved")
    assert logs["items"][0]["trace_id"]
    out = dict(
        fund_id="demo-04",
        reason="预警出库",
        request_type="exit",
        library_entry_id=key,
        alert_id=alert["alert_id"],
    )
    call(r, "POST", path, 409, out)
    live = call(r, "GET", "/alerts?status=active")["items"][0]
    out["alert_id"] = live["alert_id"]
    proposal = call(r, "POST", path, 201, out)
    assert call(other, "GET", "/alerts/" + live["alert_id"])["exit_application_id"] is None
    call(
        admin,
        "POST",
        path + "/" + proposal["application_id"] + "/decision",
        422,
        dict(decision="approved"),
    )
    call(
        admin,
        "POST",
        path + "/" + proposal["application_id"] + "/decision",
        body=dict(decision="approved", comment=""),
    )
    assert call(r, "GET", "/alerts?status=active")["total"] == 0
    assert call(r, "GET", "/fund-library")["total"] == 0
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


def login_as(service, name):
    client = TestClient(service)
    response = client.post("/api/v1/auth/login", json={"username": name, "password": "Demo1234!"})
    assert response.status_code == 200
    return client


def test_admin_read_only(service):
    from app.models import Diagnosis

    paths = ["/companies", "/managers", "/funds/demo-02/diagnosis"]
    public = TestClient(service)
    for path in paths:
        assert public.get("/api/v1" + path).status_code == 401
    with service.state.db.begin() as db:
        day = db.get(SyncState, 1).data_date
        db.add(
            Diagnosis(
                fund_id="demo-02",
                data_date=day,
                model_version="cache-23",
                result={"report_id": "read-23", "due_diligence_summary": "演示摘要"},
            )
        )
    admin = login_as(service, "admin")
    analyst = login_as(service, "researcher")
    for path in paths:
        endpoint = "/api/v1" + path
        response = admin.get(endpoint)
        assert response.status_code == 200
        data = response.json()["data"]
        assert data == analyst.get(endpoint).json()["data"]
        if path.endswith("diagnosis"):
            assert data["cached"] and data["report_id"] == "read-23"
        else:
            assert data["items"]
        assert set(
            service.openapi()["paths"][path.replace("demo-02", "{fund_id}")]["get"]["x-roles"]
        ) == {"admin", "researcher"}
        assert admin.post(endpoint, json={}).status_code in (400, 403, 405)
    assert admin.get("/api/v1/portfolios").status_code == 403
    assert admin.put("/api/v1/watchlist/demo-02", json={"note": "test"}).status_code == 403
    with service.state.db.begin() as db:
        db.delete(db.get(Diagnosis, ("demo-02", day, "cache-23")))


def test_market_contract(service):
    from datetime import date

    from app.models import Benchmark, Quote

    with service.state.db.begin() as db:
        db.add(Benchmark(benchmark_id="bars-test", name="测试指数"))
        db.flush()
        for day, op, hi, lo, close, volume in [
            ("2025-12-31", 11, 14, 9, 12, 0),
            ("2026-01-02", 12, 15, 10, 13, 125),
            ("2026-01-05", 13, 17, 8, 10, None),
            ("2026-02-02", None, None, None, 14, 300),
            ("2026-12-31", 14, 19, 12, 15, 99),
        ]:
            db.add(
                Quote(
                    benchmark_id="bars-test",
                    trade_date=date.fromisoformat(day),
                    open_price=op,
                    high=hi,
                    low=lo,
                    close=close,
                    volume=volume,
                )
            )
    path = "/api/v1/benchmarks/bars-test/kline"
    assert TestClient(service).get(path).status_code == 401
    c = login_as(service, "researcher")
    for qs in [
        "period=year",
        "period=day&period=week",
        "start_date=2026-01-01",
        "start_date=2026-02-01&end_date=2026-01-01",
        "end_date=2026-99-31",
        "unknown=1",
    ]:
        assert c.get(path + "?" + qs).status_code == 400
    for resource in ("funds", "benchmarks"):
        assert c.get(f"/api/v1/{resource}/bad-id/kline").status_code == 404

    def query(period):
        return c.get(
            path, params={"period": period, "start_date": "2025-12-31", "end_date": "2026-12-31"}
        ).json()["data"]

    daily = query("day")
    assert daily["status"] == "partial"
    assert [x["date"] for x in daily["bars"]] == ["2025-12-31", "2026-01-02", "2026-01-05"]
    assert daily["bars"][0]["volume"] == "0.00" and daily["bars"][-1]["volume"] is None
    assert query("week")["bars"][0] == dict(
        period_start="2025-12-31",
        date="2026-01-02",
        open="11.0000",
        high="15.0000",
        low="9.0000",
        close="13.0000",
        volume="125.00",
    )
    monthly = query("month")["bars"]
    assert len(monthly) == 2 and monthly[1]["volume"] is None
    assert monthly[1]["low"] == "8.0000" and monthly[1]["close"] == "10.0000"
    empty = c.get(path + "?start_date=2026-02-02&end_date=2026-02-02").json()["data"]
    assert empty["bars"] == [] and empty["status"] == "unavailable"
    etf = c.get("/api/v1/funds/demo-04/kline?start_date=2026-12-18&end_date=2026-12-18").json()["data"]
    assert etf["status"] == "ready" and etf["instrument_type"] == "etf"
    assert len(etf["bars"]) == 1 and etf["bars"][0]["close"] == "1.5270"


def test_new_nav_retains_external_metrics_and_versions(service, monkeypatch):
    from datetime import date

    from app.models import Attribution, Nav, Snapshot
    from app.seed import DEMO_DAY

    day = date(2026, 12, 21)
    monkeypatch.setattr(operations, "shanghai_today", lambda: day)
    monkeypatch.setenv("SCORING_VERSION", "configured-score")
    monkeypatch.setenv("ATTRIBUTION_MODEL_VERSION", "configured-attribution")
    client = login_as(service, "admin")

    def get(fund, tab):
        response = client.get(f"/api/v1/funds/{fund}/{tab}")
        assert response.status_code == 200
        return response.json()["data"]

    assert get("demo-01", "attribution")["model_version"] == "demo-attribution-v1"
    with service.state.db.begin() as db:
        db.get(Attribution, ("demo-01", date(2025, 12, 18), DEMO_DAY)).model_version = None
        for key in ("demo-01", "demo-05"):
            snap = db.get(Snapshot, key)
            snap.metrics = {
                **snap.metrics,
                "sharpe": 1.234567,
                "peer_percentile": 0,
                "calmar": "999.123456",
            }
            snap.risk_3y = {**snap.risk_3y, "sharpe": "2.000000", "extra": "external"}
            snap.radar = {
                "return": "82.00",
                "defense": "55.00",
                "stability": "79.00",
                "size": "0.00",
                "experience": "69.00",
            }
            snap.peer_count = 32
            snap.peer_category = "测试同类"
            snap.scoring_version = "actual-23" if key == "demo-01" else None
            snap.external_as_of_date = DEMO_DAY
            db.add(Nav(fund_id=key, nav_date=day, unit_nav="1.65", adjusted_nav="1.65"))
    assert get("demo-01", "attribution")["model_version"] == "configured-attribution"
    for job_type in ("sync", "recompute"):
        result = client.post("/api/v1/sync-jobs", json={"job_type": job_type}).json()["data"]
        task = client.get("/api/v1/sync-jobs/" + result["job_id"]).json()["data"]
        assert task["status"] == "succeeded" and task["data_date"] == day.isoformat()
        for key in ("demo-01", "demo-05"):
            profile = get(key, "portrait")
            overview = profile["overview"]
            assert overview["scoring_version"] == (
                "actual-23" if key == "demo-01" else "configured-score"
            )
            assert overview["external_as_of_date"] == DEMO_DAY.isoformat()
            assert overview["peer_percentile"] == "0.000000" and overview["peer_count"] == 32
            assert [x["score"] for x in overview["radar"]] == [
                "82.00",
                "55.00",
                "79.00",
                "0.00",
                "69.00",
            ]
            assert profile["profile"]["fund"]["nav_date"] == day.isoformat()
            assert profile["profile"]["metrics"]["sharpe"] == "1.234567"
            assert profile["performance"]["metrics"]["calmar"] != "999.123456"
            assert get(key, "performance?metric_period=3y")["metrics"]["sharpe"] == "2.000000"
            with service.state.db() as db:
                saved = db.get(Snapshot, key)
                assert saved.risk_3y["extra"] == "external"
                assert saved.metrics["sharpe"] == 1.234567 and saved.metrics["peer_percentile"] == 0
    assert get("demo-05", "performance")["metrics"]["max_drawdown"] is None
    assert get("demo-01", "attribution")["model_version"] is None
