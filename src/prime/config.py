"""Подключение к учебным базам ПРАЙМ.

Настройки подключения хранятся в файле .env.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from dotenv import find_dotenv, load_dotenv

if TYPE_CHECKING:
    from sqlalchemy import Engine


def get_engine() -> Engine:
    """Вернуть движок SQLAlchemy к базе ПРАЙМ."""
    from sqlalchemy import create_engine

    load_dotenv(find_dotenv(usecwd=True))

    dsn = os.environ.get("PRIME_DSN")

    if not dsn:
        raise RuntimeError(
            "Не найдена переменная PRIME_DSN. "
            "Получите настройки через /db в боте курса."
        )

    return create_engine(dsn)


def get_clickhouse_client():
    """Вернуть клиент для подключения к ClickHouse."""
    import clickhouse_connect

    load_dotenv(find_dotenv(usecwd=True))

    return clickhouse_connect.get_client(
        host=os.environ["CH_HOST"],
        port=int(os.environ["CH_PORT"]),
        username=os.environ["CH_USER"],
        password=os.environ["CH_PASSWORD"],
        database=os.environ["CH_DATABASE"],
        secure=True,
    )