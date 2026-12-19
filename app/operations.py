import logging
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Request
from sqlalchemy import func, select

from .analytics import refresh
from .common import (
    DB,
    Actor,
    Admin,
    Page,
    Problem,
    audit,
    fmt,
    meta,
    paginate,
    publication,
    serialize,
    shanghai_today,
)
from .db import now, write
from .models import (
    Alert,
    Application,
    Benchmark,
    Fund,
    Job,
    JobLog,
    Library,
    Nav,
    Quote,
    Rule,
    Snapshot,
    SyncState,
)
from .workflow import Body, application_data

router = APIRouter()


@router.get("/dashboard")
def dashboard(db: DB, user: Actor):
    day = publication(db)
    distribution = db.execute(
        select(Fund.fund_type, func.count())
        .join(Library)
        .group_by(Fund.fund_type)
        .order_by(Fund.fund_type)
    ).all()
    total = sum(n for _, n in distribution)
    counts = {}
    for key, n in distribution:
        counts[key or "other"] = counts.get(key or "other", 0) + n
    active = Alert.resolved_at.is_(None)
    latest = db.execute(
        select(Alert, Fund.fund_name)
        .join(Fund)
        .where(active)
        .order_by(Alert.triggered_at.desc(), Alert.alert_id)
        .limit(5)
    )
    pending_count, pending = 0, []
    if user.role == "admin":
        pending_count = db.scalar(
            select(func.count()).select_from(Application).filter_by(status="pending")
        )
        pending = [
            application_data(a)
            for a in db.scalars(
                select(Application)
                .filter_by(status="pending")
                .order_by(Application.created_at.desc(), Application.application_id)
                .limit(5)
            )
        ]
    benchmarks = []
    for b in db.scalars(select(Benchmark).order_by(Benchmark.benchmark_id)):
        pair = (
            db.scalars(
                select(Quote)
                .filter_by(benchmark_id=b.benchmark_id)
                .where(Quote.trade_date <= day)
                .order_by(Quote.trade_date.desc())
                .limit(2)
            ).all()
            if day
            else []
        )
        if pair:
            benchmarks.append(
                dict(
                    benchmark_id=b.benchmark_id,
                    name=b.name,
                    date=pair[0].trade_date,
                    close=fmt(pair[0].close, 4),
                    daily_return=fmt(pair[0].close / pair[1].close - 1) if len(pair) == 2 else None,
                )
            )
    return dict(
        meta=meta(day, [] if benchmarks else ["benchmarks"]),
        covered_fund_count=db.scalar(select(func.count()).select_from(Fund)),
        library_fund_count=total,
        active_alert_count=db.scalar(select(func.count()).select_from(Alert).where(active)),
        pending_application_count=pending_count,
        pending_applications=pending,
        latest_alerts=[
            dict(**serialize(a, "alert_id", "fund_id", "reason", "triggered_at"), fund_name=name)
            for a, name in latest
        ],
        asset_distribution=[
            dict(asset_type=k, fund_count=n, weight=fmt(Decimal(n) / total)) for k, n in counts.items()
        ],
        benchmarks=benchmarks,
    )


def scan(db):
    rules = db.scalars(select(Rule).filter_by(enabled=True)).all()
    existing = set(
        db.execute(select(Alert.rule_id, Alert.fund_id).where(Alert.resolved_at.is_(None))).all()
    )
    for snap in db.scalars(
        select(Snapshot).join(Library, Library.fund_id == Snapshot.fund_id).with_for_update()
    ):
        for rule in rules:
            if rule.metric == "max_drawdown":
                hit = snap.max_drawdown is not None and snap.max_drawdown > rule.threshold
                reason = "最大回撤超过阈值"
            elif rule.metric == "latest_size_cny":
                hit = snap.latest_size_cny is not None and snap.latest_size_cny < rule.threshold
                reason = "基金规模低于下限"
            else:
                continue
            if hit and (rule.rule_id, snap.fund_id) not in existing:
                db.add(Alert(rule_id=rule.rule_id, fund_id=snap.fund_id, reason=reason))


class JobRequest(Body):
    job_type: Literal["sync", "recompute"]


def log(db, key, message, level="info"):
    db.add(JobLog(job_id=key, level=level, message=message))


def run_job(factory, key):
    try:
        with factory.begin() as db:
            job = db.get(Job, key, with_for_update=True)
            if not job or job.status != "queued":
                return
            job.status, job.started_at, job.progress_percent = "running", now(), 10
            log(db, key, "开始读取本地行情与已披露规模")
        with factory.begin() as db:
            job = db.get(Job, key)
            state = db.get(SyncState, 1)
            day = state.data_date
            if job.job_type == "sync":
                day = db.scalar(select(func.max(Nav.nav_date)).where(Nav.nav_date <= shanghai_today()))
            if not day or (state.data_date and day < state.data_date):
                raise Problem(503, "没有可发布的新数据，请检查净值入库日期")
            for fund in db.scalars(select(Fund).order_by(Fund.fund_id)):
                refresh(db, fund, day)
            db.flush()
            scan(db)
            job.status, job.progress_percent, job.finished_at, job.data_date = (
                "succeeded",
                100,
                now(),
                day,
            )
            state.data_date, state.last_success_at, state.active_job_id = day, job.finished_at, None
            log(db, key, "快照更新和在库基金预警扫描完成")
    except Exception as exc:
        message = exc.message if isinstance(exc, Problem) else "任务执行失败，已回滚，请检查导入数据"
        logging.error("任务 %s 失败：%s", key, type(exc).__name__)
        with factory.begin() as db:
            state = db.get(SyncState, 1, with_for_update=True)
            if state.active_job_id == key:
                job = db.get(Job, key)
                job.status, job.error_message, job.finished_at = "failed", message, now()
                state.active_job_id = None
                log(db, key, message, "error")


@router.get("/sync-status")
def sync_status(db: DB, user: Actor):
    return serialize(db.get(SyncState, 1), "data_date", "last_success_at", "active_job_id")


@router.post("/sync-jobs", status_code=202)
def enqueue(body: JobRequest, db: DB, user: Admin, request: Request, tasks: BackgroundTasks):
    with write(db):
        state = db.get(SyncState, 1, with_for_update=True)
        if state.active_job_id:
            raise Problem(409, "已有同步或重算任务")
        job = Job(job_type=body.job_type, status="queued", requested_by=user.user_id)
        db.add(job)
        db.flush()
        state.active_job_id = job.job_id
        log(db, job.job_id, "任务入队")
        audit(db, user, "sync_requested", "sync_job", job.job_id, "提交同步或重算任务")
    tasks.add_task(run_job, request.app.state.db, job.job_id)
    return serialize(job)


@router.get("/sync-jobs/{job_id}")
def job_detail(job_id: str, db: DB, user: Admin):
    job = db.get(Job, job_id)
    if not job:
        raise Problem(404, "任务不存在")
    return serialize(job)


@router.get("/sync-jobs/{job_id}/logs")
def job_logs(job_id: str, db: DB, user: Admin, paging: Page):
    if not db.get(Job, job_id):
        raise Problem(404, "任务不存在")
    return paginate(
        db,
        select(JobLog).filter_by(job_id=job_id).order_by(JobLog.created_at.desc(), JobLog.log_id),
        paging,
        lambda x: serialize(x, "log_id", "level", "message", "created_at"),
    )
