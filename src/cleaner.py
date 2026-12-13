"""Clean the raw BIOSFERA products and write data/cleaned_products.csv.

Steps:
1. drop exact duplicates by product id (the API repeats items across pages);
2. drop rows without a title or with a non-positive price;
3. normalize text (strip, collapse whitespace, remove non-breaking spaces);
4. convert types: prices -> int, flags -> 0/1, counts -> int, dates -> ISO;
5. derive fields: base_price, discount_percent, cities_count, image_url.
"""
from __future__ import annotations

import json
import logging
import re

import pandas as pd

from src import config

log = logging.getLogger(__name__)

COLUMNS = [
    "id", "guid", "code", "title", "title_kz", "category", "price", "base_price",
    "discount_percent", "has_discount", "is_prescription", "made_in_kz",
    "is_bestseller", "available", "cities_count", "purchase_count", "image",
    "image_url", "product_url", "created_at", "scraped_at",
]

_WS = re.compile(r"\s+")


def _norm_text(value) -> str | None:
    """Strip, remove NBSP and collapse inner whitespace; empty -> None."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = _WS.sub(" ", str(value).replace(" ", " ")).strip()
    return text or None


def _to_flag(value) -> int:
    if isinstance(value, str):
        return int(value.strip().lower() in {"true", "1", "yes", "да"})
    return int(bool(value)) if value is not None and not pd.isna(value) else 0


def _to_iso(value) -> str | None:
    ts = pd.to_datetime(value, utc=True, errors="coerce")
    return None if pd.isna(ts) else ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def clean(raw: list[dict] | None = None) -> pd.DataFrame:
    """Return the cleaned DataFrame and save it to CLEAN_CSV."""
    if raw is None:
        raw = json.loads(config.RAW_JSON.read_text(encoding="utf-8"))
    df = pd.DataFrame(raw)
    log.info("Loaded %d raw rows", len(df))

    # 1. duplicates
    before = len(df)
    df = df.drop_duplicates(subset="id", keep="first")
    log.info("Removed %d duplicate rows (by id)", before - len(df))

    # 3. text normalization (done before the missing-value check)
    for col in ("id", "GUID", "code", "title", "titleKz", "image"):
        if col not in df:
            df[col] = None
        df[col] = df[col].map(_norm_text)

    # 4. numeric conversion
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    df["basePricePerItem"] = pd.to_numeric(df.get("basePricePerItem"), errors="coerce")
    df["purchaseCount"] = pd.to_numeric(df.get("purchaseCount"), errors="coerce")

    # 2. missing / invalid required values
    before = len(df)
    df = df[df["id"].notna() & df["title"].notna() & (df["price"] > 0)]
    log.info("Removed %d rows with missing id/title or invalid price", before - len(df))

    out = pd.DataFrame({
        "id": df["id"],
        "guid": df["GUID"],
        "code": df["code"],
        "title": df["title"],
        "title_kz": df["titleKz"],
        "category": df["_category"].fillna(config.CATEGORY_SLUG),
        "price": df["price"].astype(int),
        # base price missing or below the current price -> use the current price
        "base_price": df["basePricePerItem"].where(
            df["basePricePerItem"] >= df["price"], df["price"]).astype(int),
        "has_discount": df["hasDiscount"].map(_to_flag),
        "is_prescription": df["prescription"].map(_to_flag),
        "made_in_kz": df["madeInKazakhstan"].map(_to_flag),
        "is_bestseller": df["isBestSeller"].map(_to_flag),
        "available": df["available"].map(_to_flag),
        "cities_count": df["availableCities"].map(
            lambda v: len(v) if isinstance(v, list) else 0),
        "purchase_count": df["purchaseCount"].fillna(0).astype(int),
        "image": df["image"],
        "product_url": None,  # the API gives no slug, so no stable product URL
        "created_at": df["createdAt"].map(_to_iso),
        "scraped_at": df["_scraped_at"].map(_to_iso),
    })

    # 5. derived fields
    out["discount_percent"] = (
        (out["base_price"] - out["price"]) / out["base_price"] * 100).round(1)
    out.loc[out["has_discount"].eq(0) & out["discount_percent"].eq(0), "discount_percent"] = 0.0
    out["image_url"] = out["image"].map(
        lambda f: f"{config.IMAGE_BASE_URL}/{f}" if f else None)

    out = out[COLUMNS].reset_index(drop=True)
    out.to_csv(config.CLEAN_CSV, index=False, encoding="utf-8")
    log.info("Saved %d cleaned rows to %s", len(out), config.CLEAN_CSV)
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    clean()
