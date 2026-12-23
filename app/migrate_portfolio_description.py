"""Add the portfolio description column without replacing existing records.

Run once before restarting the updated backend:
    python -m app.migrate_portfolio_description
Uses DATABASE_URL from the deployment environment; never prints credentials.
"""
from sqlalchemy import inspect

from .db import database


def main():
    factory = database()
    engine = factory.kw["bind"]
    try:
        if engine.dialect.name not in ("sqlite", "mysql", "mariadb"):
            raise RuntimeError("此迁移仅支持 SQLite 和 MySQL／MariaDB")
        columns = inspect(engine).get_columns("research_portfolio")
        if any(column["name"] == "description" for column in columns):
            print("description column already exists; no changes made")
            return
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "ALTER TABLE research_portfolio "
                "ADD COLUMN description VARCHAR(500) NOT NULL DEFAULT ''"
            )
        print("Added description column; existing portfolios keep an empty description")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
