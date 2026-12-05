import sqlite3

from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import requests_mock

from prime.cbr import URL
from prime.log import setup_logging
from prime.report import build_report
from prime.variants import get_variant


VARIANT = 41

def mock_successful_rates(api):
    """Зарегистрировать тестовые ответы ЦБ."""

    rates = {
        17: ("17.05.2025", "11,1593"),
        18: ("17.05.2025", "11,1593"),
        19: ("17.05.2025", "11,1593"),
        20: ("20.05.2025", "11,1179"),
        21: ("21.05.2025", "11,1625"),
        22: ("22.05.2025", "11,0876"),
        23: ("23.05.2025", "11,0101"),
    }

    for day, (cbr_date, rate) in rates.items():
        xml = f"""<?xml version="1.0" encoding="UTF-8"?>
        <ValCurs Date="{cbr_date}">
            <Valute>
                <CharCode>CNY</CharCode>
                <Nominal>1</Nominal>
                <Value>{rate}</Value>
                <VunitRate>{rate}</VunitRate>
            </Valute>
        </ValCurs>
        """

        api.get(
            f"{URL}?date_req={day}/05/2025",
            content=xml.encode("utf-8"),
            status_code=200,
        )

def count_rates(db_path: Path) -> int:
    """Посчитать количество сохранённых курсов."""
    with closing(sqlite3.connect(db_path)) as connection:
        return connection.execute(
            "SELECT COUNT(*) FROM fx_rates"
        ).fetchone()[0]


def check_report(report: pd.DataFrame, missing: int):
    """Проверить полноту отчёта."""
    assert len(report) == 7
    assert report["revenue_rub"].notna().all()
    assert report["revenue_fx"].isna().sum() == missing


def main():
    setup_logging()

    first_day, last_day, currency = get_variant(VARIANT)

    failed_day = date(2025, 5, 21)
    failed_url = (
        f"{URL}?date_req="
        f"{failed_day.strftime('%d/%m/%Y')}"
    )

    with TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "test_503.sqlite"

        # Проверка 1: ошибка 503
        print("\n=== Проверка 1: HTTP 503 ===")

        with requests_mock.Mocker() as api:
            mock_successful_rates(api)
            failed = api.get(
                failed_url,
                status_code=503,
            )

            report_1 = build_report(VARIANT, db_path)

            assert failed.call_count == 3
            assert api.call_count == 9
            assert count_rates(db_path) == 6

            check_report(report_1, missing=1)

            row = report_1.loc[
                report_1["day"] == failed_day
            ].iloc[0]

            assert row["rate_status"] == "HTTP 503"
            assert pd.isna(row["revenue_fx"])

            print("Запросов всего:", api.call_count)
            print("Попыток за проблемный день:", failed.call_count)
            print("Записей в SQLite:", count_rates(db_path))
            print(report_1.fillna("").to_string(index=False))
            print("Проверка 1: OK")

        # Проверка 2: восстановление ЦБ
        print("\n=== Проверка 2: восстановление ===")

        with requests_mock.Mocker() as api:
            mock_successful_rates(api)
            report_2 = build_report(VARIANT, db_path)

            assert api.call_count == 1
            assert count_rates(db_path) == 7

            assert (
                api.request_history[0].qs["date_req"][0]
                == failed_day.strftime("%d/%m/%Y")
            )

            check_report(report_2, missing=0)

            pd.testing.assert_series_equal(
                report_1["revenue_rub"],
                report_2["revenue_rub"],
            )

            print("Запросов всего:", api.call_count)
            print("Записей в SQLite:", count_rates(db_path))
            print(report_2.to_string(index=False))
            print("Проверка 2: OK")

        # Проверка 3: полный кэш
        print("\n=== Проверка 3: повторный запуск ===")

        with requests_mock.Mocker() as api:
            mock_successful_rates(api)
            report_3 = build_report(VARIANT, db_path)

            assert api.call_count == 0
            assert count_rates(db_path) == 7

            pd.testing.assert_frame_equal(
                report_2, report_3
            )

            print("Запросов всего:", api.call_count)
            print("Записей в SQLite:", count_rates(db_path))
            print("Отчёты полностью совпадают")
            print("Проверка 3: OK")

        # Проверка 4: ошибка 403 на новой базе
        print("\n=== Проверка 4: HTTP 403 ===")

        db_403 = Path(tmp) / "test_403.sqlite"

        with requests_mock.Mocker() as api:
            mock_successful_rates(api)
            failed = api.get(
                failed_url,
                status_code=403,
            )

            report_4 = build_report(VARIANT, db_403)

            assert failed.call_count == 1
            assert api.call_count == 7
            assert count_rates(db_403) == 6

            check_report(report_4, missing=1)

            row = report_4.loc[
                report_4["day"] == failed_day
            ].iloc[0]

            assert row["rate_status"] == "HTTP 403"
            assert pd.isna(row["revenue_fx"])

            pd.testing.assert_series_equal(
                report_2["revenue_rub"],
                report_4["revenue_rub"],
            )

            print("Запросов всего:", api.call_count)
            print("Попыток за проблемный день:", failed.call_count)
            print("Записей в SQLite:", count_rates(db_403))
            print(report_4.fillna("").to_string(index=False))
            print("Проверка 4: OK")

    print("\nВсе четыре проверки пройдены!")


if __name__ == "__main__":
    main()