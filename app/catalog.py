import os
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Request
from pydantic import Field
from sqlalchemy import func, select

from .analytics import (
    RISK_FIELDS,
    TERMS,
    coverage,
    curve,
    matrix,
    risk,
    shift,
    trailing,
    window,
    windows_for,
)
from .common import (
    DB,
    Actor,
    Page,
    Problem,
    Researcher,
    ResearchReader,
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
    Alert,
    Attribution,
    Benchmark,
    Company,
    Diagnosis,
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
from .queries import period
from .workflow import Body

router = APIRouter()


def joined(user):
    return (
        select(Fund, Snapshot, Library.fund_id, Watch)
        .outerjoin(Snapshot, Snapshot.fund_id == Fund.fund_id)
        .outerjoin(Library, Library.fund_id == Fund.fund_id)
        .outerjoin(Watch, (Watch.fund_id == Fund.fund_id) & (Watch.user_id == user.user_id))
    )


def missing(data, prefix=""):
    return [
        prefix + k
        for k, v in data.items()
        if v is None and (k != "complexity_reason" or data.get("is_complex"))
    ]


def filtered(db, user, opts):
    term = period(db, opts)
    q = joined(user)
    keyword = opts.get("keyword")
    if keyword:
        q = q.where(
            Fund.fund_code.contains(keyword, autoescape=True)
            | Fund.fund_name.contains(keyword, autoescape=True)
        )
    for key in ("fund_type", "company_id", "rating", "risk_level"):
        if key in opts:
            q = q.where(getattr(Fund, key) == opts[key])
    if "manager_id" in opts:
        q = q.where(
            Fund.fund_id.in_(
                select(Tenure.fund_id).where(
                    Tenure.manager_id == opts["manager_id"], Tenure.end_date.is_(None)
                )
            )
        )
    if "in_library" in opts:
        q = q.where(Library.fund_id.is_not(None) if opts["in_library"] else Library.fund_id.is_(None))
    day = publication(db) or shanghai_today()
    if "min_age_years" in opts:
        q = q.where(Fund.established_date <= shift(day, -12 * opts["min_age_years"]))
    if "max_age_years" in opts:
        q = q.where(Fund.established_date > shift(day, -12 * (opts["max_age_years"] + 1)))
    cols = {
        "size_cny": Snapshot.latest_size_cny,
        "management_fee_rate": Fund.management_fee_rate,
        "custody_fee_rate": Fund.custody_fee_rate,
    }
    for key in TERMS:
        cols["return_" + key] = getattr(Snapshot, "return_" + key)
    for name, col in cols.items():
        if "min_" + name in opts:
            q = q.where(col >= opts["min_" + name])
        if "max_" + name in opts:
            q = q.where(col <= opts["max_" + name])
    dd = Snapshot.drawdown_3y if term == "3y" else Snapshot.max_drawdown
    if "max_drawdown" in opts:
        q = q.where(dd <= opts["max_drawdown"])
    cols.update(fund_code=Fund.fund_code, latest_size_cny=Snapshot.latest_size_cny, max_drawdown=dd)
    sort = cols[opts.get("sort_by", "fund_code")]
    return q.order_by(
        sort.is_(None), sort.desc() if opts.get("sort_order") == "desc" else sort.asc(), Fund.fund_id
    )


def summaries(db, request, rows, term="1y"):
    if not rows:
        return []
    ids = [row[0].fund_id for row in rows]
    companies = {
        c.company_id: serialize(c, "company_id", "name")
        for c in db.scalars(
            select(Company).where(Company.company_id.in_({row[0].company_id for row in rows}))
        )
    }
    managers = defaultdict(list)
    for t, m in db.execute(
        select(Tenure, Manager)
        .join(Manager)
        .where(Tenure.fund_id.in_(ids), Tenure.end_date.is_(None))
        .order_by(Manager.manager_id)
    ):
        managers[t.fund_id].append(dict(manager_id=m.manager_id, name=m.name, start_date=t.start_date))
    alerts = set(
        db.scalars(select(Alert.fund_id).where(Alert.fund_id.in_(ids), Alert.resolved_at.is_(None)))
    )
    items = []
    for f, s, in_library, w in rows:
        s = s or Snapshot()
        values = metrics(request, (s.risk_3y if term == "3y" else s.metrics) or {})
        for key in TERMS:
            values["return_" + key] = fmt(getattr(s, "return_" + key))
        windows = windows_for(s, term)
        risk_window = (s.windows or {}).get("risk_" + term, {})
        items.append(
            dict(
                **serialize(
                    f,
                    "fund_id",
                    "fund_code",
                    "fund_name",
                    "fund_type",
                    "risk_level",
                    "rating",
                    "is_complex",
                    "complexity_reason",
                    "established_date",
                ),
                is_listed_etf=f.is_listed_etf,
                external_as_of_date=s.external_as_of_date,
                in_library=in_library is not None,
                is_watched=w is not None,
                has_alert=f.fund_id in alerts,
                nav_date=s.nav_date,
                unit_nav=fmt(s.unit_nav, 4),
                daily_return=fmt(s.daily_return),
                latest_size_cny=fmt(s.latest_size_cny, 2),
                latest_size_date=s.latest_size_date,
                is_mini=s.latest_size_cny < 50000000 if s.latest_size_cny is not None else None,
                company=companies.get(f.company_id),
                managers=managers[f.fund_id],
                management_fee_rate=fmt(f.management_fee_rate),
                custody_fee_rate=fmt(f.custody_fee_rate),
                metrics=values,
                metric_windows=windows,
                metric_period=term,
                period_start=risk_window.get("period_start"),
                period_end=risk_window.get("period_end"),
                **{
                    k: values[k]
                    for k in ["max_drawdown", "sharpe", "annualized_return", "annualized_volatility"]
                    + ["return_" + key for key in TERMS]
                },
            )
        )
    return items


def fund_page(db, request, q, paging, watched=False):
    page, size = paging
    offset = (page - 1) * size
    rows = db.execute(q.offset(offset).limit(size)).all()
    # Only a short page with a known starting position proves the total.
    if len(rows) < size and (rows or not offset):
        total = offset + len(rows)
    else:
        total = db.scalar(select(func.count()).select_from(q.order_by(None).subquery()))
    term = period(db, request.state.filters)
    items = summaries(db, request, rows, term)
    out = dict(items=items, total=total, page=page, page_size=size)
    if watched:
        out["items"] = [
            dict(fund=item, **serialize(row[3], "note", "created_at", "updated_at"))
            for row, item in zip(rows, items)
        ]
    else:
        gaps = [gap for i, item in enumerate(items) for gap in missing(item, f"items[{i}].")]
        day = publication(db)
        out.update(meta=meta(db, gaps, not day), metric_period=term, as_of_date=day)
    return out


@router.get("/funds", response_model=dict)
def funds(db: DB, user: Actor, paging: Page, request: Request):
    return fund_page(db, request, filtered(db, user, request.state.filters), paging)


def metrics(request, values):
    fields = request.app.state.contract["components"]["schemas"]["Metrics"]["properties"]
    data = {k: values.get(k) for k in fields}
    for key in ("sharpe", "peer_percentile"):
        data[key] = fmt(data[key])
    data["recovery_status"] = data["recovery_status"] or "unknown"
    return data


@router.get("/funds/{fund_id}")
def profile(fund_id: str, db: DB, user: Actor, request: Request):
    rows = db.execute(joined(user).where(Fund.fund_id == fund_id)).all()
    return _profile(db, request, rows)


def _profile(db, request, rows):
    term = period(db, request.state.filters)
    if not rows:
        raise Problem(404, "基金不存在")
    fund = summaries(db, request, rows, term)[0]
    f, s, _, _ = rows[0]
    data = dict(
        fund=fund,
        **serialize(f, "subscription_status", "redemption_status", "tags"),
        **{
            k: fund[k]
            for k in (
                "established_date",
                "company",
                "managers",
                "management_fee_rate",
                "custody_fee_rate",
                "latest_size_date",
                "is_mini",
                "complexity_reason",
                "period_start",
                "period_end",
                "metrics",
                "metric_period",
                "metric_windows",
            )
        },
        average_size_4q_cny=fmt(s.average_size_4q_cny, 2) if s else None,
        as_of_date=publication(db),
    )
    gaps = missing(data) + missing(fund, "fund.") + missing(fund["metrics"], "metrics.")
    return dict(**data, meta=meta(db, gaps, not s or not s.nav_date))


def tab_windows(db, s, rows, opts):
    term = period(db, opts)
    if "start_date" in opts:
        day = publication(db)
        return (
            [
                coverage(
                    day, "custom", RISK_FIELDS, rows, opts["start_date"], opts["end_date"], len(rows) > 1
                )
            ]
            if day
            else []
        )
    return windows_for(s, term)


def span(rows):
    return dict(
        period_start=rows[0].nav_date if rows else None, period_end=rows[-1].nav_date if rows else None
    )


def _series(db, request, fund_id, start, end):
    # All three tabs in a portrait read exactly the same price window.
    # Never share a series between requests, publication dates or funds.
    period_key = request.state.filters.get("metric_period")
    key = (fund_id, start, end, period_key)
    cache = getattr(request.state, "series", None)
    if cache is None:
        cache = request.state.series = {}
    if key not in cache:
        f = fund_or_404(db, fund_id)
        rows, quotes = window(db, f, start, end, period_key)
        cache[key] = f, rows, quotes
    return cache[key]


@router.get("/funds/{fund_id}/overview")
def overview(
    fund_id: str,
    db: DB,
    user: Actor,
    request: Request,
    start_date: date | None = None,
    end_date: date | None = None,
):
    f, rows, quotes = _series(db, request, fund_id, start_date, end_date)
    s = db.get(Snapshot, fund_id) or Snapshot()
    benchmark = db.get(Benchmark, f.benchmark_id) if f.benchmark_id else None
    dims = ["return", "defense", "stability", "size", "experience"]
    standard = not start_date and request.state.filters.get("metric_period", "1y") == "1y"
    radar = [dict(dimension=d, score=fmt((s.radar or {}).get(d), 2) if standard else None) for d in dims]
    series = curve(rows, quotes)
    data = dict(
        **span(rows),
        as_of_date=publication(db),
        metric_windows=tab_windows(db, s, rows, request.state.filters),
        scoring_version=(s.scoring_version or os.getenv("SCORING_VERSION") or None)
        if standard
        else None,
        external_as_of_date=s.external_as_of_date if standard else None,
        benchmark_id=f.benchmark_id,
        benchmark_name=benchmark.name if benchmark else None,
        series=series,
        radar=radar,
        peer_category=s.peer_category,
        peer_count=s.peer_count,
        peer_percentile=fmt((s.metrics or {}).get("peer_percentile")) if standard else None,
    )
    gaps = missing(data) + [f"radar[{i}].score" for i, r in enumerate(radar) if r["score"] is None]
    if not rows:
        gaps.append("series")
    elif any(x["benchmark_total_return"] is None for x in series):
        gaps.extend(["series[].benchmark_total_return", "series[].excess_return"])
    return dict(**data, meta=meta(db, gaps, not rows))


@router.get("/funds/{fund_id}/performance")
def performance(
    fund_id: str,
    db: DB,
    user: Actor,
    request: Request,
    start_date: date | None = None,
    end_date: date | None = None,
):
    _, rows, quotes = _series(db, request, fund_id, start_date, end_date)
    s = db.get(Snapshot, fund_id) or Snapshot()
    term = period(db, request.state.filters)
    stats, points = risk(rows, quotes, drawdown_only=not start_date)
    history = []
    if rows:
        prior = select(Nav.nav_date, Nav.adjusted_nav).where(
            Nav.fund_id == fund_id, Nav.nav_date < rows[0].nav_date
        )
        if start_date:
            history = db.execute(prior.order_by(Nav.nav_date)).all()
            stats.update(trailing(history + rows))
        else:
            history = db.execute(prior.order_by(Nav.nav_date.desc()).limit(1)).all()
    if not start_date:
        stats = (s.risk_3y if term == "3y" else s.metrics) or {}
    values = metrics(request, stats)
    gaps = missing(values, "metrics.")
    if not rows:
        gaps.extend(["returns", "drawdowns"])
    return dict(
        **span(rows),
        meta=meta(db, gaps, not rows),
        metrics=values,
        metric_period="custom" if start_date else term,
        external_as_of_date=s.external_as_of_date if not start_date else None,
        metric_windows=tab_windows(db, s, rows, request.state.filters),
        as_of_date=publication(db),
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
        ).all()
        if r
        else []
    )
    data = dict(
        report_date=r.report_date if r else None,
        top10_concentration=fmt(sum(h.weight for h in positions))
        if positions and all(h.weight is not None for h in positions)
        else None,
        metric_windows=[
            dict(
                coverage(
                    day,
                    "report_period",
                    ["top10_concentration"],
                    [],
                    r.report_date,
                    r.report_date,
                    False,
                ),
                period_start=r.report_date,
                period_end=r.report_date,
                observation_count=len(positions),
                min_observation_count=1,
                coverage_status="full" if positions else "missing",
            )
        ]
        if r
        else [],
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
    return dict(**data, meta=meta(db, [k for k, v in data.items() if not v], not r))


@router.get("/funds/{fund_id}/attribution")
def attribution(
    fund_id: str,
    db: DB,
    user: Actor,
    request: Request,
    start_date: date | None = None,
    end_date: date | None = None,
):
    _, rows, _ = _series(db, request, fund_id, start_date, end_date)
    a = db.get(Attribution, (fund_id, rows[0].nav_date, rows[-1].nav_date)) if rows else None
    data = dict(
        model_name=a.model_name if a else None,
        model_version=(a.model_version or os.getenv("ATTRIBUTION_MODEL_VERSION") or None) if a else None,
        as_of_date=publication(db),
        metric_windows=[
            dict(
                coverage(
                    publication(db),
                    "custom" if start_date else request.state.filters.get("metric_period", "1y"),
                    ["selection_score", "timing_score"],
                    rows,
                    start_date or rows[0].nav_date,
                    end_date or rows[-1].nav_date,
                    bool(a),
                ),
                coverage_status="full" if a else "unsupported",
            )
        ]
        if rows
        else [],
        **span(rows),
        selection_score=fmt(a.selection_score) if a else None,
        timing_score=fmt(a.timing_score) if a else None,
        style_exposures=a.style_exposures if a else [],
    )
    return dict(**data, meta=meta(db, missing(data) + ([] if a else ["style_exposures"]), not a))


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
    return dict(**result, meta=meta(db, ["items"] if not result["total"] else []))


@router.get("/announcements/{announcement_id}")
def announcement(announcement_id: str, db: DB, user: Actor):
    n = db.get(Notice, announcement_id)
    if not n or n.published_date > (publication(db) or date.min):
        raise Problem(404, "公告不存在")
    return dict(summary=headline(n), body_text=n.body_text, source_url=n.source_url)


class Note(Body):
    note: str = Field(max_length=2000)


@router.get("/watchlist")
def watchlist(db: DB, user: Actor, paging: Page, request: Request):
    q = joined(user).where(Watch.user_id == user.user_id).order_by(Watch.updated_at.desc(), Fund.fund_id)
    return fund_page(db, request, q, paging, True)


@router.put("/watchlist/{fund_id}")
def watch(fund_id: str, body: Note, db: DB, user: Researcher, request: Request):
    with write(db):
        f = fund_or_404(db, fund_id, True)
        w = db.get(Watch, (user.user_id, fund_id))
        if not w:
            w = Watch(user_id=user.user_id, fund_id=fund_id)
            db.add(w)
        w.note, w.updated_at = body.note, now()
        db.flush()
        item = summaries(db, request, [(f, db.get(Snapshot, fund_id), db.get(Library, fund_id), w)])[0]
        return dict(fund=item, **serialize(w, "note", "created_at", "updated_at"))


@router.delete("/watchlist/{fund_id}")
def unwatch(fund_id: str, db: DB, user: Researcher):
    with write(db):
        fund_or_404(db, fund_id, True)
        w = db.get(Watch, (user.user_id, fund_id))
        if w:
            db.delete(w)
    return dict(completed=True)


@router.get("/funds/{fund_id}/portrait", response_model=dict)
def portrait(fund_id: str, db: DB, user: Actor, request: Request):
    # Keep Fund and Snapshot in this session's weak identity map for all tabs.
    rows = db.execute(joined(user).where(Fund.fund_id == fund_id)).all()
    return dict(
        profile=_profile(db, request, rows),
        overview=overview(fund_id, db, user, request),
        performance=performance(fund_id, db, user, request),
        holdings=holdings(fund_id, db, user),
        attribution=attribution(fund_id, db, user, request),
        announcements=announcements(fund_id, db, user, (1, 20)),
    )


@router.get("/funds/{fund_id}/diagnosis")
def diagnosis(fund_id: str, db: DB, user: ResearchReader):
    fund_or_404(db, fund_id)
    day = publication(db)
    row = db.scalar(
        select(Diagnosis)
        .filter_by(fund_id=fund_id, data_date=day)
        .order_by(Diagnosis.generated_at.desc(), Diagnosis.model_version)
        .limit(1)
    )
    return dict(
        fund_id=fund_id,
        status="ready" if row else "unavailable",
        cached=bool(row),
        data_date=day,
        generated_at=serialize(row, "generated_at")["generated_at"] if row else None,
        model_version=row.model_version if row else None,
        report=row.result if row else None,
        report_id=row.result.get("report_id") if row else None,
        due_diligence_summary=row.result.get("due_diligence_summary") if row else None,
    )
