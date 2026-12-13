"""Run the whole pipeline without Airflow: scrape -> clean -> load.

Usage:
    python run_pipeline.py              # full run (opens a headless browser)
    python run_pipeline.py --skip-scrape  # reuse data/raw_products.json
"""
import argparse
import logging

from src.cleaner import clean
from src.loader import load
from src.scraper import scrape


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-scrape", action="store_true",
                        help="reuse the existing data/raw_products.json")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("pipeline")

    raw = None if args.skip_scrape else scrape()
    df = clean(raw)
    total = load(df)
    log.info("Pipeline finished: %d rows in the database", total)


if __name__ == "__main__":
    main()
