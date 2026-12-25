import hmac
import secrets
from contextvars import ContextVar
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from hashlib import pbkdf2_hmac, sha256
from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import now
from .models import Audit, Fund, SessionToken, SyncState, User

trace = ContextVar("trace", default=None)
VERSION = "t4-local-v1"


class Problem(Exception):
    def __init__(self, status, message, code=None, details=None):
        self.status = status
        self.message = message
        self.code = (
            code
            or {
                400: "INVALID_ARGUMENT",
                401: "UNAUTHENTICATED",
                403: "FORBIDDEN",
                404: "RESOURCE_NOT_FOUND",
                409: "STATE_CONFLICT",
                422: "VALIDATION_ERROR",
                500: "INTERNAL_ERROR",
                503: "DATA_UNAVAILABLE",
            }[status]
        )
        self.details = details or []


def session(request: Request):
    with request.app.state.db() as db:
        yield db


DB = Annotated[Session, Depends(session)]


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ":" + pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600000).hex()


def matches(user, password):
    actual = hash_password(password, user.password_hash.split(":")[0] if user else None)
    return user is not None and hmac.compare_digest(actual, user.password_hash)


def digest(token):
    return sha256(token.encode()).hexdigest()


def current(request: Request):
    token = request.cookies.get("fund_session", "")
    with request.app.state.db() as db:
        user = db.scalar(
            select(User)
            .join(SessionToken)
            .where(SessionToken.digest == digest(token), SessionToken.expires_at > now())
        )
        if user is None:
            raise Problem(401, "请先登录或重新登录")
        return user


def role(*allowed):
    def permitted(user: User = Depends(current)):
        if user.role not in allowed:
            raise Problem(403, "当前角色无此权限")
        return user

    return permitted


Actor = Annotated[User, Depends(current)]
# Reading research data never grants personal workspace write privileges.
ResearchReader = Annotated[User, Depends(role("researcher", "admin"))]
Admin = Annotated[User, Depends(role("admin"))]
Researcher = Annotated[User, Depends(role("researcher"))]


def audit(db, user, action, resource, key, summary):
    db.add(
        Audit(
            trace_id=trace.get(),
            actor_id=user.user_id,
            actor_name=user.display_name,
            action=action,
            resource_type=resource,
            resource_id=key,
            summary=summary,
        )
    )


def fund_or_404(db, key, lock=False):
    f = db.get(Fund, key, with_for_update=True) if lock else db.get(Fund, key)
    if not f:
        raise Problem(404, "基金不存在")
    return f


def fmt(value, places=6):
    if value is None:
        return None
    value = Decimal(str(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return format(value.copy_abs() if not value else value, "f")


def timestamp(x):
    return x.isoformat(timespec="microseconds") + "Z"


def serialize(obj, *names):
    out = {}
    for name in names or obj.__table__.columns.keys():
        val = getattr(obj, name)
        if isinstance(val, datetime):
            val = timestamp(val)
        elif isinstance(val, date):
            val = val.isoformat()
        out[name] = val
    return out


def shanghai_today():
    return (now() + timedelta(hours=8)).date()


def _publication_state(db):
    # Keep this ORM object alive in this session only. Otherwise SQLAlchemy's
    # weak identity map may reload it for every tab and metadata block.
    state = db.get(SyncState, 1)
    db.info["publication_state"] = state
    return state


def publication(db):
    return _publication_state(db).data_date


def meta(db, missing=(), unavailable=False):
    state = _publication_state(db)
    day = state.data_date
    stamp = timestamp(state.last_success_at) if state.last_success_at else None
    return dict(
        data_date=day,
        as_of_date=day,
        snapshot_id=stamp,
        calculation_version=VERSION if day else None,
        data_status="unavailable" if unavailable else ("partial" if missing else "ready"),
        missing_fields=list(missing),
    )


def page_args(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    return page, page_size


Page = Annotated[tuple[int, int], Depends(page_args)]


def paginate(db, q, paging, render=serialize):
    page, size = paging
    count = db.scalar(select(func.count()).select_from(q.order_by(None).subquery()))
    items = db.scalars(q.limit(size).offset((page - 1) * size))
    return dict(page=page, page_size=size, total=count, items=[render(x) for x in items])
