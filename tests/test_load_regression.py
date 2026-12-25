from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select

from app import workflow
from app.db import database
from app.main import create_app
from app.models import Nav, SessionToken, User
from app.seed import seed


@pytest.fixture
def service(tmp_path):
    factory = database("sqlite:///" + (tmp_path / "load.sqlite").as_posix())
    seed(factory)
    yield create_app(factory)
    factory.kw["bind"].dispose()


def login(client):
    return client.post("/api/v1/auth/login", json={"username": "researcher", "password": "Demo1234!"})


def test_parallel_verification_and_session_rotation(service, monkeypatch):
    ready = Barrier(3, timeout=10)
    original = workflow.matches

    def synchronized(user, password):
        ready.wait()
        return original(user, password)

    with monkeypatch.context() as patch:
        patch.setattr(workflow, "matches", synchronized)
        clients = [TestClient(service) for _ in range(3)]
        with ThreadPoolExecutor(max_workers=3) as pool:
            assert [r.status_code for r in pool.map(login, clients)] == [200] * 3
    old = clients[0].cookies.get("fund_session")
    assert login(clients[0]).status_code == 200
    stale = TestClient(service)
    stale.cookies.set("fund_session", old)
    assert stale.get("/api/v1/auth/me").status_code == 401
    assert all(c.get("/api/v1/auth/me").status_code == 200 for c in clients)


def test_account_change_during_login(service, monkeypatch):
    original = workflow.matches

    def change(user, password):
        valid = original(user, password)
        with service.state.db.begin() as db:
            db.get(User, user.user_id).username = "renamed"
        return valid

    monkeypatch.setattr(workflow, "matches", change)
    assert login(TestClient(service)).status_code == 401
    with service.state.db() as db:
        assert db.scalar(select(SessionToken.digest)) is None


def test_portrait_matches_tabs_and_reads_prices_once(service):
    c = TestClient(service)
    assert login(c).status_code == 200
    engine = service.state.db.kw["bind"]
    queries = []

    def collect(conn, cursor, statement, params, context, many):
        queries.append(statement.lower())

    url = "/api/v1/funds/demo-01"
    for period in ("1y", "3y"):
        suffix = "?metric_period=" + period
        event.listen(engine, "before_cursor_execute", collect)
        try:
            queries.clear()
            portrait = c.get(url + "/portrait" + suffix).json()["data"]
        finally:
            event.remove(engine, "before_cursor_execute", collect)
        assert sum("adjusted_nav" in sql and "limit" not in sql for sql in queries) == 1
        for tab in ("overview", "performance", "attribution"):
            assert portrait[tab] == c.get(url + "/" + tab + suffix).json()["data"]


def test_trailing_window_uses_last_published_nav_and_prior_trading_day(service):
    # A suspended fund: no trade on the anniversary, and a future NAV is not published.
    with service.state.db.begin() as db:
        for day in ["2022-06-01", "2023-02-24", "2023-03-01", "2024-02-29", "2029-01-01"]:
            db.add(Nav(fund_id="demo-06", nav_date=date.fromisoformat(day), unit_nav=1, adjusted_nav=1))
    c = TestClient(service)
    assert login(c).status_code == 200
    url = "/api/v1/funds/demo-06/overview"
    one = c.get(url + "?metric_period=1y").json()["data"]
    assert [p["date"] for p in one["series"]] == ["2023-02-24", "2023-03-01", "2024-02-29"]
    three = c.get(url + "?metric_period=3y").json()["data"]
    assert three["period_start"] == "2022-06-01"
    custom = c.get(url + "?start_date=2023-02-28&end_date=2023-03-05").json()["data"]
    assert [p["date"] for p in custom["series"]] == ["2023-03-01"]


def test_fund_total_survives_short_full_and_out_of_range_pages(service):
    c = TestClient(service)
    assert login(c).status_code == 200
    for page, size, expected in [(1, 20, 6), (1, 4, 4), (2, 4, 2), (3, 4, 0)]:
        data = c.get("/api/v1/funds", params={"page": page, "page_size": size}).json()["data"]
        assert (data["total"], len(data["items"])) == (6, expected)
    empty = c.get("/api/v1/funds?keyword=999999").json()["data"]
    assert empty["total"] == 0 and empty["items"] == []
