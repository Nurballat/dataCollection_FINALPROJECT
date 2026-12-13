# BIOSFERA Medicines — Data Collection Pipeline

An end-to-end data pipeline that scrapes the medicines catalog of the BIOSFERA
online pharmacy (biosfera.kz), cleans the data with pandas, stores it in SQLite
and runs daily as an Apache Airflow DAG.

**Tools:** Playwright (Chromium), pandas, SQLite, Apache Airflow.

---

## 1. Website description

**biosfera.kz** is the online store of BIOSFERA, a pharmacy chain in Kazakhstan.
The project collects the **"Лекарственные средства" (medicines)** category:
`https://biosfera.kz/catalog/lekarstvennye-sredstva`

Why the site needs a browser:

- It is a **Next.js single-page application**. The initial HTML contains no
  product cards, because the grid is built in the browser from JSON that the
  backend (`back.biosfera.kz`) returns.
- On first visit a **"Ваш город" (your city) dialog** blocks the page until a
  city is confirmed.
- Product cards **lazy-load** as the user scrolls.

Plain `requests` + BeautifulSoup gets no data, so the scraper uses
**Playwright**. It works in five steps:

1. Start headless Chromium with the `ru-RU` locale and Almaty geolocation.
2. Open the catalog and click **"Да"** in the city dialog.
3. Scroll so the lazy-loaded cards render.
4. Page through the same backend endpoint the website uses
   (`back.biosfera.kz/products?category=…&page=…&limit=…`). The calls run
   **inside the browser context** with `page.evaluate`, so they carry the
   session's cookies and origin. Each page is retried up to 3 times.
5. Save every raw product object to `data/raw_products.json`.

Each product record holds:

- the name in Russian and Kazakh;
- the current price and the price before discount;
- flags for prescription-only, made in Kazakhstan, bestseller and availability;
- the number of cities that have it in stock;
- the purchase count;
- the image, product URL and the date the product was added.

---

## 2. Project structure

```
final/
├── README.md               # this file
├── requirements.txt        # Python dependencies
├── airflow_dag.py          # Airflow DAG: scrape >> clean >> load (@daily)
├── run_pipeline.py         # run the whole pipeline without Airflow
├── .airflowignore          # keeps Airflow from parsing .venv / src / data
├── src/
│   ├── __init__.py
│   ├── config.py           # URLs, paths, limits, geolocation
│   ├── scraper.py          # Playwright scraper  -> data/raw_products.json
│   ├── cleaner.py          # pandas cleaning     -> data/cleaned_products.csv
│   ├── loader.py           # SQLite loader       -> data/output.db
│   └── schema.sql          # CREATE TABLE / indexes for the products table
├── data/
│   ├── raw_products.json   # raw scraped records
│   ├── cleaned_products.csv
│   └── output.db           # SQLite database
└── airflow_home/           # AIRFLOW_HOME: config, metadata DB, task logs
```

| Step   | Module           | Input                | Output                        |
|--------|------------------|----------------------|-------------------------------|
| Scrape | `src/scraper.py` | biosfera.kz          | `data/raw_products.json`      |
| Clean  | `src/cleaner.py` | raw JSON             | `data/cleaned_products.csv`   |
| Load   | `src/loader.py`  | cleaned DataFrame    | `data/output.db` → `products` |

---

## 3. How to run scraping

Requires Python 3.10+ (tested with 3.13).

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

Run the full pipeline (scrape → clean → load):

```bash
python run_pipeline.py
```

To re-run only cleaning and loading on the existing `data/raw_products.json`:

```bash
python run_pipeline.py --skip-scrape
```

You can also run each step on its own:

```bash
python -m src.scraper      # writes data/raw_products.json
```

```bash
sqlite3 data/output.db < src/schema.sql   # create the table only
```

Settings such as the target number of records, page size, headless mode and
timeouts are in `src/config.py`.

### Cleaning rules (`src/cleaner.py`)

- **Deduplication:** drop repeated products by `id`. The API returns overlapping
  items across pages.
- **Missing values:** drop rows without an `id`, a title or a valid price. Fill
  missing flags and counters with 0, and missing `base_price` with `price`.
- **Text normalization:** strip whitespace, collapse repeated spaces and
  normalize Unicode in titles and the article code.
- **Type conversion:** prices become integers (KZT), flags become 0/1 integers
  and `created_at` becomes an ISO date.
- **Consistency:** if `base_price < price`, set `base_price = price`.
- **Derived fields:** `discount_percent`, `has_discount`, `image_url` and
  `product_url`.

---

## 4. How to run Airflow

The DAG is in `airflow_dag.py`:

- **dag_id:** `biosfera_medicines_pipeline`
- **schedule:** `@daily`, with `catchup=False`
- **retries:** 3, with a 5-minute `retry_delay`
- **tasks:** `scrape >> clean >> load`. `clean` fails if fewer than 200 clean
  rows remain.
- Every task logs through Python `logging`, and Airflow saves those logs per
  task try.

Setup, run from the project root:

```bash
export AIRFLOW_HOME="$PWD/airflow_home"
export AIRFLOW__CORE__DAGS_FOLDER="$PWD"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
```

```bash
airflow db migrate
```

Run the DAG once, in-process (no scheduler needed):

```bash
airflow dags test biosfera_medicines_pipeline 2026-12-13
```

Or start the web UI with the scheduler, then enable the DAG at
http://localhost:8080:

```bash
airflow standalone
```

The DAGs folder is the project root, so `.airflowignore` tells Airflow to skip
`.venv`, `src`, `data`, `airflow_home` and `run_pipeline.py`. Without it,
Airflow would try to import the example DAGs that ship inside `.venv`.

**Logs:**

- Task logs are written to `airflow_home/logs/dag_id=biosfera_medicines_pipeline/…`.
- The output of the successful test run is saved in `airflow_home/dag_test_run.log`.

---

## 5. Expected output and schema

### Results of the last run (2026-12-13)

| Metric                                   | Value        |
|------------------------------------------|--------------|
| Raw records scraped                      | 1200         |
| Duplicates removed                       | 374          |
| Invalid rows dropped                     | 0            |
| `base_price < price` fixed               | 37           |
| **Clean records in `output.db`**         | **826**      |
| Airflow DagRun state / duration          | success, ~411 s |

### Table `products` (`src/schema.sql`)

| Column             | Type    | Description                                     |
|--------------------|---------|-------------------------------------------------|
| `id`               | TEXT PK | Product id on biosfera.kz (hex)                 |
| `guid`             | TEXT UNIQUE | 1C GUID of the product                      |
| `code`             | TEXT    | Article code, e.g. `M-009038`                   |
| `title`            | TEXT NOT NULL | Product name (Russian)                    |
| `title_kz`         | TEXT    | Product name (Kazakh)                           |
| `category`         | TEXT NOT NULL | Catalog category slug                     |
| `price`            | INTEGER NOT NULL, > 0 | Current price, KZT                |
| `base_price`       | INTEGER | Price before discount, KZT                      |
| `discount_percent` | REAL    | `(base_price - price) / base_price * 100`       |
| `has_discount`     | INTEGER 0/1 | Price is discounted                         |
| `is_prescription`  | INTEGER 0/1 | Prescription-only medicine                  |
| `made_in_kz`       | INTEGER 0/1 | Made in Kazakhstan                          |
| `is_bestseller`    | INTEGER 0/1 | Marked as a bestseller                      |
| `available`        | INTEGER 0/1 | In stock                                    |
| `cities_count`     | INTEGER | Number of cities where it is in stock           |
| `purchase_count`   | INTEGER | Times purchased (popularity)                    |
| `image`            | TEXT    | Image file name                                 |
| `image_url`        | TEXT    | Full image URL                                  |
| `product_url`      | TEXT    | Product page URL                                |
| `created_at`       | TEXT    | Date added to the site (ISO)                    |
| `scraped_at`       | TEXT NOT NULL | Scrape timestamp (UTC, ISO)               |

Indexes: `idx_products_price (price)`, `idx_products_prescription (is_prescription)`.

### Example queries

Count all products:

```bash
sqlite3 data/output.db "SELECT COUNT(*) FROM products;"
```

Count prescription-only and over-the-counter products, with their average price:

```bash
sqlite3 data/output.db "SELECT is_prescription, COUNT(*), ROUND(AVG(price)) FROM products GROUP BY is_prescription;"
```

List the 5 most purchased products:

```bash
sqlite3 data/output.db "SELECT title, price, purchase_count FROM products ORDER BY purchase_count DESC LIMIT 5;"
```
