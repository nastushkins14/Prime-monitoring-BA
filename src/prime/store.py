import sqlite3

from contextlib import closing
from datetime import date
from decimal import Decimal
from pathlib import Path


DB_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "fx_rates.sqlite"
)


def init_db(db_path: Path = DB_PATH):
    """Создать локальную базу и таблицу курсов."""
    db_path.parent.mkdir(parents=True, exist_ok=True)

    with closing(sqlite3.connect(db_path)) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS fx_rates (
                on_date TEXT NOT NULL,
                currency TEXT NOT NULL,
                cbr_date TEXT NOT NULL,
                rate TEXT NOT NULL,
                PRIMARY KEY (on_date, currency)
            )
        """)
        connection.commit()


def save_rate(row: dict, db_path: Path = DB_PATH):
    """Сохранить или обновить валютный курс."""
    with closing(sqlite3.connect(db_path)) as connection:
        connection.execute("""
            INSERT INTO fx_rates (
                on_date, currency, cbr_date, rate
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT (on_date, currency)
            DO UPDATE SET
                cbr_date = excluded.cbr_date,
                rate = excluded.rate
        """, (
            row["on_date"].isoformat(),
            row["currency"],
            row["cbr_date"].isoformat(),
            str(row["rate"]),
        ))
        connection.commit()


def get_rate(
    day: date,
    currency: str,
    db_path: Path = DB_PATH,
):
    """Получить сохранённый курс за выбранный день."""
    with closing(sqlite3.connect(db_path)) as connection:
        row = connection.execute("""
            SELECT on_date, currency, cbr_date, rate
            FROM fx_rates
            WHERE on_date = ?
              AND currency = ?
        """, (
            day.isoformat(),
            currency,
        )).fetchone()

    if row is None:
        return None

    return {
        "on_date": date.fromisoformat(row[0]),
        "currency": row[1],
        "cbr_date": date.fromisoformat(row[2]),
        "rate": Decimal(row[3]),
    }