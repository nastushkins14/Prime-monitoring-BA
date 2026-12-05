import logging
from datetime import date
from decimal import InvalidOperation, DivisionByZero
from pathlib import Path
from xml.etree.ElementTree import ParseError

import requests

from prime.cbr import fetch_rate
from prime.store import DB_PATH, get_rate, save_rate


log = logging.getLogger(__name__)


def load_rate(
    day: date,
    currency: str,
    db_path: Path = DB_PATH,
    *,
    force: bool = False,
):
    """Получить курс из локальной базы или загрузить из ЦБ."""

    cached = (
    None if force
    else get_rate(day, currency, db_path)
    )

    if cached is not None:
        log.info(
            "%s %s: курс получен из SQLite",
            day, currency,
        )
        return cached, None

    try:
        row = fetch_rate(day, currency)

    except requests.RequestException as error:
        if error.response is not None:
            reason = f"HTTP {error.response.status_code}"
        else:
            reason = type(error).__name__

    except (
        ParseError,
        ValueError,
        KeyError,
        AttributeError,
        TypeError,
        InvalidOperation,
        DivisionByZero,
    ) as error:
        reason = f"Некорректный XML: {type(error).__name__}"

    else:
        save_rate(row, db_path)

        log.info(
            "%s %s: курс загружен из ЦБ",
            day, currency,
        )
        return row, None

    log.warning(
        "%s %s: курс недоступен — %s",
        day, currency, reason,
    )

    return None, reason