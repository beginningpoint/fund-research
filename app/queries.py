"""Parse the query once using the same parameter definitions exposed to the client."""

import re
from datetime import date
from decimal import Decimal

from fastapi import Request

from .common import Problem, publication


def parse(schema, raw):
    text = str(raw)
    if not isinstance(raw, (str, int)) or len(text) > min(schema.get("maxLength", 200), 200):
        raise ValueError
    if len(text.strip()) < schema.get("minLength", 0) or (
        "enum" in schema and text not in schema["enum"]
    ):
        raise ValueError
    if schema["type"] == "boolean":
        return {"true": True, "false": False}[text.lower()]
    if schema["type"] == "integer":
        if not re.fullmatch("[0-9]+", text) or not schema.get("minimum", 0) <= int(text) <= schema.get(
            "maximum", 2147483647
        ):
            raise ValueError
        return int(text)
    if schema.get("format") == "date":
        day = date.fromisoformat(text)
        if day.isoformat() != text:
            raise ValueError
        return day
    if "pattern" in schema:
        if not re.fullmatch(schema["pattern"], text) or len(text) > 23:
            raise ValueError
        return Decimal(text)
    return text.strip()


def filters(contract, method, path, values):
    spec = contract["paths"][path][method.lower()]
    supported = {p["name"]: p["schema"] for p in spec.get("parameters", []) if p.get("in") == "query"}
    parsed = {}
    for key, raw in values.items():
        try:
            parsed[key] = parse(supported[key], raw)
        except (ValueError, KeyError, TypeError):
            raise Problem(400, f"不支持的参数或参数值：{key}") from None
    for key, value in parsed.items():
        other = "max_" + key[4:]
        if key.startswith("min_") and other in parsed and value > parsed[other]:
            raise Problem(400, f"{key} 不能大于 {other}")
    return parsed


def check_query(request: Request):
    args = request.query_params
    if len(args) != len(args.multi_items()):
        raise Problem(400, "查询参数不能重复")
    path = request.scope["route"].path.removeprefix("/api/v1")
    request.state.filters = filters(request.app.state.contract, request.method, path, args)


def period(db, options):
    if "as_of_date" in options and options["as_of_date"] != publication(db):
        raise Problem(400, "仅支持当前发布日，尚未开放历史快照")
    return options.get("metric_period", "1y")
