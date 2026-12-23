import argparse
import errno
import json
import os
import socket
import sys
from getpass import getpass
from http.client import HTTPConnection, HTTPException

import uvicorn
from sqlalchemy import inspect
from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateIndex, CreateTable

from .common import hash_password
from .db import Base, database, now
from .main import ROOT, create_app
from .migrate import upgrade
from .models import Job, SyncState, User
from .operations import log
from .seed import initialize, seed


def export():
    dialect = mysql.dialect()
    sql = ["-- MySQL 8.0.16+，在空库执行；不包含 DROP 或业务数据。", "SET NAMES utf8mb4;"]
    for t in Base.metadata.sorted_tables:
        sql.append(
            str(CreateTable(t).compile(dialect=dialect)).strip()
            + " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;"
        )
        sql.extend(
            str(CreateIndex(i).compile(dialect=dialect)) + ";"
            for i in sorted(t.indexes, key=lambda x: x.name)
        )
    sql.append("INSERT INTO sync_state (id) VALUES (1);")
    (ROOT / "db").mkdir(exist_ok=True)
    (ROOT / "db/schema.sql").write_text(
        "\n".join(x.rstrip() for x in "\n\n".join(sql).splitlines()) + "\n", encoding="utf-8"
    )


def is_research_service(port):
    """Only reuse this project's API, never send login details to an unknown listener."""
    conn = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", "/openapi.json")
        response = conn.getresponse()
        if response.status != 200:
            return False
        spec = json.loads(response.read(4 * 1024 * 1024))
        return (
            spec["info"]["title"] == "智投顾 · 基金研究工作台"
            and spec["info"]["version"] == "0.4.0"
            and spec["paths"]["/funds"]["get"]["operationId"] == "listFunds"
            and "/library-applications" in spec["paths"]
        )
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        return False
    finally:
        conn.close()


def run_demo(requested_port):
    ports = [requested_port] if requested_port is not None else range(8000, 8010)
    for port in ports:
        url = f"http://127.0.0.1:{port}/docs"
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                listener.bind(("127.0.0.1", port))
                listener.listen()
            except OSError as exc:
                if exc.errno not in (errno.EADDRINUSE, errno.EACCES) and getattr(
                    exc, "winerror", None
                ) not in (10048, 10013):
                    raise
                if is_research_service(port):
                    print(f"基金研究服务已在运行，请直接访问：{url}", flush=True)
                    if sys.stdin.isatty():
                        try:
                            input("按回车关闭本窗口，原服务继续运行。")
                        except (EOFError, KeyboardInterrupt):
                            pass
                    return
                print(f"端口 {port} 已被其他程序占用或不可用。")
                continue

            # Keep the same socket from selection through startup to avoid a second bind.
            folder = ROOT / "runtime"
            folder.mkdir(exist_ok=True)
            factory = database("sqlite:///" + (folder / "demo-v03.sqlite").as_posix())
            engine = factory.kw["bind"]
            if inspect(engine).has_table("research_portfolio"):
                upgrade(engine)
            seed(factory)
            config = uvicorn.Config(create_app(factory), host="127.0.0.1", port=port)
            print(f"演示模式：6 只模拟基金，非真实行情。接口文档 {url}", flush=True)
            print("演示账号：researcher、researcher2、admin，密码：Demo1234!", flush=True)
            if port != 8000:
                print(f"前端联调时请把 /api 代理到 http://127.0.0.1:{port}", flush=True)
            uvicorn.Server(config).run(sockets=[listener])
            return
    raise SystemExit("没有可用端口，请用 python -m app demo --port 8010 指定其他端口。")


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument(
        "command", choices=["init", "serve", "demo", "seed-demo", "create-user", "export", "recover"]
    )
    cli.add_argument("--port", type=int)
    cli.add_argument("--username")
    cli.add_argument("--role", choices=["researcher", "admin"], default="researcher")
    args = cli.parse_args()
    if args.port is not None and not 1 <= args.port <= 65535:
        cli.error("端口必须在 1 到 65535 之间")
    if args.command == "export":
        return export()
    if args.command == "demo":
        return run_demo(args.port)
    else:
        factory = database()
        if args.command == "init":
            return initialize(factory)
        if args.command == "seed-demo":
            return seed(factory)
        if args.command == "create-user":
            if not args.username or not args.username.strip() or len(args.username) > 80:
                cli.error("请指定 --username，最长 80 个字符")
            password = getpass("登录密码：")
            if not 8 <= len(password) <= 256 or password != getpass("确认密码："):
                cli.error("密码需要 8–256 个字符且两次输入一致")
            with factory.begin() as db:
                db.add(
                    User(
                        username=args.username,
                        display_name=args.username,
                        role=args.role,
                        password_hash=hash_password(password),
                    )
                )
            return
        if args.command == "recover":
            with factory.begin() as db:
                state = db.get(SyncState, 1, with_for_update=True)
                if state.active_job_id:
                    job = db.get(Job, state.active_job_id)
                    job.status, job.finished_at, job.error_message = (
                        "failed",
                        now(),
                        "服务中断，请重新提交",
                    )
                    log(db, job.job_id, job.error_message, "error")
                    state.active_job_id = None
            return
    uvicorn.run(
        create_app(factory),
        host=os.getenv("BIND_HOST", "127.0.0.1"),
        port=args.port or 8000,
    )


if __name__ == "__main__":
    main()
