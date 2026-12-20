"""Общий пул соединений и отдельная транзакция для каждого запроса."""

import os
from functools import cache

from psycopg.conninfo import conninfo_to_dict
from sqlalchemy import URL, create_engine, make_url
from sqlalchemy.orm import Session, sessionmaker


def database_url(value: str | None = None) -> URL:
    value = value or os.environ["DATABASE_URL"]
    if value.startswith(("postgresql://", "postgresql+psycopg://", "postgres://")):
        return make_url(value).set(drivername="postgresql+psycopg")

    # Поддерживаем прежний формат libpq, например host=/tmp dbname=assessment_testing.
    params = conninfo_to_dict(value)
    return URL.create(
        "postgresql+psycopg",
        username=params.pop("user", None),
        password=params.pop("password", None),
        database=params.pop("dbname", None),
        query=params,
    )


@cache
def sessions() -> sessionmaker[Session]:
    return sessionmaker(create_engine(database_url(), pool_pre_ping=True))
