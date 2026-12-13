"""Load the cleaned CSV into SQLite (data/output.db) using src/schema.sql."""
from __future__ import annotations

import logging
import sqlite3

import pandas as pd

from src import config
from src.cleaner import COLUMNS

log = logging.getLogger(__name__)


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(config.SCHEMA_SQL.read_text(encoding="utf-8"))


def load(df: pd.DataFrame | None = None) -> int:
    """Insert (or update) every cleaned row; return the table row count."""
    if df is None:
        df = pd.read_csv(config.CLEAN_CSV, dtype={"id": str, "guid": str, "code": str})
    df = df.astype(object).where(df.notna(), None)  # NaN -> NULL

    placeholders = ", ".join("?" for _ in COLUMNS)
    sql = (f"INSERT OR REPLACE INTO {config.TABLE_NAME} ({', '.join(COLUMNS)}) "
           f"VALUES ({placeholders})")

    with sqlite3.connect(config.DB_PATH) as conn:
        create_schema(conn)
        conn.executemany(sql, df[COLUMNS].itertuples(index=False, name=None))
        conn.commit()
        total = conn.execute(f"SELECT COUNT(*) FROM {config.TABLE_NAME}").fetchone()[0]
    log.info("Loaded %d rows; table '%s' now has %d rows (%s)",
             len(df), config.TABLE_NAME, total, config.DB_PATH)
    return total


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    load()
