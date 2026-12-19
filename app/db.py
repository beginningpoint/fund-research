import os
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def uid():
    return uuid4().hex


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def database(url=None):
    url = url or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("请设置 DATABASE_URL；本地演示请运行 python -m app demo")
    engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def configure(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=15000")

    return sessionmaker(engine, expire_on_commit=False)


@contextmanager
def write(session):
    # Acquire SQLite's writer lock before reading mutable state in the demo.
    # InnoDB locks the corresponding rows with SELECT ... FOR UPDATE.
    try:
        if session.get_bind().dialect.name == "sqlite":
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        yield
        session.commit()
    except Exception:
        session.rollback()
        raise
