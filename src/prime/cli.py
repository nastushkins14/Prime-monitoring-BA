import argparse
import logging
from datetime import date
from pathlib import Path

import pandas as pd

from prime.benchmark import run_benchmarks
from prime.exchange_rates import load_rate
from prime.log import setup_logging
from prime.report import build_report
from prime.store import DB_PATH, init_db, get_rate
from prime.variants import get_variant


log = logging.getLogger("prime")


def main():
    parser = argparse.ArgumentParser(
        prog="prime",
        description="Мониторинг подписки ПРАЙМ",
    )

    commands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    # Настройка команды report
    report_cmd = commands.add_parser(
        "report",
        help="Недельный отчёт по выручке",
    )

    report_cmd.add_argument(
        "--variant",
        type=int,
        required=True,
        help="Номер варианта",
    )

    report_cmd.add_argument(
        "--db",
        type=Path,
        default=DB_PATH,
        help="Путь к локальной базе курсов",
    )

    # Настройка команды benchmark
    benchmark_cmd = commands.add_parser(
        "benchmark",
        help="Сравнение PostgreSQL и ClickHouse",
    )

    benchmark_cmd.add_argument(
        "--variant",
        type=int,
        required=True,
    )

    benchmark_cmd.add_argument(
        "--days",
        type=int,
        default=7,
    )

    benchmark_cmd.add_argument(
        "--repeats",
        type=int,
        default=5,
    )

    # Настройка команды refresh-rate
    refresh_cmd = commands.add_parser(
        "refresh-rate",
        help="Принудительное обновление курса ЦБ",
    )

    refresh_cmd.add_argument(
        "--variant",
        type=int,
        required=True,
    )

    refresh_cmd.add_argument(
        "--date",
        type=date.fromisoformat,
        required=True,
        help="Дата в формате YYYY-MM-DD",
    )

    refresh_cmd.add_argument(
        "--db",
        type=Path,
        default=DB_PATH,
    )

    # Чтение аргументов и настройка логирования
    args = parser.parse_args()

    setup_logging()

    # Формирование недельного отчёта
    if args.command == "report":
        log.info(
            "Формирование отчёта, вариант %d",
            args.variant,
        )

        try:
            report = build_report(
                args.variant,
                args.db,
            )

        except ValueError as error:
            log.error("%s", error)
            raise SystemExit(1) from None

        except Exception as error:
            log.error(
                "Ошибка формирования отчёта: %s",
                type(error).__name__,
            )
            raise SystemExit(1) from None

        print(
            report.fillna("").to_string(index=False)
        )

        log.info(
            "Отчёт сформирован: %d строк",
            len(report),
        )

    # Сравнение производительности СУБД
    elif args.command == "benchmark":
        try:
            results = run_benchmarks(
                args.variant,
                args.days,
                args.repeats,
            )

        except ValueError as error:
            log.error("%s", error)
            raise SystemExit(1) from None

        except Exception as error:
            log.error(
                "Ошибка бенчмарка: %s",
                type(error).__name__,
            )
            raise SystemExit(1) from None

        for row in results:
            row["timings_ms"] = ", ".join(
                f"{value:.2f}"
                for value in row["timings_ms"]
            )

            row["median_ms"] = round(
                row["median_ms"], 2
            )

            row["peak_mib"] = round(
                row["peak_mib"], 2
            )

        print(
            pd.DataFrame(results).to_string(index=False)
        )

        log.info(
            "Бенчмарк завершён: вариант %d, "
            "дней %d, повторов %d",
            args.variant,
            args.days,
            args.repeats,
        )

    # Принудительное обновление валютного курса
    elif args.command == "refresh-rate":
        first_day, last_day, currency = get_variant(
            args.variant
        )

        if not first_day <= args.date <= last_day:
            parser.error(
                "Дата должна входить в период варианта"
            )

        init_db(args.db)

        old_rate = get_rate(
            args.date, currency, args.db
        )

        new_rate, error = load_rate(
            args.date,
            currency,
            args.db,
            force=True,
        )

        if error is not None:
            log.error(
                "Не удалось обновить курс: %s",
                error,
            )
            raise SystemExit(1) from None

        print(f"Дата: {args.date}")
        print(f"Валюта: {currency}")

        print(
            "Старый курс:",
            old_rate["rate"] if old_rate else "Нет",
        )

        print("Новый курс:", new_rate["rate"])
        print("Дата курса ЦБ:", new_rate["cbr_date"])

        log.info(
            "Курс %s за %s обновлён",
            currency,
            args.date,
        )