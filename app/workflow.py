import secrets
from datetime import date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, select, update

from .common import (
    DB,
    Actor,
    Admin,
    Page,
    Problem,
    Researcher,
    audit,
    digest,
    fund_or_404,
    matches,
    paginate,
    serialize,
)
from .db import now, uid, write
from .models import (
    Alert,
    Application,
    Audit,
    Library,
    LibraryHistory,
    SessionToken,
    User,
)

router = APIRouter()


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Body):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)


def identity(user):
    return serialize(user, "user_id", "display_name", "role")


@router.post("/auth/login")
def login(body: Login, request: Request, response: Response, db: DB):
    # Password verification is CPU-bound. Release the read connection before doing it.
    with request.app.state.db() as lookup:
        candidate = lookup.scalar(select(User).filter_by(username=body.username))
    if not matches(candidate, body.password):
        raise Problem(401, "用户名或密码不正确")

    token = secrets.token_urlsafe(32)
    previous = request.cookies.get("fund_session")
    with write(db):
        # A rename, password change or deletion during verification invalidates this login.
        user = db.get(User, candidate.user_id, with_for_update=True)
        if not user or user.username != candidate.username or user.password_hash != candidate.password_hash:
            raise Problem(401, "用户名或密码不正确")
        if previous:
            db.execute(delete(SessionToken).filter_by(digest=digest(previous)))
        # Avoid a range DELETE (InnoDB gap locks) on every new session.
        expired = db.scalars(
            select(SessionToken.digest).where(SessionToken.expires_at <= now()).limit(100)
        ).all()
        if expired:
            db.execute(delete(SessionToken).where(SessionToken.digest.in_(expired)))
        db.add(
            SessionToken(
                digest=digest(token), user_id=user.user_id, expires_at=now() + timedelta(hours=8)
            )
        )
    response.set_cookie(
        "fund_session",
        token,
        max_age=28800,
        httponly=True,
        samesite="strict",
        secure=request.app.state.secure,
    )
    return identity(user)


@router.get("/auth/me")
def me(user: Actor):
    return identity(user)


@router.post("/auth/logout")
def logout(user: Actor, request: Request, response: Response, db: DB):
    with write(db):
        db.execute(delete(SessionToken).filter_by(digest=digest(request.cookies["fund_session"])))
    response.delete_cookie(
        "fund_session", httponly=True, samesite="strict", secure=request.app.state.secure
    )
    return {"completed": True}


class Apply(Body):
    model_config = ConfigDict(str_strip_whitespace=True)
    alert_id: str | None = Field(None, min_length=1, max_length=64)
    library_entry_id: str | None = Field(None, min_length=1, max_length=64)
    fund_id: str = Field(min_length=1)
    request_type: Literal["entry", "exit"]
    reason: str = Field(min_length=1, max_length=2000)
    due_diligence: str | None = Field(None, max_length=10000)

    @model_validator(mode="after")
    def check(self):
        if self.request_type == "entry" and (self.alert_id or self.library_entry_id):
            raise Problem(422, "仅出库申请允许关联预警和在库记录")
        self.due_diligence = (self.due_diligence or "").strip() or None
        if not self.reason:
            raise Problem(422, "请填写申请理由", details=[dict(field="reason", reason="不可为空")])
        if self.request_type == "entry" and not self.due_diligence:
            raise Problem(
                422, "入库必须填写尽调摘要", details=[dict(field="due_diligence", reason="入库必填")]
            )
        return self


class Decision(Body):
    decision: Literal["approved", "rejected"]
    model_config = ConfigDict(str_strip_whitespace=True)
    comment: str = Field(max_length=2000)

    @model_validator(mode="after")
    def check(self):
        if self.decision == "rejected" and not self.comment:
            raise Problem(422, "驳回必须填写原因", details=[dict(field="comment", reason="驳回必填")])
        return self


def application_data(a):
    result = serialize(a)
    del result["pending_fund"]
    return result


def eligibility(db, fund, kind):
    member = db.scalar(select(Library).filter_by(fund_id=fund.fund_id).with_for_update())
    if kind == "entry" and fund.is_complex:
        raise Problem(409, fund.complexity_reason or "复杂产品禁止入库", "COMPLEX_FUND_FORBIDDEN")
    if kind == "entry" and (not fund.fund_type or fund.is_complex is None):
        raise Problem(503, "分类或复杂性未核验，暂不能入库")
    if kind == "entry" and member:
        raise Problem(409, "基金已在库")
    if kind == "exit" and not member:
        raise Problem(409, "基金不在库")
    return member


@router.post("/library-applications", status_code=201)
def submit(body: Apply, db: DB, user: Researcher):
    with write(db):
        fund = fund_or_404(db, body.fund_id, True)
        member = eligibility(db, fund, body.request_type)
        if member:
            if body.library_entry_id and member.library_entry_id != body.library_entry_id:
                raise Problem(409, "在库批次已变更")
            body.library_entry_id = member.library_entry_id
            if body.alert_id:
                alert = db.get(Alert, body.alert_id, with_for_update=True)
                if (
                    not alert
                    or alert.fund_id != fund.fund_id
                    or alert.library_entry_id != member.library_entry_id
                    or alert.resolved_at
                ):
                    raise Problem(409, "预警与当前在库基金不匹配或已解除")
        if db.scalar(select(Application).filter_by(pending_fund=fund.fund_id)):
            raise Problem(409, "该基金已有待审批申请")
        a = Application(**body.model_dump(), pending_fund=fund.fund_id, applicant_id=user.user_id)
        db.add(a)
        db.flush()
        audit(
            db,
            user,
            "application_submitted",
            "application",
            a.application_id,
            "提交入库申请" if a.request_type == "entry" else "提交出库申请",
        )
    return application_data(a)


@router.get("/library-applications")
def applications(
    user: Actor,
    db: DB,
    paging: Page,
    fund_id: str | None = None,
    status: Literal["pending", "approved", "rejected"] | None = None,
    request_type: Literal["entry", "exit"] | None = None,
):
    q = select(Application)
    if user.role != "admin":
        q = q.filter_by(applicant_id=user.user_id)
    if fund_id:
        q = q.filter_by(fund_id=fund_id)
    if status:
        q = q.filter_by(status=status)
    if request_type:
        q = q.filter_by(request_type=request_type)
    return paginate(
        db,
        q.order_by(Application.created_at.desc(), Application.application_id),
        paging,
        application_data,
    )


@router.get("/library-applications/{application_id}")
def detail(application_id: str, db: DB, user: Actor):
    a = db.get(Application, application_id)
    if not a or (user.role != "admin" and a.applicant_id != user.user_id):
        raise Problem(404, "申请不存在")
    return application_data(a)


@router.post("/library-applications/{application_id}/decision")
def decide(application_id: str, body: Decision, db: DB, user: Admin):
    with write(db):
        a = db.scalar(select(Application).filter_by(application_id=application_id).with_for_update())
        if not a:
            raise Problem(404, "申请不存在")
        if a.applicant_id == user.user_id:
            raise Problem(403, "不能审批自己的申请")
        if a.status != "pending":
            raise Problem(409, "申请已处理，请刷新")
        if body.decision == "approved":
            fund = fund_or_404(db, a.fund_id, True)
            member = eligibility(db, fund, a.request_type)
            if a.request_type == "entry":
                a.library_entry_id = uid()
                entry = dict(
                    library_entry_id=a.library_entry_id,
                    fund_id=a.fund_id,
                    application_id=a.application_id,
                    due_diligence=a.due_diligence,
                    entered_at=now(),
                )
                db.add_all([Library(**entry), LibraryHistory(**entry)])
            else:
                if member.library_entry_id != a.library_entry_id:
                    raise Problem(409, "在库批次已变更")
                record = db.get(LibraryHistory, a.library_entry_id, with_for_update=True)
                if not record or record.exited_at:
                    raise Problem(409, "在库记录异常")
                record.exit_application_id = a.application_id
                record.exited_at = now()
                db.delete(member)
                db.execute(
                    update(Alert)
                    .where(Alert.fund_id == a.fund_id, Alert.resolved_at.is_(None))
                    .values(
                        resolved_at=now(),
                        resolved_by=user.user_id,
                        resolution_note="出库审批通过",
                        active_key=None,
                    )
                )
        a.status, a.pending_fund = body.decision, None
        a.reviewer_id, a.decision_comment, a.decided_at = user.user_id, body.comment, now()
        audit(
            db,
            user,
            "application_" + a.status,
            "application",
            a.application_id,
            ("通过" if a.status == "approved" else "驳回")
            + ("入库申请" if a.request_type == "entry" else "出库申请"),
        )
    return application_data(a)


@router.get("/audit-logs")
def audits(
    db: DB,
    user: Admin,
    paging: Page,
    action: Literal[
        "application_submitted",
        "application_approved",
        "application_rejected",
        "rule_updated",
        "rule_created",
        "rule_retired",
        "alerts_scanned",
        "alert_resolved",
        "sync_requested",
    ]
    | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
):
    if start_date and end_date and start_date > end_date:
        raise Problem(400, "起始日期不能晚于结束日期")
    q = select(Audit)
    if action:
        q = q.filter_by(action=action)
    if start_date and start_date > date.min:
        q = q.where(Audit.created_at >= datetime.combine(start_date, time.min) - timedelta(hours=8))
    if end_date and end_date < date.max:
        q = q.where(Audit.created_at < datetime.combine(end_date, time.min) + timedelta(hours=16))
    return paginate(db, q.order_by(Audit.created_at.desc(), Audit.log_id), paging)
