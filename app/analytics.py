"""使用已入库的复权净值；不从网络补点，不把缺失值当零。"""

from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import Decimal as D

from sqlalchemy import select

from .common import Problem, fmt, publication
from .models import Nav, Quote, Size, Snapshot


def shift(day, months):
    y, m = divmod(day.year * 12 + day.month - 1 + months, 12)
    if y < 1:
        return date.min
    return date(y, m + 1, min(day.day, monthrange(y, m + 1)[1]))


def window(db, fund, start, end):
    if start and end and start > end:
        raise Problem(400, "起始日期不能晚于结束日期")
    day = publication(db)
    if not day:
        return [], {}
    stop = min(day, end or day)
    rows = db.scalars(
        select(Nav).filter_by(fund_id=fund.fund_id).where(Nav.nav_date <= stop).order_by(Nav.nav_date)
    ).all()
    if not rows:
        return [], {}
    start = start or shift(rows[-1].nav_date, -12)
    quotes = quote_map(db, fund.benchmark_id, start, stop)
    return [n for n in rows if n.nav_date >= start], quotes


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


def risk(rows, quotes):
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
    snap = db.get(Snapshot, fund.fund_id)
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
    if not rows:
        snap.nav_date = snap.unit_nav = snap.daily_return = snap.return_1y = None
        snap.period_start = snap.period_end = snap.max_drawdown = None
        snap.metrics, snap.radar = {}, {}
        return
    snap.nav_date, snap.unit_nav = rows[-1].nav_date, rows[-1].unit_nav
    snap.daily_return = rows[-1].adjusted_nav / rows[-2].adjusted_nav - 1 if len(rows) > 1 else None
    start = shift(rows[-1].nav_date, -12)
    selected = [n for n in rows if n.nav_date >= start]
    snap.period_start, snap.period_end = selected[0].nav_date, rows[-1].nav_date
    stats, _ = risk(selected, quote_map(db, fund.benchmark_id, start, day))
    stats.update(trailing(rows))
    calculated = (
        "annualized_return",
        "excess_return",
        "calmar",
        "downside_risk",
        "annualized_volatility",
    )
    for key in calculated:
        stats.setdefault(key, None)
    snap.metrics = {**(snap.metrics or {}), **stats}
    snap.return_1y = D(stats["return_1y"]) if stats["return_1y"] else None
    snap.max_drawdown = D(stats["max_drawdown"]) if stats["max_drawdown"] else None
