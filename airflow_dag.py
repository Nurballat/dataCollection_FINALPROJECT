"""Airflow DAG: scrape -> clean -> load for the BIOSFERA medicines catalog.

Runs once a day (the assignment allows at most daily), retries each task
3 times with a 5-minute delay, and passes data between tasks through the
files in data/ (raw_products.json -> cleaned_products.csv -> output.db).
"""
from __future__ import annotations

import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from airflow import DAG  # noqa: E402

try:  # Airflow 3
    from airflow.providers.standard.operators.python import PythonOperator  # noqa: E402
except ImportError:  # Airflow 2
    from airflow.operators.python import PythonOperator  # noqa: E402

log = logging.getLogger(__name__)


def scrape_task() -> int:
    from src.scraper import scrape
    rows = scrape()
    log.info("scrape_task: %d raw rows", len(rows))
    if not rows:
        raise ValueError("Scraper returned no products")
    return len(rows)


def clean_task() -> int:
    from src.cleaner import clean
    df = clean()
    log.info("clean_task: %d cleaned rows", len(df))
    if len(df) < 200:
        raise ValueError(f"Only {len(df)} cleaned rows, need at least 200")
    return len(df)


def load_task() -> int:
    from src.loader import load
    total = load()
    log.info("load_task: %d rows in SQLite", total)
    return total


default_args = {
    "owner": "data-collection-team",
    "retries": 3,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="biosfera_medicines_pipeline",
    description="Scrape biosfera.kz medicines with Playwright, clean, load into SQLite",
    default_args=default_args,
    start_date=datetime(2026, 12, 1),
    schedule="@daily",
    catchup=False,
    tags=["scraping", "playwright", "sqlite"],
) as dag:
    scrape_op = PythonOperator(task_id="scrape", python_callable=scrape_task)
    clean_op = PythonOperator(task_id="clean", python_callable=clean_task)
    load_op = PythonOperator(task_id="load", python_callable=load_task)

    scrape_op >> clean_op >> load_op
