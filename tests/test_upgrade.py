"""Test both deployed 0.3 portfolio variants on a private, in-memory database."""

import pytest
from sqlalchemy import create_engine, inspect

from app.migrate import upgrade


@pytest.mark.parametrize("with_description", [False, True])
def test_upgrade_keeps_existing_records(with_description):
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        for table in ("fund", "fund_snapshot", "fund_attribution", "library_history"):
            conn.exec_driver_sql(f"CREATE TABLE {table} (fund_id VARCHAR(64) PRIMARY KEY)")
        conn.exec_driver_sql("CREATE TABLE research_portfolio (portfolio_id VARCHAR(64) PRIMARY KEY)")
        conn.exec_driver_sql("INSERT INTO research_portfolio VALUES ('p1')")
        if with_description:
            conn.exec_driver_sql(
                "ALTER TABLE research_portfolio ADD description VARCHAR(500) DEFAULT ''"
            )
            conn.exec_driver_sql("UPDATE research_portfolio SET description='旧说明'")

    upgrade(engine)
    with engine.begin() as conn:
        description = conn.exec_driver_sql("SELECT description FROM research_portfolio").scalar_one()
        assert description == ("旧说明" if with_description else "")
        conn.exec_driver_sql("UPDATE research_portfolio SET description='第一次升级后编辑'")
        conn.exec_driver_sql("INSERT INTO fund(fund_id,is_listed_etf) VALUES ('fund',1)")
        conn.exec_driver_sql(
            "INSERT INTO etf_quote(fund_id,trade_date,open_price,high,low,close) "
            "VALUES ('fund','2026-12-18',11,12,9,10)"
        )
    upgrade(engine)
    with engine.connect() as conn:
        assert (
            conn.exec_driver_sql("SELECT description FROM research_portfolio").scalar_one()
            == "第一次升级后编辑"
        )
        assert conn.exec_driver_sql("SELECT close FROM etf_quote").scalar_one() == 10
        assert "scoring_version" in {c["name"] for c in inspect(conn).get_columns("fund_snapshot")}
        assert "model_version" in {c["name"] for c in inspect(conn).get_columns("fund_attribution")}
    engine.dispose()
