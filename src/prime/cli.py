import pandas as pd
from prime.benchmark import run_benchmarks
import argparse
import logging
from pathlib import Path

from prime.log import setup_logging
from prime.report import build_report
from prime.store import DB_PATH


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

    args = parser.parse_args()

    setup_logging()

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
            # В том числе расхождения между базами.
            log.error("%s", error)
            raise SystemExit(1) from None

        except Exception as error:
            # Не выводим параметры подключения.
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
           