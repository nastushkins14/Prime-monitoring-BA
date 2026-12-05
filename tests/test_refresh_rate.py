import sqlite3
import sys
import xml.etree.ElementTree as ET

from contextlib import closing
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pandas as pd
import requests_mock

from prime.cbr import URL
from prime.cli import main as cli_main
from prime.fetch import get
from prime.report import build_report
from prime.store import get_rate


VARIANT = 41
DAY = date(2025, 5, 21)
CURRENCY = "CNY"
NEW_RATE = Decimal("12.0000")


def read_rates(db_path):
    """Получить все записи локальной базы."""
    with closing(sqlite3.connect(db_path)) as connection:
        return connection.execute("""
            SELECT on_date, currency, cbr_date, rate
            FROM fx_rates
            ORDER BY on_date, currency
        """).fetchall()


def modify_xml(content):
    """Изменить курс юаня в тестовой копии XML."""
    root = ET.fromstring(content)

    for valute in root.iter("Valute"):
        if valute.findtext("CharCode") == CURRENCY:

            nominal = Decimal(
                valute.findtext("Nominal")
            )

            value = NEW_RATE * nominal

            valute.find("Value").text = (
                f"{value:.4f}".replace(".", ",")
            )

            valute.find("VunitRate").text = (
                f"{NEW_RATE:.4f}".replace(".", ",")
            )

            return ET.tostring(
                root,
                encoding="windows-1251",
                xml_declaration=True,
            )

    raise ValueError("Валюта не найдена в XML")


def main():
    with TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "test_refresh.sqlite"

        # 1. Формируем исходный отчёт
        before = build_report(VARIANT, db_path)
        rates_before = read_rates(db_path)

        old_rate = get_rate(
            DAY, CURRENCY, db_path
        )

        assert len(rates_before) == 7
        assert before["revenue_fx"].notna().all()
        assert old_rate["rate"] != NEW_RATE

        print("\n=== До обновления ===")
        print(before.to_string(index=False))
        print("Записей в SQLite:", len(rates_before))

        # 2. Получаем и изменяем копию XML
        original_xml = get(
            URL,
            {"date_req": DAY.strftime("%d/%m/%Y")},
        )

        modified_xml = modify_xml(original_xml)

        failed_url = (
            f"{URL}?date_req="
            f"{DAY.strftime('%d/%m/%Y')}"
        )

        # 3. Запускаем команду обновления
        print("\n=== Принудительное обновление ===")

        with requests_mock.Mocker() as api:
            api.get(
                failed_url,
                content=modified_xml,
                status_code=200,
            )

            with patch.object(
                sys,
                "argv",
                [
                    "prime",
                    "refresh-rate",
                    "--variant",
                    str(VARIANT),
                    "--date",
                    DAY.isoformat(),
                    "--db",
                    str(db_path),
                ],
            ):
                cli_main()

            assert api.call_count == 1

            print("HTTP-запросов:", api.call_count)

        # 4. Повторно формируем отчёт
        with requests_mock.Mocker() as api:
            after = build_report(VARIANT, db_path)

            assert api.call_count == 0

        rates_after = read_rates(db_path)

        print("\n=== После обновления ===")
        print(after.to_string(index=False))
        print("Записей в SQLite:", len(rates_after))

        # 5. Проверяем отсутствие дублей
        assert len(rates_after) == len(rates_before) == 7

        changed_rates = [
            (old, new)
            for old, new in zip(
                rates_before, rates_after, strict=True
            )
            if old != new
        ]

        assert len(changed_rates) == 1

        assert (
            changed_rates[0][0][0]
            == changed_rates[0][1][0]
            == DAY.isoformat()
        )

        # 6. Проверяем неизменность платежных данных
        payment_columns = [
            "day",
            "attempts",
            "successful",
            "revenue_kopecks",
            "revenue_rub",
        ]

        pd.testing.assert_frame_equal(
            before[payment_columns],
            after[payment_columns],
        )

        # 7. Проверяем остальные дни
        pd.testing.assert_frame_equal(
            before.loc[before["day"] != DAY],
            after.loc[after["day"] != DAY],
        )

        # 8. Проверяем пересчёт валютной выручки
        old_row = before.loc[
            before["day"] == DAY
        ].iloc[0]

        new_row = after.loc[
            after["day"] == DAY
        ].iloc[0]

        assert new_row["rate"] == NEW_RATE

        assert (
            new_row["revenue_fx"]
            != old_row["revenue_fx"]
        )

        assert new_row["revenue_fx"] == Decimal(
            "96531.17"
        )

        print("\n=== Результат проверки ===")
        print("Дата:", DAY)
        print("Курс до:", old_row["rate"])
        print("Курс после:", new_row["rate"])
        print("Выручка RUB:", new_row["revenue_rub"])
        print("Выручка CNY до:", old_row["revenue_fx"])
        print("Выручка CNY после:", new_row["revenue_fx"])
        print("Изменено записей:", len(changed_rates))
        print("Дубликатов нет")
        print("Остальные данные не изменились")

    print("\nПроверка обновления курса пройдена!")


if __name__ == "__main__":
    main()