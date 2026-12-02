from datetime import date, timedelta

def get_variant(variant: int) -> tuple[date, date, str]:
    """Определить период отчёта и валюту по номеру варианта."""
    if variant < 1:
        raise ValueError("Номер варианта должен быть положительным")

    first_day = date(2025, 4, 7) + timedelta(days=variant - 1)
    last_day = first_day + timedelta(days=6)

    currencies = ("USD", "CNY", "JPY")
    currency = currencies[(variant - 1) % 3]

    return first_day, last_day, currency