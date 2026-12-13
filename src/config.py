"""Shared paths and constants for the pipeline."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

RAW_JSON = DATA_DIR / "raw_products.json"
CLEAN_CSV = DATA_DIR / "cleaned_products.csv"
DB_PATH = DATA_DIR / "output.db"
SCHEMA_SQL = Path(__file__).resolve().parent / "schema.sql"

# Website being scraped
SITE_URL = "https://biosfera.kz"
CATEGORY_SLUG = "lekarstvennye-sredstva"
CATALOG_URL = f"{SITE_URL}/catalog/{CATEGORY_SLUG}"
API_URL = "https://back.biosfera.kz/products"
IMAGE_BASE_URL = "https://back.biosfera.kz/images/products"

# Scraping limits
PAGE_SIZE = 50          # products requested per API page
TARGET_RAW = 1200       # stop after this many raw rows
MAX_PAGES = 40          # hard safety cap
HEADLESS = True
NAV_TIMEOUT_MS = 60_000

# Almaty coordinates (the site asks to confirm the city)
GEOLOCATION = {"latitude": 43.2389, "longitude": 76.8897}

TABLE_NAME = "products"
