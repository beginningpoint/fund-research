"""Upgrade a 0.3 database, including the local portfolio-description variant.

Stop the service and run python -m app.migrate with the target DATABASE_URL.
"""

from sqlalchemy import inspect
from sqlalchemy.schema import CreateColumn

from .db import Base, database
from .models import Attribution, ETFQuote, Fund, Portfolio, Snapshot

ADDITIONS = {
    Portfolio: ("description",),
    Fund: ("is_listed_etf",),
    Snapshot: ("scoring_version", "external_as_of_date"),
    Attribution: ("model_version",),
}


def upgrade(engine):
    if engine.dialect.name not in ("mysql", "mariadb", "sqlite"):
        raise RuntimeError("迁移仅支持 SQLite 和 MySQL/MariaDB")
    with engine.begin() as conn:
        schema = inspect(conn)
        tables = set(schema.get_table_names())
        if (
            not all(model.__tablename__ in tables for model in ADDITIONS)
            or "library_history" not in tables
        ):
            raise RuntimeError("请检查目标库，须先初始化或升级至 0.3")
        for model, names in ADDITIONS.items():
            table = model.__table__
            existing = {c["name"] for c in schema.get_columns(table.name)}
            for name in names:
                if name not in existing:
                    column = CreateColumn(table.c[name]).compile(dialect=conn.dialect)
                    conn.exec_driver_sql(f"ALTER TABLE {table.name} ADD COLUMN {column}")
        Base.metadata.create_all(conn, tables=[ETFQuote.__table__], checkfirst=True)


def main():
    engine = database().kw["bind"]
    try:
        upgrade(engine)
        print("0.4 数据库结构已就绪；已有字段和组合记录保留。")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
