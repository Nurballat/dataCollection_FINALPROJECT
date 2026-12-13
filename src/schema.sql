-- Table-creation script for the BIOSFERA medicines dataset.
-- Run on its own with:  sqlite3 data/output.db < src/schema.sql

CREATE TABLE IF NOT EXISTS products (
    id               TEXT    PRIMARY KEY,      -- product id on biosfera.kz (hex)
    guid             TEXT    UNIQUE,           -- 1C GUID of the product
    code             TEXT,                     -- article code, e.g. M-009038
    title            TEXT    NOT NULL,         -- product name (Russian)
    title_kz         TEXT,                     -- product name (Kazakh)
    category         TEXT    NOT NULL,         -- catalog category slug
    price            INTEGER NOT NULL CHECK (price > 0),   -- current price, KZT
    base_price       INTEGER,                  -- price before discount, KZT
    discount_percent REAL    DEFAULT 0,        -- (base - price) / base * 100
    has_discount     INTEGER DEFAULT 0 CHECK (has_discount IN (0, 1)),
    is_prescription  INTEGER DEFAULT 0 CHECK (is_prescription IN (0, 1)),
    made_in_kz       INTEGER DEFAULT 0 CHECK (made_in_kz IN (0, 1)),
    is_bestseller    INTEGER DEFAULT 0 CHECK (is_bestseller IN (0, 1)),
    available        INTEGER DEFAULT 0 CHECK (available IN (0, 1)),
    cities_count     INTEGER DEFAULT 0,        -- cities where it is in stock
    purchase_count   INTEGER DEFAULT 0,        -- times purchased (popularity)
    image            TEXT,                     -- image file name
    image_url        TEXT,                     -- full image URL
    product_url      TEXT,                     -- product page URL
    created_at       TEXT,                     -- date added to the site (ISO)
    scraped_at       TEXT    NOT NULL          -- when this row was scraped (UTC)
);

CREATE INDEX IF NOT EXISTS idx_products_price        ON products (price);
CREATE INDEX IF NOT EXISTS idx_products_prescription ON products (is_prescription);
