from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd

from prime.variants import get_variant
from prime.payments import compare_payments
from prime.exchange_rates import load_rate
from prime.store import DB_PATH, init_db


def build_report(
    variant: int,
    db_path: Path = DB_PATH,
) -> pd.DataFrame:
    """Сформировать недельный отчёт по выручке."""

    first_day, last_day, currency = get_variant(variant)

    payments = compare_payments(first_day, last_day)

    init_db(db_path)

    result = []

    for day, attempts, successful, revenue_kopecks in payments:

        revenue_rub = Decimal(revenue_kopecks) / 100

        fx_rate, error = load_rate(
            day, currency, db_path
        )

        row = {
            "day": day,
            "attempts": attempts,
            "successful": successful,
            "revenue_kopecks": revenue_kopecks,
            "revenue_rub": revenue_rub,
            "currency": currency,
            "cbr_date": None,
            "rate": None,
            "revenue_fx": None,
            "rate_status": error or "OK",
        }

        if fx_rate is not None:
            row["cbr_date"] = fx_rate["cbr_date"]
            row["rate"] = fx_rate["rate"]

            row["revenue_fx"] = (
                revenue_rub / fx_rate["rate"]
            ).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )

        result.append(row)

    return pd.DataFrame(result)