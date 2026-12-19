from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Query, Request
from pydantic import Field
from sqlalchemy import func, select

from .analytics import curve, matrix, risk, shift, trailing, window
from .common import (
    DB,
    Actor,
    Page,
    Problem,
    Researcher,
    fmt,
    fund_or_404,
    meta,
    paginate,
    publication,
    serialize,
    shanghai_today,
)
from .db import now, write
from .models import (
    Attribution,
    Benchmark,
    Company,
    Fund,
    Holding,
    Library,
    Manager,
    Nav,
    Notice,
    Report,
    Snapshot,
    Tenure,
    Watch,
)
from .workflow import Body

router = APIRouter()
MONEY = r"^[0-9]+\.[0-9]{2}$"
RATE = r"^[0-9]+\.[0-9]{6}$"


def summary(f, snap, in_library, watched):
    info = serialize(
        f, "fund_id", "fund_code", "fund_name", "fund_type", "risk_level", "rating", "is_complex"
    )
    snap = snap or Snapshot()
    return dict(
        **info,
        in_library=in_library,
        is_watched=watched,
        nav_date=snap.nav_date,
        unit_nav=fmt(snap.unit_nav, 4),
        daily_return=fmt(snap.daily_return),
        return_1y=fmt(snap.return_1y),
        max_drawdown=fmt(snap.max_drawdown),
        latest_size_cny=fmt(snap.latest_size_cny, 2),
    )


def joined(user):
    return (
        select(Fund, Snapshot, Library.fund_id, Watch)
        .outerjoin(Snapshot, Snapshot.fund_id == Fund.fund_id)
        .outerjoin(Library, Library.fund_id == Fund.fund_id)
        .outerjoin(Watch, (Watch.fund_id == Fund.fund_id) & (Watch.user_id == user.user_id))
    )


def missing(data, prefix=""):
    return [prefix + k for k, v in data.items() if v is None]


def fund_page(db, q, paging, watched=False):
    page, size = paging
    total = db.scalar(select(func.count()).select_from(q.order_by(None).subquery()))
    items, gaps = [], []
    for i, (f, s, l, w) in enumerate(db.execute(q.offset((page - 1) * size).limit(size))):
        item = summary(f, s, l is not None, w is not None)
        if watched:
            item = dict(fund=item, **serialize(w, "note", "created_at", "updated_at"))
        else:
            gaps.extend(missing(item, f"items[{i}]."))
        items.append(item)
    out = dict(items=items, total=total, page=page, page_size=size)
    if not watched:
        out["meta"] = meta(publication(db), gaps)
    return out


@router.get("/funds")
def funds(
    db: DB,
    user: Actor,
    paging: Page,
    keyword: str | None = None,
    fund_type: Literal["equity", "mixed", "bond", "index_etf", "money_market", "other"] | None = None,
    min_age_years: int | None = Query(None, ge=0, le=9999),
    min_size_cny: str | None = Query(None, pattern=MONEY, max_length=23),
    max_size_cny: str | None = Query(None, pattern=MONEY, max_length=23),
    max_management_fee_rate: str | None = Query(None, pattern=RATE, max_length=17),
    max_custody_fee_rate: str | None = Query(None, pattern=RATE, max_length=17),
    min_return_1y: str | None = Query(None, pattern=r"^-?[0-9]+\.[0-9]{6}$", max_length=18),
    max_drawdown: str | None = Query(None, pattern=RATE, max_length=17),
    rating: str | None = None,
    in_library: bool | None = None,
    company_id: str | None = Query(None, min_length=1),
    manager_id: str | None = Query(None, min_length=1),
    sort_by: Literal["fund_code", "latest_size_cny", "return_1y", "max_drawdown"] = "fund_code",
    sort_order: Literal["asc", "desc"] = "asc",
):
    if min_size_cny and max_size_cny and Decimal(min_size_cny) > Decimal(max_size_cny):
        raise Problem(400, "最小规模不能超过最大规模")
    q = joined(user)
    if keyword and keyword.strip():
        term = keyword.strip()
        q = q.where(
            Fund.fund_code.contains(term, autoescape=True)
            | Fund.fund_name.contains(term, autoescape=True)
        )
    for col, val in [(Fund.fund_type, fund_type), (Fund.company_id, company_id), (Fund.rating, rating)]:
        if val is not None:
            q = q.where(col == val)
    if manager_id:
        q = q.where(
            Fund.fund_id.in_(
                select(Tenure.fund_id).where(Tenure.manager_id == manager_id, Tenure.end_date.is_(None))
            )
        )
    if min_age_years is not None:
        q = q.where(
            Fund.established_date <= shift(publication(db) or shanghai_today(), -12 * min_age_years)
        )
    if in_library is not None:
        q = q.where(Library.fund_id.is_not(None) if in_library else Library.fund_id.is_(None))
    for col, val, is_min in [
        (Snapshot.latest_size_cny, min_size_cny, True),
        (Snapshot.latest_size_cny, max_size_cny, False),
        (Fund.management_fee_rate, max_management_fee_rate, False),
        (Fund.custody_fee_rate, max_custody_fee_rate, False),
        (Snapshot.return_1y, min_return_1y, True),
        (Snapshot.max_drawdown, max_drawdown, False),
    ]:
        if val is not None:
            q = q.where(col >= Decimal(val) if is_min else col <= Decimal(val))
    sort = Fund.fund_code if sort_by == "fund_code" else getattr(Snapshot, sort_by)
    q = q.order_by(sort.is_(None), sort.asc() if sort_order == "asc" else sort.desc(), Fund.fund_id)
    return fund_page(db, q, paging)


def metrics(request, values):
    fields = request.app.state.contract["components"]["schemas"]["Metrics"]["properties"]
    data = {k: values.get(k) for k in fields}
    data["recovery_status"] = data["recovery_status"] or "unknown"
    return data


@router.get("/funds/{fund_id}")
def profile(fund_id: str, db: DB, user: Actor, request: Request):
    row = db.execute(joined(user).where(Fund.fund_id == fund_id)).first()
    if not row:
        raise Problem(404, "基金不存在")
    f, s, l, w = row
    s = s or Snapshot()
    company = db.get(Company, f.company_id) if f.company_id else None
    managers = db.execute(
        select(Manager, Tenure)
        .join(Tenure)
        .where(Tenure.fund_id == fund_id, Tenure.end_date.is_(None))
        .order_by(Manager.manager_id)
    )
    data = dict(
        fund=summary(f, s, l is not None, w is not None),
        **serialize(
            f,
            "established_date",
            "subscription_status",
            "redemption_status",
            "tags",
            "complexity_reason",
        ),
        company=serialize(company, "company_id", "name") if company else None,
        managers=[
            dict(manager_id=m.manager_id, name=m.name, start_date=t.start_date) for m, t in managers
        ],
        management_fee_rate=fmt(f.management_fee_rate),
        custody_fee_rate=fmt(f.custody_fee_rate),
        latest_size_date=s.latest_size_date,
        average_size_4q_cny=fmt(s.average_size_4q_cny, 2),
        is_mini=s.latest_size_cny < 50000000 if s.latest_size_cny is not None else None,
        period_start=s.period_start,
        period_end=s.period_end,
        metrics=metrics(request, s.metrics or {}),
    )
    gaps = missing(data, "") + missing(data["fund"], "fund.") + missing(data["metrics"], "metrics.")
    if not f.is_complex:
        gaps = [x for x in gaps if x != "complexity_reason"]
    return dict(**data, meta=meta(publication(db), gaps))


def span(rows):
    return dict(
        period_start=rows[0].nav_date if rows else None, period_end=rows[-1].nav_date if rows else None
    )


@router.get("/funds/{fund_id}/overview")
def overview(
    fund_id: str, db: DB, user: Actor, start_date: date | None = None, end_date: date | None = None
):
    f = fund_or_404(db, fund_id)
    rows, quotes = window(db, f, start_date, end_date)
    s = db.get(Snapshot, fund_id) or Snapshot()
    benchmark = db.get(Benchmark, f.benchmark_id) if f.benchmark_id else None
    dims = ["return", "defense", "stability", "size", "experience"]
    radar = [dict(dimension=d, score=fmt((s.radar or {}).get(d), 2)) for d in dims]
    series = curve(rows, quotes)
    data = dict(
        **span(rows),
        benchmark_id=f.benchmark_id,
        benchmark_name=benchmark.name if benchmark else None,
        series=series,
        radar=radar,
        peer_category=s.peer_category,
        peer_count=s.peer_count,
        peer_percentile=(s.metrics or {}).get("peer_percentile"),
    )
    gaps = missing(data) + [f"radar[{i}].score" for i, r in enumerate(radar) if r["score"] is None]
    if not rows:
        gaps.append("series")
    elif any(x["benchmark_total_return"] is None for x in series):
        gaps.extend(["series[].benchmark_total_return", "series[].excess_return"])
    return dict(**data, meta=meta(publication(db), gaps, not rows))


@router.get("/funds/{fund_id}/performance")
def performance(
    fund_id: str,
    db: DB,
    user: Actor,
    request: Request,
    start_date: date | None = None,
    end_date: date | None = None,
):
    f = fund_or_404(db, fund_id)
    rows, quotes = window(db, f, start_date, end_date)
    s = db.get(Snapshot, fund_id)
    stats, points = risk(rows, quotes)
    history = []
    if rows:
        history = db.scalars(
            select(Nav)
            .filter_by(fund_id=fund_id)
            .where(Nav.nav_date < rows[0].nav_date)
            .order_by(Nav.nav_date)
        ).all()
        stats.update(trailing(history + rows))
        if s and rows[0].nav_date == s.period_start and rows[-1].nav_date == s.period_end:
            stats = {**(s.metrics or {}), **stats}
    values = metrics(request, stats)
    gaps = missing(values, "metrics.")
    if not rows:
        gaps.extend(["returns", "drawdowns"])
    return dict(
        **span(rows),
        meta=meta(publication(db), gaps, not rows),
        metrics=values,
        returns=matrix(rows, history[-1] if history else None),
        drawdowns=points,
    )


@router.get("/funds/{fund_id}/holdings")
def holdings(fund_id: str, db: DB, user: Actor):
    fund_or_404(db, fund_id)
    day = publication(db)
    r = (
        db.scalar(
            select(Report)
            .filter_by(fund_id=fund_id)
            .where(Report.disclosed_at <= day)
            .order_by(Report.report_date.desc())
            .limit(1)
        )
        if day
        else None
    )
    positions = (
        db.scalars(
            select(Holding)
            .filter_by(report_id=r.report_id)
            .order_by(Holding.weight.desc(), Holding.security_code)
            .limit(10)
        )
        if r
        else []
    )
    data = dict(
        report_date=r.report_date if r else None,
        disclosed_at=r.disclosed_at if r else None,
        asset_allocation=r.asset_allocation if r else [],
        industries=r.industries if r else [],
        top_holdings=[
            dict(
                security_code=h.security_code,
                security_name=h.security_name,
                weight=fmt(h.weight),
                market_value_cny=fmt(h.market_value_cny, 2),
            )
            for h in positions
        ],
    )
    return dict(**data, meta=meta(day, [k for k, v in data.items() if not v], not r))


@router.get("/funds/{fund_id}/attribution")
def attribution(
    fund_id: str, db: DB, user: Actor, start_date: date | None = None, end_date: date | None = None
):
    f = fund_or_404(db, fund_id)
    rows, _ = window(db, f, start_date, end_date)
    a = db.get(Attribution, (fund_id, rows[0].nav_date, rows[-1].nav_date)) if rows else None
    data = dict(
        model_name=a.model_name if a else None,
        **span(rows),
        selection_score=fmt(a.selection_score) if a else None,
        timing_score=fmt(a.timing_score) if a else None,
        style_exposures=a.style_exposures if a else [],
    )
    return dict(
        **data, meta=meta(publication(db), missing(data) + ([] if a else ["style_exposures"]), not a)
    )


def headline(n):
    return serialize(n, "announcement_id", "fund_id", "title", "published_date", "source_name")


@router.get("/funds/{fund_id}/announcements")
def announcements(fund_id: str, db: DB, user: Actor, paging: Page):
    fund_or_404(db, fund_id)
    day = publication(db)
    q = select(Notice).filter_by(fund_id=fund_id).where(Notice.published_date <= (day or date.min))
    result = paginate(
        db, q.order_by(Notice.published_date.desc(), Notice.announcement_id), paging, headline
    )
    return dict(**result, meta=meta(day, ["items"] if not result["total"] else []))


@router.get("/announcements/{announcement_id}")
def announcement(announcement_id: str, db: DB, user: Actor):
    n = db.get(Notice, announcement_id)
    if not n or n.published_date > (publication(db) or date.min):
        raise Problem(404, "公告不存在")
    return dict(summary=headline(n), body_text=n.body_text, source_url=n.source_url)


class Note(Body):
    note: str = Field(max_length=2000)


@router.get("/watchlist")
def watchlist(db: DB, user: Actor, paging: Page):
    q = joined(user).where(Watch.user_id == user.user_id).order_by(Watch.updated_at.desc(), Fund.fund_id)
    return fund_page(db, q, paging, True)


@router.put("/watchlist/{fund_id}")
def watch(fund_id: str, body: Note, db: DB, user: Researcher):
    with write(db):
        f = fund_or_404(db, fund_id, True)
        w = db.get(Watch, (user.user_id, fund_id))
        if not w:
            w = Watch(user_id=user.user_id, fund_id=fund_id)
            db.add(w)
        w.note, w.updated_at = body.note, now()
        db.flush()
        item = summary(f, db.get(Snapshot, fund_id), db.get(Library, fund_id) is not None, True)
        return dict(fund=item, **serialize(w, "note", "created_at", "updated_at"))


@router.delete("/watchlist/{fund_id}")
def unwatch(fund_id: str, db: DB, user: Researcher):
    with write(db):
        fund_or_404(db, fund_id, True)
        w = db.get(Watch, (user.user_id, fund_id))
        if w:
            db.delete(w)
    return dict(completed=True)
