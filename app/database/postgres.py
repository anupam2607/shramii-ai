import os

from sqlalchemy import URL, create_engine, text

from app.core.config import SCHEMA

url = URL.create(
    "postgresql+psycopg",
    username="repair",
    password=os.getenv("POSTGRES_PASSWORD"),
    host=os.getenv("PGHOST", "127.0.0.1"),
    port=int(os.getenv("PGPORT", "55432")),
    database="repair",
)
engine = create_engine(
    url,
    pool_pre_ping=True,
    connect_args={"options": f"-csearch_path={SCHEMA}", "connect_timeout": 5},
)


def run(db, sql, **params):
    return db.execute(text(sql), params)


def rows(db, sql, **params):
    return [dict(r) for r in run(db, sql, **params).mappings()]


def one(db, sql, **params):
    row = run(db, sql, **params).mappings().one_or_none()
    return dict(row) if row else None


def create_schema():
    with engine.begin() as db:
        db.exec_driver_sql(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"')
