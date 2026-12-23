"""MySQL 表定义；所有时间戳存 UTC，业务日期按上海自然日。"""

# Match the checked-in DDL even when MySQL was created with a case-insensitive default.
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy import Column as C
from sqlalchemy import ForeignKey as FK

from .db import Base, now, uid


@event.listens_for(Base.metadata, "before_create")
def set_options(metadata, connection, **kwargs):
    if connection.dialect.name == "mysql":
        for table in metadata.tables.values():
            table.dialect_options["mysql"].update(
                engine="InnoDB", charset="utf8mb4", collate="utf8mb4_bin"
            )


ID = String(64)
RATE = Numeric(20, 10)
CNY = Numeric(22, 2)
PRICE = Numeric(20, 8)


def pk():
    return C(ID, primary_key=True, default=uid)


def fund_key(primary=False):
    return C(ID, FK("fund.fund_id"), primary_key=primary, nullable=False)


class User(Base):
    __tablename__ = "app_user"
    user_id = pk()
    username = C(String(80), nullable=False, unique=True)
    password_hash = C(String(180), nullable=False)
    display_name = C(String(80), nullable=False)
    role = C(String(20), nullable=False)
    __table_args__ = (CheckConstraint("role IN ('admin','researcher')"),)


class SessionToken(Base):
    __tablename__ = "user_session"
    digest = C(String(64), primary_key=True)
    user_id = C(ID, FK("app_user.user_id"), nullable=False)
    expires_at = C(DateTime, nullable=False, index=True)


class Company(Base):
    __tablename__ = "fund_company"
    company_id = pk()
    name = C(String(120), nullable=False, index=True)
    established_date = C(Date)
    size_cny = C(CNY)
    size_date = C(Date)
    full_name = C(String(200))
    performance = C(JSON)


class Manager(Base):
    __tablename__ = "fund_manager"
    manager_id = pk()
    name = C(String(100), nullable=False, index=True)
    career_start = C(Date)
    education = C(String(100))
    tenure_return = C(RATE)
    representative_ids = C(JSON)


class Benchmark(Base):
    __tablename__ = "benchmark"
    benchmark_id = pk()
    name = C(String(120), nullable=False)


class Fund(Base):
    __tablename__ = "fund"
    fund_id = pk()
    fund_code = C(String(32), unique=True, nullable=False)
    fund_name = C(String(160), nullable=False)
    company_id = C(ID, FK("fund_company.company_id"))
    benchmark_id = C(ID, FK("benchmark.benchmark_id"))
    fund_type = C(String(24), index=True)
    is_listed_etf = C(Boolean, comment="是否场内 ETF，NULL 表示未确认")
    risk_level = C(String(2))
    established_date = C(Date)
    management_fee_rate = C(RATE)
    custody_fee_rate = C(RATE)
    subscription_status = C(String(16), default="unknown", nullable=False)
    redemption_status = C(String(16), default="unknown", nullable=False)
    rating = C(String(40))
    is_complex = C(Boolean, comment="NULL 表示准入分类待核验")
    complexity_reason = C(String(255))
    tags = C(JSON, default=list, nullable=False)
    source_name = C(String(120), nullable=False)
    __table_args__ = (
        CheckConstraint("fund_type IN ('equity','mixed','bond','index_etf','money_market','other')"),
        CheckConstraint("risk_level IN ('R1','R2','R3','R4','R5')"),
        CheckConstraint("management_fee_rate >= 0 AND custody_fee_rate >= 0"),
        CheckConstraint("subscription_status IN ('open','suspended','unknown')"),
        CheckConstraint("redemption_status IN ('open','suspended','unknown')"),
    )


class Tenure(Base):
    __tablename__ = "fund_tenure"
    fund_id = fund_key(True)
    manager_id = C(ID, FK("fund_manager.manager_id"), primary_key=True)
    start_date = C(Date, primary_key=True)
    end_date = C(Date)
    __table_args__ = (Index("ix_manager_active", "manager_id", "end_date"),)


class Nav(Base):
    __tablename__ = "fund_nav"
    fund_id = fund_key(True)
    nav_date = C(Date, primary_key=True)
    unit_nav = C(PRICE, nullable=False)
    adjusted_nav = C(PRICE, nullable=False, comment="分红再投复权净值")
    __table_args__ = (CheckConstraint("unit_nav > 0 AND adjusted_nav > 0"),)


class Quote(Base):
    __tablename__ = "benchmark_quote"
    benchmark_id = C(ID, FK("benchmark.benchmark_id"), primary_key=True)
    trade_date = C(Date, primary_key=True)
    close = C(PRICE, nullable=False)
    open_price = C(PRICE)
    high = C(PRICE)
    low = C(PRICE)
    volume = C(Numeric(22, 2))
    __table_args__ = (CheckConstraint("close > 0"),)


class ETFQuote(Base):
    """Exchange prices, stored independently of the daily fund NAV."""

    __tablename__ = "etf_quote"
    fund_id = fund_key(True)
    trade_date = C(Date, primary_key=True)
    open_price = C(PRICE, nullable=False)
    high = C(PRICE, nullable=False)
    low = C(PRICE, nullable=False)
    close = C(PRICE, nullable=False)
    volume = C(Numeric(22, 2))
    __table_args__ = (
        CheckConstraint("low > 0 AND low <= open_price AND open_price <= high"),
        CheckConstraint("low <= close AND close <= high"),
        CheckConstraint("volume >= 0"),
    )


class Size(Base):
    __tablename__ = "fund_size"
    fund_id = fund_key(True)
    report_date = C(Date, primary_key=True)
    disclosed_at = C(Date, nullable=False)
    size_cny = C(CNY, nullable=False)
    __table_args__ = (CheckConstraint("size_cny >= 0 AND disclosed_at >= report_date"),)


class Snapshot(Base):
    __tablename__ = "fund_snapshot"
    fund_id = fund_key(True)
    nav_date = C(Date)
    unit_nav = C(PRICE)
    daily_return = C(RATE)
    return_1y = C(RATE, index=True)
    return_1m = C(RATE, index=True)
    return_3m = C(RATE, index=True)
    return_6m = C(RATE, index=True)
    return_3y = C(RATE, index=True)
    drawdown_3y = C(RATE, index=True)
    risk_3y = C(JSON)
    windows = C(JSON)
    as_of_date = C(Date)
    calculation_version = C(String(80))
    max_drawdown = C(RATE, index=True)
    latest_size_date = C(Date)
    latest_size_cny = C(CNY, index=True)
    average_size_4q_cny = C(CNY)
    period_start = C(Date)
    period_end = C(Date)
    metrics = C(JSON, nullable=False, default=dict)
    radar = C(JSON, nullable=False, default=dict)
    peer_category = C(String(80))
    peer_count = C(Integer)
    scoring_version = C(String(80))
    external_as_of_date = C(Date, comment="数据组提供的外部指标日期，不随净值刷新")
    __table_args__ = (CheckConstraint("max_drawdown >= 0 AND latest_size_cny >= 0"),)


class Report(Base):
    __tablename__ = "holding_report"
    report_id = pk()
    fund_id = fund_key()
    report_date = C(Date, nullable=False)
    disclosed_at = C(Date, nullable=False)
    asset_allocation = C(JSON, nullable=False, default=list)
    industries = C(JSON, nullable=False, default=list)
    __table_args__ = (
        UniqueConstraint("fund_id", "report_date"),
        CheckConstraint("disclosed_at >= report_date"),
    )


class Holding(Base):
    __tablename__ = "fund_holding"
    report_id = C(ID, FK("holding_report.report_id"), primary_key=True)
    security_code = C(String(40), primary_key=True)
    security_name = C(String(100), nullable=False)
    weight = C(RATE)
    market_value_cny = C(CNY)


class Attribution(Base):
    __tablename__ = "fund_attribution"
    fund_id = fund_key(True)
    period_start = C(Date, primary_key=True)
    period_end = C(Date, primary_key=True)
    model_name = C(String(128), nullable=False)
    model_version = C(String(80))
    selection_score = C(RATE)
    timing_score = C(RATE)
    style_exposures = C(JSON, nullable=False, default=list)
    __table_args__ = (CheckConstraint("period_start <= period_end"),)


class Notice(Base):
    __tablename__ = "announcement"
    announcement_id = pk()
    fund_id = fund_key()
    title = C(String(255), nullable=False)
    published_date = C(Date, nullable=False)
    source_name = C(String(150), nullable=False)
    source_url = C(String(1000), nullable=False)
    body_text = C(Text, nullable=False)
    __table_args__ = (Index("ix_notice_date", "fund_id", "published_date"),)


class Watch(Base):
    __tablename__ = "watchlist"
    user_id = C(ID, FK("app_user.user_id"), primary_key=True)
    fund_id = fund_key(True)
    note = C(Text, nullable=False, default="")
    created_at = C(DateTime, nullable=False, default=now)
    updated_at = C(DateTime, nullable=False, default=now)


class Application(Base):
    __tablename__ = "library_application"
    application_id = pk()
    fund_id = fund_key()
    request_type = C(String(10), nullable=False)
    status = C(String(12), nullable=False, default="pending")
    # MySQL UNIQUE permits multiple NULLs; settled applications release the slot.
    pending_fund = C(ID, unique=True)
    alert_id = C(ID, index=True)
    library_entry_id = C(ID, index=True)
    reason = C(Text, nullable=False)
    due_diligence = C(Text)
    applicant_id = C(ID, FK("app_user.user_id"), nullable=False)
    reviewer_id = C(ID, FK("app_user.user_id"))
    decision_comment = C(Text)
    created_at = C(DateTime, nullable=False, default=now)
    decided_at = C(DateTime)
    __table_args__ = (
        Index("ix_app_owner", "applicant_id", "status", "created_at"),
        Index("ix_app_status", "status", "created_at"),
        CheckConstraint("request_type IN ('entry','exit')"),
        CheckConstraint("status IN ('pending','approved','rejected')"),
        CheckConstraint(
            "(status='pending' AND pending_fund IS NOT NULL AND pending_fund=fund_id) OR "
            "(status<>'pending' AND pending_fund IS NULL)"
        ),
        CheckConstraint("reviewer_id IS NULL OR reviewer_id <> applicant_id"),
    )


class Library(Base):
    __tablename__ = "fund_library"
    fund_id = fund_key(True)
    library_entry_id = C(ID, unique=True, nullable=False, default=uid)
    application_id = C(ID, FK("library_application.application_id"), unique=True)
    entered_at = C(DateTime, nullable=False, default=now)
    due_diligence = C(Text, nullable=False)


class LibraryHistory(Base):
    __tablename__ = "library_history"
    library_entry_id = pk()
    fund_id = fund_key()
    application_id = C(ID, FK("library_application.application_id"), unique=True)
    entered_at = C(DateTime, nullable=False)
    due_diligence = C(Text, nullable=False)
    exit_application_id = C(ID, FK("library_application.application_id"), unique=True)
    exited_at = C(DateTime)
    __table_args__ = (Index("ix_history_fund", "fund_id", "entered_at"),)


class Rule(Base):
    __tablename__ = "alert_rule"
    rule_id = pk()
    metric = C(String(48), nullable=False)
    threshold = C(Numeric(25, 8), nullable=False)
    rating_value = C(String(40))
    comparison = C(String(5))
    version = C(Integer, nullable=False, default=1, server_default="1")
    updated_at = C(DateTime, default=now)
    retired_at = C(DateTime)
    enabled = C(Boolean, nullable=False, default=True)


class Alert(Base):
    __tablename__ = "fund_alert"
    alert_id = pk()
    rule_id = C(ID, FK("alert_rule.rule_id"), nullable=False)
    fund_id = fund_key()
    reason = C(String(255), nullable=False)
    triggered_at = C(DateTime, default=now, nullable=False)
    resolved_at = C(DateTime)
    resolved_by = C(ID, FK("app_user.user_id"))
    resolution_note = C(Text)
    library_entry_id = C(ID)
    evidence = C(JSON, comment="触发时的规则版本、阈值、观测值和统计区间")
    active_key = C(String(135), unique=True)
    __table_args__ = (Index("ix_alert_active", "resolved_at", "triggered_at"),)


class Audit(Base):
    __tablename__ = "audit_log"
    log_id = pk()
    actor_id = C(ID, FK("app_user.user_id"))
    actor_name = C(String(80), nullable=False)
    action = C(String(50), nullable=False)
    resource_type = C(String(50), nullable=False)
    resource_id = C(ID, nullable=False)
    summary = C(String(255), nullable=False)
    trace_id = C(ID, index=True)
    created_at = C(DateTime, default=now, nullable=False, index=True)


class Job(Base):
    __tablename__ = "sync_job"
    job_id = pk()
    job_type = C(String(20), nullable=False)
    status = C(String(20), nullable=False)
    progress_percent = C(Integer, nullable=False, default=0)
    data_date = C(Date)
    requested_by = C(ID, FK("app_user.user_id"), nullable=False)
    created_at = C(DateTime, default=now, nullable=False)
    started_at = C(DateTime)
    finished_at = C(DateTime)
    error_message = C(String(240))
    __table_args__ = (
        CheckConstraint("progress_percent BETWEEN 0 AND 100"),
        CheckConstraint("status IN ('queued','running','succeeded','failed')"),
    )


class SyncState(Base):
    __tablename__ = "sync_state"
    id = C(Integer, primary_key=True, autoincrement=False)
    data_date = C(Date)
    last_success_at = C(DateTime)
    active_job_id = C(ID, FK("sync_job.job_id"))
    __table_args__ = (CheckConstraint("id = 1"),)


class JobLog(Base):
    __tablename__ = "sync_log"
    log_id = pk()
    job_id = C(ID, FK("sync_job.job_id"), nullable=False)
    level = C(String(12), nullable=False)
    message = C(String(255), nullable=False)
    created_at = C(DateTime, default=now, nullable=False)
    __table_args__ = (Index("ix_job_time", "job_id", "created_at"),)


class Portfolio(Base):
    __tablename__ = "research_portfolio"
    portfolio_id = pk()
    owner_id = C(ID, FK("app_user.user_id"), nullable=False)
    name = C(String(100), nullable=False)
    description = C(String(500), nullable=False, default="", server_default="")
    criteria = C(JSON, nullable=False)
    data_date = C(Date)
    updated_at = C(DateTime, default=now)
    version = C(Integer, nullable=False, default=1, server_default="1")
    created_at = C(DateTime, default=now, nullable=False)
    __table_args__ = (UniqueConstraint("owner_id", "name"),)


class Member(Base):
    __tablename__ = "portfolio_member"
    portfolio_id = C(ID, FK("research_portfolio.portfolio_id"), primary_key=True)
    fund_id = fund_key(True)
    position = C(Integer, nullable=False)
    snapshot = C(JSON)
    __table_args__ = (UniqueConstraint("portfolio_id", "position"),)


class Diagnosis(Base):
    __tablename__ = "diagnosis_cache"
    fund_id = fund_key(True)
    data_date = C(Date, primary_key=True)
    model_version = C(String(64), primary_key=True)
    result = C(JSON, nullable=False)
    generated_at = C(DateTime, default=now)
    created_at = C(DateTime, default=now, nullable=False)
