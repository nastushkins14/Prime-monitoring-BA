import logging
from datetime import date, datetime, time, timedelta, timezone
from prime.config import get_engine, get_clickhouse_client

log = logging.getLogger(__name__)

SQL_POSTGRES = """
    SELECT
        (paid_at AT TIME ZONE 'UTC')::date AS day,
        COUNT(*) AS attempts,
        COUNT(*) FILTER (
            WHERE status = 'success'
        ) AS successful,
        COALESCE(
            SUM(amount) FILTER (
                WHERE status = 'success'
            ), 0
        ) * 100 AS revenue_kopecks
    FROM prime.payments
    WHERE paid_at >= :start
      AND paid_at < :end
    GROUP BY 1
    ORDER BY 1
"""


def period_bounds(first_day: date, last_day: date):
    """Получить границы периода в UTC."""
    start = datetime.combine(
        first_day, time.min, tzinfo=timezone.utc
    )
    end = datetime.combine(
        last_day + timedelta(days=1),
        time.min,
        tzinfo=timezone.utc,
    )
    return start, end


def postgres_payments(first_day: date, last_day: date):
    """Получить дневные показатели из PostgreSQL."""
    from sqlalchemy import text
    start, end = period_bounds(first_day, last_day)
    engine = get_engine()

    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text(SQL_POSTGRES),
                {"start": start, "end": end},
            ).fetchall()

        return [
            (day, int(attempts), int(successful), int(revenue))
            for day, attempts, successful, revenue in rows
        ]
    finally:
        engine.dispose()


SQL_CLICKHOUSE = """
    SELECT
        toDate(paid_at, 'UTC') AS day,
        count() AS attempts,
        countIf(status = 'success') AS successful,
        sumIf(amount, status = 'success') * 100
            AS revenue_kopecks
    FROM prime.payments
    WHERE paid_at >= {start:DateTime('UTC')}
      AND paid_at < {end:DateTime('UTC')}
    GROUP BY day
    ORDER BY day
"""


def clickhouse_payments(first_day: date, last_day: date):
    """Получить дневные показатели из ClickHouse."""
    start, end = period_bounds(first_day, last_day)
    client = get_clickhouse_client()

    try:
        rows = client.query(
            SQL_CLICKHOUSE,
            parameters={"start": start, "end": end},
        ).result_rows

        return [
            (day, int(attempts), int(successful), int(revenue))
            for day, attempts, successful, revenue in rows
        ]
    finally:
        client.close()

def fill_missing_days(
    rows: list,
    first_day: date,
    last_day: date,
) -> list:
    """Заполнить дни без платежей нулевыми показателями."""
    by_day = {row[0]: row for row in rows}
    result = []

    day = first_day

    while day <= last_day:
        result.append(
            by_day.get(day, (day, 0, 0, 0))
        )
        day += timedelta(days=1)

    return result

def compare_payments(
    first_day: date,
    last_day: date,
) -> list:
    """Сверить дневные показатели PostgreSQL и ClickHouse."""

    try:
        pg_rows = fill_missing_days(
            postgres_payments(first_day, last_day),
            first_day,
            last_day,
        )

    except Exception as error:
        log.error(
            "PostgreSQL: ошибка получения данных "
            "за период %s — %s. Причина: %s",
            first_day,
            last_day,
            type(error).__name__,
        )
        raise RuntimeError(
            "Не удалось получить данные PostgreSQL"
        ) from None

    try:
        ch_rows = fill_missing_days(
            clickhouse_payments(first_day, last_day),
            first_day,
            last_day,
        )

    except Exception as error:
        log.error(
            "ClickHouse: ошибка получения данных "
            "за период %s — %s. Причина: %s",
            first_day,
            last_day,
            type(error).__name__,
        )
        raise RuntimeError(
            "Не удалось получить данные ClickHouse"
        ) from None

    for pg_row, ch_row in zip(
        pg_rows, ch_rows, strict=True
    ):
        if pg_row != ch_row:
            raise ValueError(
                f"Расхождение за {pg_row[0]}: "
                f"PostgreSQL={pg_row}, "
                f"ClickHouse={ch_row}"
            )

    return pg_rows