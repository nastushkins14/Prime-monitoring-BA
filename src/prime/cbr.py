from datetime import date, datetime
from decimal import Decimal
import xml.etree.ElementTree as ET

from prime.fetch import get


URL = "https://www.cbr.ru/scripts/XML_daily.asp"


def parse_rate(content: bytes, currency: str):
    """Извлечь дату курса и стоимость одной единицы валюты."""
    root = ET.fromstring(content)

    cbr_date = datetime.strptime(
        root.attrib["Date"], "%d.%m.%Y"
    ).date()

    for valute in root.iter("Valute"):
        if valute.findtext("CharCode") == currency:

            unit_rate = valute.findtext("VunitRate")

            if unit_rate:
                rate = Decimal(unit_rate.replace(",", "."))
            else:
                value = Decimal(
                    valute.findtext("Value").replace(",", ".")
                )
                nominal = Decimal(valute.findtext("Nominal"))
                rate = value / nominal

            if not rate.is_finite() or rate <= 0:
                raise ValueError("Некорректное значение курса")

            return cbr_date, rate

    raise ValueError(f"Валюта {currency} не найдена в XML")


def fetch_rate(day: date, currency: str):
    """Получить курс заданной валюты на выбранный день."""
    content = get(
        URL,
        {"date_req": day.strftime("%d/%m/%Y")},
    )

    cbr_date, rate = parse_rate(content, currency)

    return {
        "on_date": day,
        "cbr_date": cbr_date,
        "currency": currency,
        "rate": rate,
    }