from io import BytesIO
from typing import Annotated

from fastapi import APIRouter, Request, Response
from openpyxl import Workbook
from pydantic import ConfigDict, Field
from sqlalchemy import delete, select

from .catalog import filtered, joined, summaries
from .common import (
    DB,
    Actor,
    Page,
    Problem,
    Researcher,
    paginate,
    publication,
    serialize,
)
from .db import now, write
from .models import Fund, Member, Portfolio
from .queries import filters, period
from .workflow import Body

router = APIRouter()
Id = Annotated[str, Field(min_length=1, max_length=64)]
Name = Annotated[str, Field(min_length=1, max_length=100)]
Ids = Annotated[list[Id], Field(min_length=1, max_length=500)]


class Create(Body):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: Name
    description: str = Field(default="", max_length=500)
    fund_ids: Ids | None = None
    criteria: dict | None = None


class Edit(Body):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: Name | None = None
    description: str = Field(default="", max_length=500)
    fund_ids: Ids | None = None
    version: int = Field(strict=True, ge=1)


def workbook(rows, name):
    wb = Workbook()
    sheet = wb.active
    sheet.title = "基金列表"
    columns = {
        "fund_code": "基金代码",
        "fund_name": "基金名称",
        "fund_type": "类型",
        "risk_level": "风险等级",
        "nav_date": "净值日期",
        "unit_nav": "单位净值",
        "latest_size_cny": "规模（元）",
        "metric_period": "风险周期",
        "max_drawdown": "最大回撤（比例）",
        "return_1m": "近1月收益",
        "return_3m": "近3月收益",
        "return_6m": "近6月收益",
        "return_1y": "近1年收益",
        "return_3y": "近3年收益",
    }
    sheet.append(list(columns.values()))
    sheet.freeze_panes = "C2"
    for i, row in enumerate(rows, 2):
        for j, k in enumerate(columns, 1):
            value = row.get(k)
            if value is not None:
                cell = sheet.cell(i, j, str(value))
                cell.data_type = "s"
    for col in sheet.columns:
        sheet.column_dimensions[col[0].column_letter].width = 24
    sheet.auto_filter.ref = sheet.dimensions
    buf = BytesIO()
    wb.save(buf)
    return Response(
        buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'},
    )


@router.get("/funds/export")
def export_funds(db: DB, user: Actor, request: Request):
    opts = request.state.filters
    rows = db.execute(filtered(db, user, opts)).all()
    return workbook(summaries(db, request, rows, period(db, opts)), "funds")


def owned(db, user, key, lock=False):
    q = select(Portfolio).filter_by(owner_id=user.user_id, portfolio_id=key)
    obj = db.scalar(q.with_for_update() if lock else q)
    if not obj:
        raise Problem(404, "组合不存在")
    return obj


def members(db, obj):
    return [
        m.snapshot or serialize(db.get(Fund, m.fund_id), "fund_id", "fund_code", "fund_name")
        for m in db.scalars(
            select(Member).filter_by(portfolio_id=obj.portfolio_id).order_by(Member.position)
        )
    ]


def show(db, obj):
    items = members(db, obj)
    return dict(
        **serialize(obj),
        fund_ids=[i["fund_id"] for i in items],
        fund_count=len(items),
        members=[{k: i[k] for k in ("fund_id", "fund_code", "fund_name")} for i in items],
    )


def replace(db, user, request, obj, ids, criteria=None):
    if (ids is None) == (criteria is None):
        raise Problem(422, "请指定基金列表或筛选条件之一")
    if ids:
        if len(set(ids)) != len(ids):
            raise Problem(422, "基金不能重复")
        found = {row[0].fund_id: row for row in db.execute(joined(user).where(Fund.fund_id.in_(ids)))}
        if len(found) != len(ids):
            raise Problem(404, "包含不存在的基金")
        rows = [found[k] for k in ids]
        term = "1y"
    else:
        if not criteria or {"page", "page_size"} & criteria.keys():
            raise Problem(422, "请提供不含分页的有效条件")
        opts = filters(request.app.state.contract, "get", "/funds", criteria)
        rows = db.execute(filtered(db, user, opts).limit(501)).all()
        if not 1 <= len(rows) <= 500:
            raise Problem(422, "组合限定为 1 到 500 只基金")
        term = period(db, opts)
    obj.criteria = criteria or {}
    obj.data_date = publication(db)
    db.flush()
    db.execute(delete(Member).filter_by(portfolio_id=obj.portfolio_id))
    for i, item in enumerate(summaries(db, request, rows, term)):
        snap = {
            k: item[k]
            for k in (
                "fund_id",
                "fund_code",
                "fund_name",
                "fund_type",
                "risk_level",
                "unit_nav",
                "latest_size_cny",
                "metric_period",
                "max_drawdown",
                "return_1m",
                "return_3m",
                "return_6m",
                "return_1y",
                "return_3y",
            )
        }
        snap["nav_date"] = str(item["nav_date"]) if item["nav_date"] else None
        db.add(Member(portfolio_id=obj.portfolio_id, position=i, fund_id=item["fund_id"], snapshot=snap))
    db.flush()


@router.get("/portfolios")
def portfolios(db: DB, user: Researcher, paging: Page):
    q = (
        select(Portfolio)
        .filter_by(owner_id=user.user_id)
        .order_by(Portfolio.updated_at.desc(), Portfolio.portfolio_id)
    )
    return paginate(db, q, paging, lambda obj: show(db, obj))


@router.post("/portfolios", status_code=201)
def create(db: DB, user: Researcher, request: Request, body: Create):
    with write(db):
        obj = Portfolio(owner_id=user.user_id, name=body.name, description=body.description)
        db.add(obj)
        with db.no_autoflush:
            replace(db, user, request, obj, body.fund_ids, body.criteria)
        return show(db, obj)


@router.get("/portfolios/{portfolio_id}")
def detail(portfolio_id: str, db: DB, user: Researcher):
    return show(db, owned(db, user, portfolio_id))


@router.put("/portfolios/{portfolio_id}")
def edit(portfolio_id: str, db: DB, user: Researcher, request: Request, body: Edit):
    with write(db):
        obj = owned(db, user, portfolio_id, True)
        if body.version != obj.version:
            raise Problem(409, "组合已被更新")
        if not body.name and not body.fund_ids and "description" not in body.model_fields_set:
            raise Problem(422, "请指定新的名称、说明或成员")
        if body.name:
            obj.name = body.name
        if "description" in body.model_fields_set:
            obj.description = body.description
        if body.fund_ids:
            replace(db, user, request, obj, body.fund_ids)
        obj.version += 1
        obj.updated_at = now()
        return show(db, obj)


@router.delete("/portfolios/{portfolio_id}")
def remove(portfolio_id: str, db: DB, user: Researcher):
    with write(db):
        obj = owned(db, user, portfolio_id, True)
        db.execute(delete(Member).filter_by(portfolio_id=obj.portfolio_id))
        db.delete(obj)
        return dict(completed=True)


@router.get("/portfolios/{portfolio_id}/export")
def export_portfolio(portfolio_id: str, db: DB, user: Researcher):
    return workbook(members(db, owned(db, user, portfolio_id)), "portfolio")
