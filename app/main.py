import logging
import os
from pathlib import Path

import yaml
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException

from . import (
    catalog,
    comparison,
    directories,
    governance,
    market,
    operations,
    portfolios,
    workflow,
)
from .common import Problem, timestamp, trace
from .db import database, now, uid
from .queries import check_query

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "docs/api/openapi.yaml"


def envelope(data, code="OK", message="成功"):
    return dict(
        code=code, message=message, data=data, trace_id=trace.get() or uid(), timestamp=timestamp(now())
    )


class Success(JSONResponse):
    def render(self, content):
        return super().render(envelope(content))


def error(exc):
    return JSONResponse(
        dict(**envelope(None, exc.code, exc.message), details=exc.details), status_code=exc.status
    )


def create_app(factory=None):
    app = FastAPI(
        title="基金研究工作台",
        version="0.4.0",
        default_response_class=Success,
        docs_url=None,
        redoc_url=None,
    )
    app.state.contract = yaml.safe_load(SPEC.read_text(encoding="utf-8"))
    app.openapi = lambda: app.state.contract
    app.state.db = factory or database()
    app.state.secure = os.getenv("SECURE_COOKIE", "0") == "1"
    origins = [
        x.strip()
        for x in os.getenv(
            "WEB_ORIGINS",
            "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:5176,http://localhost:5176",
        ).split(",")
        if x.strip()
    ]
    if "*" in origins:
        raise RuntimeError("携带会话的访问需要明确来源")
    for mod in (portfolios, directories, comparison, catalog, market, operations, workflow, governance):
        app.include_router(mod.router, prefix="/api/v1", dependencies=[Depends(check_query)])

    app.mount("/_swagger", StaticFiles(directory=ROOT / "static/swagger"), name="swagger")

    @app.get("/docs", include_in_schema=False)
    def docs():
        return get_swagger_ui_html(
            openapi_url="/openapi.json",
            title="基金研究 · 接口联调",
            swagger_js_url="/_swagger/swagger-ui-bundle.js",
            swagger_css_url="/_swagger/swagger-ui.css",
            swagger_favicon_url="/_swagger/favicon-32x32.png",
            swagger_ui_parameters={"validatorUrl": None, "defaultModelsExpandDepth": -1},
        )

    @app.get("/", include_in_schema=False)
    def index():
        return RedirectResponse("/docs")

    @app.get("/openapi.yaml", include_in_schema=False)
    def yaml_spec():
        return FileResponse(SPEC, media_type="application/yaml")

    @app.exception_handler(Problem)
    async def problem(request, exc):
        return error(exc)

    @app.exception_handler(RequestValidationError)
    async def validation(request, exc):
        details = [dict(field=".".join(map(str, e["loc"][1:])), reason=e["msg"]) for e in exc.errors()]
        if any(e["loc"][0] in ("query", "path") for e in exc.errors()):
            return error(Problem(400, "查询参数不合法", details=details))
        return error(Problem(422, "请求体不符合约定", details=details))

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        if exc.status_code == 404:
            return error(Problem(404, "接口不存在"))
        return error(Problem(400, "请求方法或内容不正确"))

    @app.exception_handler(IntegrityError)
    async def conflict(request, exc):
        return error(Problem(409, "数据约束冲突，请刷新后重试"))

    @app.exception_handler(SQLAlchemyError)
    async def unavailable(request, exc):
        logging.error("数据库访问失败：%s", type(exc).__name__)
        return error(Problem(503, "数据库不可用，请检查连接与初始化状态"))

    @app.middleware("http")
    async def guard(request: Request, call_next):
        trace.set(uid())
        if request.method in {"POST", "PUT", "DELETE", "PATCH"}:
            origin = request.headers.get("origin")
            same = str(request.base_url).rstrip("/")
            if (origin and origin != same and origin not in origins) or (
                not origin and request.headers.get("sec-fetch-site") == "cross-site"
            ):
                return error(Problem(403, "不接受此站点的写入请求"))
        try:
            response = await call_next(request)
        except Exception as exc:
            response = error(Problem(500, "服务内部错误"))
            logging.error("请求失败：%s %s", request.url.path, type(exc).__name__)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type"],
    )
    return app
