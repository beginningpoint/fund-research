"""Daily exchange OHLCV bars and their calendar-week/month aggregates."""

from itertools import groupby

from fastapi import APIRouter, Request
from sqlalchemy import select

from .analytics import shift
from .common import DB, Problem, ResearchReader, fmt, fund_or_404, meta, publication
from .models import Benchmark, ETFQuote, Quote

router = APIRouter()


def bucket(day, period):
    if period == "week":
        return day.isocalendar()[:2]
    if period == "month":
        return day.year, day.month
    return day


def valid_prices(row):
    return (
        None not in (row.open_price, row.high, row.low, row.close)
        and 0 < row.low <= row.open_price <= row.high
        and row.low <= row.close <= row.high
    )


def bars_from(rows, period):
    bars = []
    missing = set()
    for _, group in groupby(rows, lambda row: bucket(row.trade_date, period)):
        days = list(group)
        # Never turn a close-only series or an invalid day into a plausible candle.
        if not all(valid_prices(row) for row in days):
            missing.add("bars[].ohlc")
            continue
        volume = None
        if all(row.volume is not None and row.volume >= 0 for row in days):
            volume = fmt(sum(row.volume for row in days), 2)
        else:
            missing.add("bars[].volume")
        bars.append(
            dict(
                period_start=days[0].trade_date,
                date=days[-1].trade_date,
                open=fmt(days[0].open_price, 4),
                high=fmt(max(row.high for row in days), 4),
                low=fmt(min(row.low for row in days), 4),
                close=fmt(days[-1].close, 4),
                volume=volume,
            )
        )
    if not bars:
        missing.add("bars")
    return bars, sorted(missing)


def series(db, opts, kind, instrument_id, name, supported=True):
    day = publication(db)
    start, end = opts.get("start_date"), opts.get("end_date")
    if bool(start) != bool(end) or (start and start > end):
        raise Problem(400, "请成对提供起止日期，开始日不能晚于结束日")
    period = opts.get("period", "day")
    if not start and day:
        start, end = shift(day, -12), day
    bars, missing = [], ["bars"]
    if supported and day and start <= day:
        if kind == "etf":
            model, key = ETFQuote, ETFQuote.fund_id
        else:
            model, key = Quote, Quote.benchmark_id
        rows = db.scalars(
            select(model)
            .where(key == instrument_id, model.trade_date.between(start, min(end, day)))
            .order_by(model.trade_date)
        )
        bars, missing = bars_from(rows, period)
    info = meta(db, missing, not bars)
    return dict(
        instrument_type=kind,
        instrument_id=instrument_id,
        name=name,
        period=period,
        start_date=start,
        end_date=end,
        bars=bars,
        meta=info,
        status=info["data_status"] if supported else "unsupported",
    )


@router.get("/funds/{fund_id}/kline")
def etf_kline(fund_id: str, db: DB, user: ResearchReader, request: Request):
    fund = fund_or_404(db, fund_id)
    return series(
        db, request.state.filters, "etf", fund_id, fund.fund_name, supported=fund.is_listed_etf is True
    )


@router.get("/benchmarks/{benchmark_id}/kline")
def benchmark_kline(benchmark_id: str, db: DB, user: ResearchReader, request: Request):
    benchmark = db.get(Benchmark, benchmark_id)
    if not benchmark:
        raise Problem(404, "基准指数不存在")
    return series(db, request.state.filters, "benchmark", benchmark_id, benchmark.name)
