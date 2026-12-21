import operator
import re
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Query, Request
from pydantic import ConfigDict, Field, StrictBool, model_validator
from sqlalchemy import func, select

from .catalog import joined, summaries
from .common import (
    DB,
    Actor,
    Admin,
    Page,
    Problem,
    audit,
    fmt,
    paginate,
    serialize,
)
from .db import now, write
from .models import (
    Alert,
    Application,
    Fund,
    Library,
    LibraryHistory,
    Rule,
    Snapshot,
    SyncState,
)
from .workflow import Body

router = APIRouter()
METRICS = {
    "max_drawdown": "最大回撤",
    "annualized_volatility": "年化波动率",
    "latest_size_cny": "基金规模（元）",
    "rating": "评级",
}
OPS = {"gt": operator.gt, "gte": operator.ge, "lt": operator.lt, "lte": operator.le, "eq": operator.eq}


class RuleInput(Body):
    model_config = ConfigDict(str_strip_whitespace=True)
    metric_key: Literal["max_drawdown", "annualized_volatility", "latest_size_cny", "rating"]
    comparison: Literal["gt", "gte", "lt", "lte", "eq"]
    threshold: str = Field(min_length=1, max_length=40)
    enabled: StrictBool

    @model_validator(mode="after")
    def valid(self):
        if self.metric_key == "rating":
            if self.comparison != "eq":
                raise ValueError("评级只支持 eq")
        else:
            digits = 2 if self.metric_key == "latest_size_cny" else 6
            if not re.fullmatch(r"[0-9]{1,17}\.[0-9]{" + str(digits) + "}", self.threshold):
                raise ValueError(f"阈值须为非负数，保留 {digits} 位小数")
            if self.metric_key == "max_drawdown" and Decimal(self.threshold) > 1:
                raise ValueError("回撤不能超过1")
        return self


class EditRule(RuleInput):
    version: int = Field(ge=1, strict=True)


def rule_data(r):
    return dict(
        **serialize(r, "rule_id", "enabled", "version", "updated_at", "retired_at", "comparison"),
        metric_key=r.metric,
        threshold=r.rating_value
        if r.metric == "rating"
        else fmt(r.threshold, 2 if r.metric == "latest_size_cny" else 6),
    )


def change(db, user, r, body, action):
    before = label(r) if r.rule_id else "新建"
    if body:
        r.metric, r.comparison, r.enabled = body.metric_key, body.comparison, body.enabled
        r.rating_value = body.threshold if r.metric == "rating" else None
        r.threshold = 0 if r.rating_value else Decimal(body.threshold)
    else:
        r.retired_at = now()
        r.enabled = False
    r.updated_at = now()
    r.version = (r.version or 0) + 1
    db.add(r)
    db.flush()
    audit(db, user, action, "rule", r.rule_id, f"{before} → {label(r)}")
    return rule_data(r)


def label(r):
    return f"v{r.version} {METRICS[r.metric]} {r.comparison} {rule_data(r)['threshold']} {'启用' if r.enabled else '停用'}"


def locked(db, key, version):
    r = db.get(Rule, key, with_for_update=True)
    if not r or r.retired_at:
        raise Problem(404, "规则不存在或已归档")
    if r.version != version:
        raise Problem(409, "规则已变更，请刷新后操作")
    return r


@router.get("/alert-rules")
def rules(db: DB, user: Admin, paging: Page, enabled: bool | None = None):
    q = select(Rule).where(Rule.retired_at.is_(None))
    if enabled is not None:
        q = q.filter_by(enabled=enabled)
    return paginate(db, q.order_by(Rule.updated_at.desc(), Rule.rule_id), paging, rule_data)


@router.post("/alert-rules", status_code=201)
def create_rule(db: DB, user: Admin, body: RuleInput):
    with write(db):
        return change(db, user, Rule(), body, "rule_created")


@router.put("/alert-rules/{rule_id}")
def edit_rule(rule_id: str, db: DB, user: Admin, body: EditRule):
    with write(db):
        return change(db, user, locked(db, rule_id, body.version), body, "rule_updated")


@router.delete("/alert-rules/{rule_id}")
def remove_rule(rule_id: str, db: DB, user: Admin, version: int = Query(ge=1)):
    with write(db):
        return change(db, user, locked(db, rule_id, version), None, "rule_retired")


def scan(db):
    day = db.get(SyncState, 1, with_for_update=True).data_date
    if not day:
        raise Problem(503, "暂无已发布数据")
    rules = db.scalars(
        select(Rule).filter_by(enabled=True, retired_at=None).order_by(Rule.rule_id).with_for_update()
    ).all()
    members = db.execute(
        select(Library, Fund, Snapshot)
        .join(Fund, Fund.fund_id == Library.fund_id)
        .outerjoin(Snapshot, Snapshot.fund_id == Library.fund_id)
        .order_by(Library.fund_id)
        .with_for_update()
    ).all()
    active = set(
        db.scalars(select(Alert.active_key).where(Alert.resolved_at.is_(None)).with_for_update())
    )
    created = 0
    for entry, f, s in members:
        for r in rules:
            key = f.fund_id + ":" + r.rule_id
            if key in active:
                continue
            if r.metric == "rating":
                value = f.rating
                threshold = r.rating_value
            else:
                if not s or s.as_of_date != day:
                    continue
                value = (
                    (s.metrics or {}).get(r.metric)
                    if r.metric == "annualized_volatility"
                    else getattr(s, r.metric, None)
                )
                if value is None:
                    continue
                value = Decimal(value)
                threshold = r.threshold
            if value is None or not OPS[r.comparison](value, threshold):
                continue
            risk = r.metric in ("max_drawdown", "annualized_volatility")
            actual = (
                value if r.metric == "rating" else fmt(value, 2 if r.metric == "latest_size_cny" else 6)
            )
            evidence = dict(
                metric_key=r.metric,
                comparison=r.comparison,
                threshold=rule_data(r)["threshold"],
                actual_value=actual,
                version=r.version,
                period_start=str(s.period_start) if risk and s.period_start else None,
                period_end=str(s.period_end)
                if risk and s.period_end
                else (
                    str(s.latest_size_date)
                    if r.metric == "latest_size_cny" and s.latest_size_date
                    else None
                ),
                data_date=str(day),
            )
            db.add(
                Alert(
                    fund_id=f.fund_id,
                    rule_id=r.rule_id,
                    library_entry_id=entry.library_entry_id,
                    reason=f"{METRICS[r.metric]} {actual} 触发规则 {r.comparison} {evidence['threshold']}",
                    active_key=key,
                    evidence=evidence,
                )
            )
            created += 1
    db.flush()
    return dict(created=created, active=len(active) + created, data_date=day)


@router.post("/alerts/scan")
def trigger(db: DB, user: Admin):
    with write(db):
        result = scan(db)
        audit(
            db,
            user,
            "alerts_scanned",
            "sync_state",
            "1",
            f"扫描在库基金，新增 {result['created']} 条预警",
        )
        return result


def alert_data(db, user, a):
    q = select(Application).filter_by(alert_id=a.alert_id)
    if user.role != "admin":
        q = q.filter_by(applicant_id=user.user_id)
    app = db.scalar(q.order_by(Application.created_at.desc(), Application.application_id).limit(1))
    item = serialize(a)
    del item["active_key"]
    return dict(
        **item,
        fund_name=db.get(Fund, a.fund_id).fund_name,
        status="resolved" if a.resolved_at else "active",
        exit_application_id=app.application_id if app else None,
    )


@router.get("/alerts")
def alerts(
    db: DB,
    user: Actor,
    paging: Page,
    status: str | None = None,
    rule_id: str | None = None,
    fund_id: str | None = None,
):
    q = select(Alert)
    if status:
        q = q.where(
            Alert.resolved_at.is_(None) if status == "active" else Alert.resolved_at.is_not(None)
        )
    if rule_id:
        q = q.filter_by(rule_id=rule_id)
    if fund_id:
        q = q.filter_by(fund_id=fund_id)
    return paginate(
        db,
        q.order_by(Alert.triggered_at.desc(), Alert.alert_id),
        paging,
        lambda a: alert_data(db, user, a),
    )


@router.get("/alerts/{alert_id}")
def alert(alert_id: str, db: DB, user: Actor):
    a = db.get(Alert, alert_id)
    if not a:
        raise Problem(404, "未找到预警")
    return alert_data(db, user, a)


class Resolution(Body):
    model_config = ConfigDict(str_strip_whitespace=True)
    resolution_note: str = Field(min_length=1, max_length=2000)


@router.post("/alerts/{alert_id}/resolve")
def resolve(alert_id: str, body: Resolution, db: DB, user: Admin):
    with write(db):
        a = db.get(Alert, alert_id, with_for_update=True)
        if not a:
            raise Problem(404, "未找到预警")
        if a.resolved_at:
            raise Problem(409, "预警已解除")
        a.resolved_at, a.resolved_by, a.resolution_note, a.active_key = (
            now(),
            user.user_id,
            body.resolution_note,
            None,
        )
        audit(db, user, "alert_resolved", "alert", alert_id, "预警已解除")
        return alert_data(db, user, a)


def entries(db, user, request, q, paging):
    page, size = paging
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    batch = db.scalars(
        q.order_by(LibraryHistory.entered_at.desc(), LibraryHistory.library_entry_id)
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    ids = [b.fund_id for b in batch]
    funds = summaries(db, request, db.execute(joined(user).where(Fund.fund_id.in_(ids))).all())
    lookup = {f["fund_id"]: f for f in funds}
    counts = dict(
        db.execute(
            select(Alert.library_entry_id, func.count())
            .where(Alert.fund_id.in_(ids), Alert.resolved_at.is_(None))
            .group_by(Alert.library_entry_id)
        ).all()
    )
    items = []
    for b in batch:
        a = db.get(Application, b.application_id) if b.application_id else None
        visible = user.role == "admin" or (a and a.applicant_id == user.user_id)
        out = db.get(Application, b.exit_application_id) if b.exit_application_id else None
        items.append(
            dict(
                **serialize(b, "library_entry_id", "entered_at", "exited_at"),
                fund=lookup[b.fund_id],
                application_id=b.application_id if visible else None,
                applicant_id=a.applicant_id if visible and a else None,
                reviewer_id=a.reviewer_id if visible and a else None,
                due_diligence=b.due_diligence if visible else None,
                active_alert_count=counts.get(b.library_entry_id, 0),
                exit_application_id=b.exit_application_id
                if user.role == "admin" or (out and out.applicant_id == user.user_id)
                else None,
            )
        )
    return dict(items=items, page=page, page_size=size, total=total)


@router.get("/fund-library")
def library(
    db: DB,
    user: Actor,
    request: Request,
    paging: Page,
    fund_id: str | None = None,
    keyword: str | None = None,
    has_alert: bool | None = None,
):
    q = select(LibraryHistory).join(Fund).where(LibraryHistory.exited_at.is_(None))
    if fund_id:
        q = q.where(Fund.fund_id == fund_id)
    if keyword:
        q = q.where(
            Fund.fund_name.contains(keyword.strip(), autoescape=True)
            | Fund.fund_code.contains(keyword.strip(), autoescape=True)
        )
    if has_alert is not None:
        hit = (
            select(Alert.alert_id)
            .where(
                Alert.library_entry_id == LibraryHistory.library_entry_id, Alert.resolved_at.is_(None)
            )
            .exists()
        )
        q = q.where(hit if has_alert else ~hit)
    return entries(db, user, request, q, paging)


@router.get("/fund-library/history")
def history(db: DB, user: Actor, request: Request, paging: Page, fund_id: str | None = None):
    q = select(LibraryHistory)
    if fund_id:
        q = q.filter_by(fund_id=fund_id)
    return entries(db, user, request, q, paging)


@router.get("/fund-library/{library_entry_id}")
def entry(library_entry_id: str, db: DB, user: Actor, request: Request):
    data = entries(
        db, user, request, select(LibraryHistory).filter_by(library_entry_id=library_entry_id), (1, 1)
    )
    if not data["items"]:
        raise Problem(404, "在库记录不存在")
    return data["items"][0]
