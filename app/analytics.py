"""使用已入库的复权净值；不从网络补点，不把缺失值当零。"""

from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import Decimal as D

from sqlalchemy import func, select

from .common import VERSION, Problem, fmt, publication
from .models import Nav, Quote, Size, Snapshot


def shift(day, months):
    y, m = divmod(day.year * 12 + day.month - 1 + months, 12)
    if y < 1:
        return date.min
    return date(y, m + 1, min(day.day, monthrange(y, m + 1)[1]))


def window(db, fund, start, end, period=None):
    if bool(start) != bool(end) or (start and period):
        raise Problem(400, "起止日期须成对传入，不能同时指定周期")
    if start and end and start > end:
        raise Problem(400, "起始日期不能晚于结束日期")
    day = publication(db)
    if not day:
        return [], {}
    stop = min(day, end or day)
    query = select(Nav.nav_date, Nav.adjusted_nav).where(
        Nav.fund_id == fund.fund_id, Nav.nav_date <= stop
    )
    if not start:
        # Anchor to the fund's last available NAV, not the publication date.
        # Include the last trading day at/before the cutoff even across a gap.
        last = db.scalar(
            select(func.max(Nav.nav_date)).where(Nav.fund_id == fund.fund_id, Nav.nav_date <= stop)
        )
        if last is None:
            return [], {}
        cutoff = shift(last, -36 if period == "3y" else -12)
        anchor = (
            select(func.max(Nav.nav_date))
            .where(Nav.fund_id == fund.fund_id, Nav.nav_date <= cutoff)
            .correlate(None)
            .scalar_subquery()
        )
        query = query.where(Nav.nav_date >= func.coalesce(anchor, cutoff))
    else:
        query = query.where(Nav.nav_date >= start)
    rows = db.execute(query.order_by(Nav.nav_date)).all()
    if not rows:
        return [], {}
    quotes = quote_map(db, fund.benchmark_id, start or rows[0].nav_date, stop)
    return rows, quotes


def quote_map(db, key, start, end):
    if not key:
        return {}
    return dict(
        db.execute(
            select(Quote.trade_date, Quote.close).where(
                Quote.benchmark_id == key, Quote.trade_date.between(start, end)
            )
        ).all()
    )


def curve(rows, quotes):
    if not rows:
        return []
    base = quotes.get(rows[0].nav_date)
    result = []
    for n in rows:
        r = n.adjusted_nav / rows[0].adjusted_nav - 1
        price = quotes.get(n.nav_date)
        b = price / base - 1 if base and price else None
        result.append(
            dict(
                date=n.nav_date,
                fund_total_return=fmt(r),
                benchmark_total_return=fmt(b),
                excess_return=fmt(r - b) if b is not None else None,
            )
        )
    return result


def risk(rows, quotes, *, drawdown_only=False):
    if not rows:
        return {"recovery_status": "unknown"}, []
    peak = rows[0].adjusted_nav
    worst, low_date, recovery = D(0), None, None
    points = []
    for n in rows:
        peak = max(peak, n.adjusted_nav)
        diff = n.adjusted_nav / peak - 1
        if diff < worst:
            worst, low_date, recovery = diff, n.nav_date, None
        elif low_date and not recovery and diff == 0:
            recovery = n.nav_date
        points.append(dict(date=n.nav_date, drawdown=fmt(diff)))
    stats = dict(
        max_drawdown=fmt(-worst) if len(rows) > 1 else None,
        max_drawdown_date=low_date.isoformat() if low_date else None,
        recovery_date=recovery.isoformat() if recovery else None,
        recovery_status="recovered" if recovery else ("not_recovered" if low_date else "unknown"),
    )
    if drawdown_only:
        return stats, points
    days = (rows[-1].nav_date - rows[0].nav_date).days
    if days:
        total = rows[-1].adjusted_nav / rows[0].adjusted_nav
        first, last = quotes.get(rows[0].nav_date), quotes.get(rows[-1].nav_date)
        stats["excess_return"] = fmt(total - last / first) if first and last else None
        if days >= 365:
            annual = total ** (D(365) / days) - 1
            stats["annualized_return"] = fmt(annual)
            stats["calmar"] = fmt(annual / -worst) if worst else None
    if len(rows) > 2:
        diff = [b.adjusted_nav / a.adjusted_nav - 1 for a, b in zip(rows, rows[1:])]
        avg = sum(diff) / len(diff)
        vol = (sum((x - avg) ** 2 for x in diff) * 252 / (len(diff) - 1)).sqrt()
        down = (sum(min(x, D(0)) ** 2 for x in diff) * 252 / len(diff)).sqrt()
        stats.update(annualized_volatility=fmt(vol), downside_risk=fmt(down))
    return stats, points


def trailing(rows):
    values = {}
    for months, label in [(1, "1m"), (3, "3m"), (6, "6m"), (12, "1y"), (36, "3y")]:
        start = shift(rows[-1].nav_date, -months)
        prior = next((x for x in reversed(rows) if x.nav_date <= start), None)
        values["return_" + label] = (
            fmt(rows[-1].adjusted_nav / prior.adjusted_nav - 1) if prior else None
        )
    return values


def matrix(rows, previous=None):
    periods = defaultdict(list)
    for n in rows:
        for m in (None, n.nav_date.month):
            periods[(n.nav_date.year, m)].append((previous, n))
        previous = n
    out = []
    for (y, m), series in periods.items():
        prior = series[0][0]
        last = series[-1][1]
        start = prior or series[0][1]
        complete = (
            prior is not None
            and (prior.nav_date.year < y or bool(m and prior.nav_date.month != m))
            and (rows[-1].nav_date.year > y or bool(m and rows[-1].nav_date.month > m))
        )
        out.append(
            {
                "year": y,
                "month": m,
                "return": fmt(last.adjusted_nav / start.adjusted_nav - 1) if start != last else None,
                "is_complete_period": complete,
            }
        )
    return out


def refresh(db, fund, day):
    rows = db.scalars(
        select(Nav).filter_by(fund_id=fund.fund_id).where(Nav.nav_date <= day).order_by(Nav.nav_date)
    ).all()
    snap = db.get(Snapshot, fund.fund_id, with_for_update=True)
    if not snap:
        snap = Snapshot(fund_id=fund.fund_id)
        db.add(snap)
    sizes = db.scalars(
        select(Size)
        .filter_by(fund_id=fund.fund_id)
        .where(Size.disclosed_at <= day)
        .order_by(Size.report_date.desc())
        .limit(4)
    ).all()
    snap.latest_size_date = sizes[0].report_date if sizes else None
    snap.latest_size_cny = sizes[0].size_cny if sizes else None
    snap.average_size_4q_cny = sum(s.size_cny for s in sizes) / 4 if len(sizes) == 4 else None
    snap.as_of_date, snap.calculation_version = day, VERSION
    snap.nav_date = rows[-1].nav_date if rows else None
    snap.unit_nav = rows[-1].unit_nav if rows else None
    snap.daily_return = rows[-1].adjusted_nav / rows[-2].adjusted_nav - 1 if len(rows) > 1 else None
    fixed = trailing(rows) if rows else {"return_" + key: None for key in TERMS}
    for key, value in fixed.items():
        setattr(snap, key, D(value) if value is not None else None)
    windows = {}
    for key, months in TERMS.items():
        selected = baseline(rows, months)
        full = fixed["return_" + key] is not None and len(selected) > 1
        target = shift(snap.nav_date or day, -months)
        windows[key] = coverage(day, key, ["metrics.return_" + key], selected, target, day, full)
        if key not in ("1y", "3y"):
            continue
        stats = {}
        if full:
            quotes = quote_map(db, fund.benchmark_id, selected[0].nav_date, day)
            stats, _ = risk(selected, quotes)
        risk_window = coverage(day, key, RISK_FIELDS, selected, target, day, full, fund.benchmark_id)
        windows["risk_" + key] = risk_window
        drawdown = D(stats["max_drawdown"]) if full else None
        previous = snap.metrics if key == "1y" else snap.risk_3y
        # Replace only our calculated fields, even when this window is incomplete.
        # Retain provider metrics without carrying forward stale local risk results.
        external = {k: v for k, v in (previous or {}).items() if k not in LOCAL_RISK_KEYS}
        merged = {**external, **stats, **fixed}
        if key == "1y":
            snap.period_start = selected[0].nav_date if selected else None
            snap.period_end = snap.nav_date
            snap.max_drawdown = drawdown
            snap.metrics = merged
        else:
            snap.drawdown_3y = drawdown
            snap.risk_3y = merged
    snap.windows = windows


TERMS = {"1m": 1, "3m": 3, "6m": 6, "1y": 12, "3y": 36}
LOCAL_RISK_KEYS = (
    "annualized_return",
    "annualized_volatility",
    "max_drawdown",
    "downside_risk",
    "excess_return",
    "calmar",
    "max_drawdown_date",
    "recovery_date",
    "recovery_status",
)
RISK_FIELDS = ["metrics." + name for name in LOCAL_RISK_KEYS]


def baseline(rows, months):
    if not rows:
        return []
    target = shift(rows[-1].nav_date, -months)
    for i in range(len(rows) - 1, -1, -1):
        if rows[i].nav_date <= target:
            return rows[i:]
    return rows


def coverage(day, key, fields, rows, start, end, full, benchmark=None):
    def iso(d):
        return d.isoformat() if d else None

    return dict(
        metric_keys=fields,
        period_key=key,
        as_of_date=iso(day),
        requested_start_date=iso(start),
        requested_end_date=iso(end),
        period_start=iso(rows[0].nav_date) if rows else None,
        period_end=iso(rows[-1].nav_date) if rows else None,
        observation_count=len(rows),
        min_observation_count=2,
        coverage_status="full" if full else ("insufficient" if rows else "missing"),
        calculation_version=VERSION,
        benchmark_id=benchmark,
    )


def windows_for(snap, period):
    windows = snap.windows or {}
    return [windows[k] for k in [*TERMS, "risk_" + period] if k in windows]
