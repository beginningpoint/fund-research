from decimal import Decimal
from itertools import combinations
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import Field

from .analytics import window
from .catalog import holdings, joined, summaries
from .common import DB, Actor, Problem, fmt, meta
from .models import Fund
from .workflow import Body

router = APIRouter()


class Compare(Body):
    fund_ids: list[str] = Field(min_length=2, max_length=4)
    metric_period: Literal["1y", "3y"] = "1y"


def correlation(a, b):
    if len(a) < 2:
        return None

    def centered(xs):
        mean = sum(xs) / len(xs)
        return [x - mean for x in xs]

    x, y = centered(a), centered(b)
    scale = (sum(t * t for t in x) * sum(t * t for t in y)).sqrt()
    return fmt(sum(i * j for i, j in zip(x, y)) / scale) if scale else None


def overlap(left, right):
    report = left["report_date"]
    if not report or right["report_date"] != report:
        return None, None, []
    a, b = [{h["security_code"]: h for h in p["top_holdings"]} for p in (left, right)]
    if not a or not b or any(h["weight"] is None for h in [*a.values(), *b.values()]):
        return report, None, []
    items = [
        dict(
            security_code=k,
            security_name=a[k]["security_name"],
            left_weight=a[k]["weight"],
            right_weight=b[k]["weight"],
        )
        for k in sorted(a.keys() & b.keys())
    ]
    return (
        report,
        fmt(sum(min(Decimal(x["left_weight"]), Decimal(x["right_weight"])) for x in items)),
        items,
    )


@router.post("/comparison")
def compare(body: Compare, db: DB, user: Actor, request: Request):
    ids = body.fund_ids
    if len(set(ids)) != len(ids):
        raise Problem(422, "请选择不同基金")
    rows = {row[0].fund_id: row for row in db.execute(joined(user).where(Fund.fund_id.in_(ids)))}
    if len(rows) != len(ids):
        raise Problem(404, "基金不存在")
    funds = summaries(db, request, [rows[k] for k in ids], body.metric_period)
    nav, positions, items = {}, {}, []
    for fund in funds:
        k = fund["fund_id"]
        f, s, _, _ = rows[k]
        history, _ = window(db, f, None, None, body.metric_period)
        nav[k] = {n.nav_date: n.adjusted_nav for n in history}
        positions[k] = holdings(k, db, user)
        radar = s.radar if s and s.radar and body.metric_period == "1y" else {}
        items.append(
            dict(
                fund=fund,
                metrics=fund["metrics"],
                radar=[dict(dimension=d, score=fmt(v, 2)) for d, v in radar.items()],
            )
        )
    dates = sorted(set.intersection(*(set(x) for x in nav.values())))
    series = [
        dict(date=d, normalized_nav={k: fmt(nav[k][d] / nav[k][dates[0]]) for k in ids}) for d in dates
    ]
    returns = {k: [nav[k][b] / nav[k][a] - 1 for a, b in zip(dates, dates[1:])] for k in ids}
    pairs = []
    gaps = [] if dates else ["series"]
    for i, (a, b) in enumerate(combinations(ids, 2)):
        report, weight, stocks = overlap(positions[a], positions[b])
        corr = correlation(returns[a], returns[b])
        if corr is None:
            gaps.append(f"pairs[{i}].correlation")
        if weight is None:
            gaps.append(f"pairs[{i}].overlap")
        pairs.append(
            dict(
                left=a, right=b, correlation=corr, report_date=report, overlap=weight, securities=stocks
            )
        )
    return dict(
        fund_ids=ids,
        funds=items,
        pairs=pairs,
        series=series,
        observation_count=len(dates),
        period_start=dates[0] if dates else None,
        period_end=dates[-1] if dates else None,
        meta=meta(db, gaps, not dates),
    )
