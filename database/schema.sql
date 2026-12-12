CREATE TABLE IF NOT EXISTS tracked_products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competitor_name TEXT NOT NULL,
    product_label TEXT NOT NULL,
    product_url TEXT NOT NULL UNIQUE,
    category TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS price_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tracked_product_id INTEGER NOT NULL,
    product_name TEXT,
    price REAL,
    currency TEXT,
    availability TEXT,
    discount_text TEXT,
    variant TEXT,
    source_url TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    extraction_status TEXT NOT NULL,
    needs_review INTEGER NOT NULL DEFAULT 0,
    extraction_note TEXT,
    FOREIGN KEY (tracked_product_id) REFERENCES tracked_products(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_observations_product_time
ON price_observations(tracked_product_id, observed_at);
