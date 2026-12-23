"""Filter the published company/manager directory (one row per entity)."""

from collections import defaultdict
from decimal import Decimal

from fastapi import APIRouter, Request
from sqlalchemy import select

from .common import DB, Page, ResearchReader, fmt, meta, publication, serialize
from .models import Company, Fund, Manager, Snapshot, Tenure

router = APIRouter()


def directory(rows, opts, paging):
    def matches(item):
        for key, value in opts.items():
            if key.startswith(("min_", "max_")):
                k = key[4:]
                actual = item.get("total_size_cny" if k == "size_cny" else k)
                if actual is None:
                    return False
                if key.startswith("min_") and Decimal(actual) < value:
                    return False
                if key.startswith("max_") and Decimal(actual) > value:
                    return False
            elif key == "education" and item.get(key) != value:
                return False
            elif key == "keyword":
                if (
                    value.casefold()
                    not in (item["name"] + " " + (item.get("full_name") or "")).casefold()
                ):
                    return False
            elif key == "representative_fund_keyword":
                if not any(
                    value.casefold() in (f["fund_name"] + f["fund_code"]).casefold()
                    for f in item["representative_funds"]
                ):
                    return False
        return True

    rows = [item for item in rows if matches(item)]
    sort = opts.get("sort_by", "name")
    present = [item for item in rows if item[sort] is not None]
    present.sort(
        key=lambda item: item[sort] if sort in ("name", "established_date") else Decimal(item[sort]),
        reverse=opts.get("sort_order") == "desc",
    )
    present.extend(item for item in rows if item[sort] is None)
    page, size = paging
    selected = present[(page - 1) * size : page * size]
    for item in selected:
        item.pop("age_years", None)
    return dict(page=page, page_size=size, total=len(rows), items=selected)


@router.get("/companies")
def companies(db: DB, user: ResearchReader, request: Request, paging: Page):
    opts = request.state.filters
    term = opts.get("performance_period", "1y")
    day = publication(db)
    managers = defaultdict(set)
    funds = defaultdict(set)
    for company, fund, manager in db.execute(
        select(Fund.company_id, Fund.fund_id, Tenure.manager_id).outerjoin(
            Tenure, (Tenure.fund_id == Fund.fund_id) & Tenure.end_date.is_(None)
        )
    ):
        funds[company].add(fund)
        if manager:
            managers[company].add(manager)
    rows = []
    for c in db.scalars(select(Company).order_by(Company.company_id)):
        start = c.established_date
        age = (
            day.year - start.year - ((day.month, day.day) < (start.month, start.day))
            if day and start
            else None
        )
        perf = (c.performance or {}).get(term, {})
        if not day or perf.get("as_of_date") != day.isoformat():
            perf = {}
        item = dict(
            **serialize(c, "company_id", "name", "full_name", "established_date", "size_date"),
            age_years=age,
            total_size_cny=fmt(c.size_cny, 2),
            fund_count=len(funds[c.company_id]),
            manager_count=len(managers[c.company_id]),
            performance_period=term,
            metric_windows=perf.get("metric_windows", []),
            equity_average_return=fmt(perf.get("equity_average_return")),
            fixed_income_average_return=fmt(perf.get("fixed_income_average_return")),
            **{
                k: perf.get(k)
                for k in (
                    "equity_fund_count",
                    "fixed_income_fund_count",
                    "period_start",
                    "period_end",
                    "aggregation_method",
                    "share_class_policy",
                    "weight_date",
                    "classification_policy",
                )
            },
        )
        item["meta"] = meta(db, [k for k, v in item.items() if v is None and k != "age_years"])
        rows.append(item)
    return directory(rows, opts, paging)


@router.get("/managers")
def managers(db: DB, user: ResearchReader, request: Request, paging: Page):
    day = publication(db)
    tenures = defaultdict(list)
    for t in db.scalars(select(Tenure).order_by(Tenure.start_date, Tenure.fund_id)):
        tenures[t.manager_id].append(t)
    funds = {f.fund_id: f for f in db.scalars(select(Fund))}
    snaps = {s.fund_id: s for s in db.scalars(select(Snapshot))}
    rows = []
    for m in db.scalars(select(Manager).order_by(Manager.manager_id)):
        history = tenures[m.manager_id]
        active = {t.fund_id for t in history if t.end_date is None}
        sizes = [snaps[k] for k in active if k in snaps and snaps[k].latest_size_cny is not None]
        dates = {s.latest_size_date for s in sizes}
        complete = len(dates) == 1 and None not in dates and len(sizes) == len(active)
        total = sum(s.latest_size_cny for s in sizes) if complete else None
        years = (
            Decimal((day - m.career_start).days) / Decimal("365.25")
            if m.career_start and day and day >= m.career_start
            else None
        )
        item = dict(
            **serialize(m, "manager_id", "name", "education"),
            career_start_date=m.career_start,
            career_years=fmt(years),
            managed_fund_count=len(active),
            managed_size_cny=fmt(total, 2),
            size_date=next(iter(dates)) if complete else None,
            representative_funds=[
                serialize(funds[k], "fund_id", "fund_name", "fund_code")
                for k in (m.representative_ids or [])
                if k in funds
            ],
            tenure_start_date=history[0].start_date if history else None,
            tenure_end_date=None if active else max((t.end_date for t in history), default=None),
            tenures=[serialize(t, "fund_id", "start_date", "end_date") for t in history],
            tenure_annualized_return=fmt(m.tenure_return),
        )
        item["meta"] = meta(
            db, [k for k, v in item.items() if (v is None or v == []) and k != "tenure_end_date"]
        )
        rows.append(item)
    return directory(rows, request.state.filters, paging)
