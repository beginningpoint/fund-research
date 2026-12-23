"""明确标注的离线测试数据。禁止向已有业务库混入演示数据。"""

from datetime import date, timedelta
from decimal import Decimal as D
from math import sin

from sqlalchemy import func, select

from .analytics import refresh
from .common import hash_password
from .db import Base, now
from .models import (
    Attribution,
    Benchmark,
    Company,
    ETFQuote,
    Fund,
    Holding,
    Library,
    LibraryHistory,
    Manager,
    Nav,
    Notice,
    Quote,
    Report,
    Rule,
    Size,
    Snapshot,
    SyncState,
    Tenure,
    User,
)
from .operations import scan

DEMO_DAY = date(2026, 12, 18)


def initialize(factory):
    Base.metadata.create_all(factory.kw["bind"])
    with factory.begin() as db:
        if not db.get(SyncState, 1):
            db.add(SyncState(id=1))


def seed_market(db):
    """Only supplement the explicitly synthetic course fixtures, including older demos."""
    etf = db.get(Fund, "demo-04")
    if not etf or etf.source_name != "DEMO" or etf.is_listed_etf is False:
        return
    if etf.is_listed_etf is None:
        etf.is_listed_etf = True
    if not db.scalar(select(ETFQuote.fund_id).filter_by(fund_id=etf.fund_id).limit(1)):
        # Independent simulated market trades, never derived from unit or adjusted NAV.
        for i in range(90):
            day = DEMO_DAY - timedelta(days=i)
            if day.weekday() < 5:
                price = D("1.5300") - D("0.0005") * i
                db.add(
                    ETFQuote(
                        fund_id=etf.fund_id,
                        trade_date=day,
                        open_price=price,
                        high=price + D("0.014"),
                        low=price - D("0.009"),
                        close=price + (D("0.005") if i % 2 else D("-0.003")),
                        volume=240000 + i * 100,
                    )
                )
    benchmark = db.get(Benchmark, "b1")
    if benchmark and benchmark.name == "模拟市场基准":
        for row in db.scalars(
            select(Quote).filter_by(benchmark_id="b1", open_price=None, high=None, low=None, volume=None)
        ):
            row.open_price = row.close - 1
            row.high = row.close + 6
            row.low = row.close - 5
            row.volume = 1200000 + row.trade_date.day * 1000


def seed(factory):
    initialize(factory)
    with factory.begin() as db:
        if db.get(User, "demo-r1") and db.get(Fund, "demo-01"):
            seed_market(db)
            return
        if db.scalar(select(func.count()).select_from(User)) or db.scalar(
            select(func.count()).select_from(Fund)
        ):
            raise RuntimeError("不是空库，拒绝写入演示数据")
        for key, name, label, role in [
            ("demo-r1", "researcher", "演示研究员甲", "researcher"),
            ("demo-r2", "researcher2", "演示研究员乙", "researcher"),
            ("demo-admin", "admin", "演示投委会", "admin"),
        ]:
            db.add(
                User(
                    user_id=key,
                    username=name,
                    display_name=label,
                    password_hash=hash_password("Demo1234!"),
                    role=role,
                )
            )
        db.add_all(
            [
                Company(
                    company_id="c1",
                    name="示例基金管理公司",
                    full_name="示例基金管理有限公司",
                    established_date=date(2010, 1, 1),
                    size_cny=1230000000,
                    size_date=date(2026, 9, 30),
                ),
                Manager(
                    manager_id="m1",
                    name="示例经理甲",
                    career_start=date(2017, 4, 1),
                    education="硕士",
                    representative_ids=["demo-01", "demo-02"],
                    tenure_return=D("0.082"),
                ),
                Manager(
                    manager_id="m2",
                    name="示例经理乙",
                    career_start=date(2024, 1, 1),
                    education="博士",
                    representative_ids=["demo-01"],
                ),
                Benchmark(benchmark_id="b1", name="模拟市场基准"),
            ]
        )
        db.flush()
        days = [
            DEMO_DAY - timedelta(days=i)
            for i in range(1120, -1, -1)
            if (DEMO_DAY - timedelta(days=i)).weekday() < 5
        ]
        db.add_all(
            [Quote(benchmark_id="b1", trade_date=day, close=3000 + i) for i, day in enumerate(days)]
        )
        for i, (name, kind) in enumerate(
            [
                ("成长", "equity"),
                ("稳健", "bond"),
                ("复杂结构", "mixed"),
                ("小规模", "index_etf"),
                ("新成立", "money_market"),
                ("暂无数据", "other"),
            ],
            1,
        ):
            key = f"demo-{i:02d}"
            f = Fund(
                fund_id=key,
                fund_code=f"{i:06d}",
                fund_name="模拟" + name + "基金",
                company_id="c1",
                benchmark_id="b1",
                risk_level="R" + str(min(5, i)),
                fund_type=kind,
                is_listed_etf=i == 4,
                established_date=days[-30] if i == 5 else date(2020, 1, 1),
                management_fee_rate=D("0.012"),
                custody_fee_rate=D("0.0015"),
                rating="A",
                subscription_status="open",
                redemption_status="open",
                is_complex=None if i == 6 else i == 3,
                complexity_reason="模拟结构复杂产品禁止入库" if i == 3 else None,
                tags=["演示", kind],
                source_name="DEMO",
            )
            db.add(f)
            db.flush()
            db.add(Tenure(fund_id=key, manager_id="m1", start_date=f.established_date))
            if i == 1:
                db.add(Tenure(fund_id=key, manager_id="m2", start_date=date(2024, 1, 1)))
            if i == 6:
                continue
            for t, day in enumerate(days):
                if day >= f.established_date and (i != 2 or day >= date(2025, 10, 1)):
                    value = round(1 + t * 0.0005 + 0.012 * i * sin(t / 18), 6)
                    db.add(Nav(fund_id=key, nav_date=day, unit_nav=value, adjusted_nav=value))
            if i != 5:
                for end in [date(2025, 12, 31), date(2026, 3, 31), date(2026, 6, 30), date(2026, 9, 30)]:
                    db.add(
                        Size(
                            fund_id=key,
                            report_date=end,
                            disclosed_at=end + timedelta(days=20),
                            size_cny=30000000 if i == 4 else 200000000 * i,
                        )
                    )
            refresh(db, f, DEMO_DAY)
        seed_market(db)
        sample = db.get(Snapshot, "demo-01")
        sample.scoring_version = "demo-score-v1"
        sample.external_as_of_date = DEMO_DAY
        sample.radar = {
            "return": "72.00",
            "defense": "66.00",
            "stability": "83.00",
            "size": "50.00",
            "experience": "75.00",
        }
        sample.metrics = {**sample.metrics, "sharpe": "0.850000", "peer_percentile": "0.300000"}
        sample.peer_category, sample.peer_count = "模拟股票型", 10
        db.add(
            Report(
                report_id="rp1",
                fund_id="demo-01",
                report_date=date(2026, 9, 30),
                disclosed_at=date(2026, 10, 20),
                asset_allocation=[
                    dict(asset_type="equity", weight="0.850000"),
                    dict(asset_type="cash", weight="0.150000"),
                ],
                industries=[dict(industry_name="模拟行业", weight="0.850000")],
            )
        )
        db.flush()
        db.add(
            Holding(
                report_id="rp1",
                security_code="DEMO.SH",
                security_name="模拟证券",
                weight=D("0.08"),
                market_value_cny=16000000,
            )
        )
        db.add(
            Attribution(
                fund_id="demo-01",
                period_start=date(2025, 12, 18),
                period_end=DEMO_DAY,
                model_name="示例模型 v1",
                model_version="demo-attribution-v1",
                selection_score=D("0.012"),
                timing_score=D("-0.002"),
                style_exposures=[dict(factor="模拟成长", exposure="0.350000")],
            )
        )
        db.add(
            Notice(
                announcement_id="n1",
                fund_id="demo-01",
                title="模拟季报",
                published_date=date(2026, 10, 20),
                source_name="演示数据",
                source_url="https://example.invalid/n1",
                body_text="这是接口联调示例，不是真实基金公告。",
            )
        )
        entry = dict(
            library_entry_id="entry-04",
            fund_id="demo-04",
            due_diligence="模拟在库样本",
            entered_at=now(),
        )
        db.add_all([Library(**entry), LibraryHistory(**entry)])
        db.add(Rule(metric="latest_size_cny", comparison="lt", threshold=50000000))
        state = db.get(SyncState, 1)
        state.data_date, state.last_success_at = DEMO_DAY, now()
        db.flush()
        scan(db)
