import argparse
import json
import logging
import subprocess
import sys

from datetime import date, timedelta
from statistics import median
from time import perf_counter

from prime.config import get_engine, get_clickhouse_client
from prime.log import setup_logging
from prime.variants import get_variant
from prime.payments import (
    SQL_POSTGRES,
    SQL_CLICKHOUSE,
    period_bounds,
    compare_payments,
)


log = logging.getLogger(__name__)


def peak_mib() -> float:
    """Пиковая резидентная память процесса Python, МиБ."""

    if sys.platform == "win32":
        import psutil

        return (
            psutil.Process().memory_info().peak_wset
            / 2**20
        )

    import resource
    peak = resource.getrusage(
        resource.RUSAGE_SELF
    ).ru_maxrss

    return peak / (
        2**20 if sys.platform == "darwin" else 2**10
    )


def measure(query, repeats: int) -> dict:
    """Выполнить прогрев и измерить время запросов."""
    query()

    timings = []

    for _ in range(repeats):
        started = perf_counter()

        rows = query()

        elapsed = (perf_counter() - started) * 1000
        timings.append(elapsed)

    return {
        "timings_ms": timings,
        "median_ms": median(timings),
        "peak_mib": peak_mib(),
        "rows": len(rows),
    }


def benchmark_postgres(
    first_day: date,
    last_day: date,
    repeats: int = 5,
) -> dict:
    """Измерить производительность PostgreSQL."""
    from sqlalchemy import text
    start, end = period_bounds(first_day, last_day)

    engine = get_engine()

    try:
        with engine.connect() as connection:

            def query():
                return connection.execute(
                    text(SQL_POSTGRES),
                    {"start": start, "end": end},
                ).fetchall()

            return measure(query, repeats)

    finally:
        engine.dispose()


def benchmark_clickhouse(
    first_day: date,
    last_day: date,
    repeats: int = 5,
) -> dict:
    """Измерить производительность ClickHouse."""
    start, end = period_bounds(first_day, last_day)

    client = get_clickhouse_client()

    try:

        def query():
            return client.query(
                SQL_CLICKHOUSE,
                parameters={
                    "start": start,
                    "end": end,
                },
            ).result_rows

        return measure(query, repeats)

    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--backend",
        choices=["postgres", "clickhouse"],
        required=True,
    )

    parser.add_argument(
        "--variant",
        type=int,
        required=True,
    )

    parser.add_argument(
        "--repeats",
        type=int,
        default=5,
    )

    parser.add_argument(
        "--days",
        type=int,
        default=7,
    )

    args = parser.parse_args()

    if args.repeats < 3:
        parser.error("Необходимо минимум три повтора")

    if args.days < 1:
        parser.error("Период должен быть положительным")

    first_day, _, _ = get_variant(args.variant)

    last_day = first_day + timedelta(
        days=args.days - 1
    )

    try:
        if args.backend == "postgres":
            result = benchmark_postgres(
                first_day, last_day, args.repeats
            )
        else:
            result = benchmark_clickhouse(
                first_day, last_day, args.repeats
            )

    except Exception as error:
        setup_logging()

        log.error(
            "Ошибка бенчмарка %s: %s",
            args.backend,
            type(error).__name__,
        )

        raise SystemExit(1) from None

    print(json.dumps(result))

def run_benchmarks(
    variant: int,
    days: int = 7,
    repeats: int = 5,
) -> list:
    """Сравнить две БД в отдельных процессах Python."""

    if repeats < 3:
        raise ValueError("Необходимо минимум три повтора")

    if days < 1:
        raise ValueError("Период должен быть положительным")

    first_day, _, _ = get_variant(variant)
    last_day = first_day + timedelta(days=days - 1)

    payments = compare_payments(first_day, last_day)

    attempts = sum(row[1] for row in payments)

    results = []

    for backend in ("postgres", "clickhouse"):
        process = subprocess.run(
            [
                sys.executable,
                "-m",
                "prime.benchmark",
                "--backend",
                backend,
                "--variant",
                str(variant),
                "--days",
                str(days),
                "--repeats",
                str(repeats),
            ],
            capture_output=True,
            text=True,
        )

        if process.returncode != 0:
            raise RuntimeError(
                f"Ошибка замера {backend}, "
                f"код завершения: {process.returncode}"
            )

        result = json.loads(process.stdout)

        result["backend"] = backend
        result["first_day"] = first_day
        result["last_day"] = last_day
        result["days"] = days
        result["attempts"] = attempts

        results.append(result)

    return results

if __name__ == "__main__":
    main()
