PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    region TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id INTEGER PRIMARY KEY,
    source_sha256 TEXT NOT NULL UNIQUE,
    source_name TEXT NOT NULL,
    input_rows INTEGER NOT NULL,
    accepted_rows INTEGER NOT NULL,
    rejected_rows INTEGER NOT NULL,
    inserted_rows INTEGER NOT NULL,
    updated_rows INTEGER NOT NULL,
    unchanged_rows INTEGER NOT NULL,
    stale_rows INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS order_versions (
    order_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision >= 1),
    customer_id TEXT NOT NULL REFERENCES customers(customer_id),
    order_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('paid','pending','cancelled','refunded')),
    amount_cents INTEGER NOT NULL CHECK(amount_cents >= 0),
    payload_sha256 TEXT NOT NULL,
    ingested_run_id INTEGER NOT NULL REFERENCES ingestion_runs(run_id),
    PRIMARY KEY(order_id, revision)
);
CREATE TABLE IF NOT EXISTS current_orders (
    order_id TEXT PRIMARY KEY,
    revision INTEGER NOT NULL,
    FOREIGN KEY(order_id, revision) REFERENCES order_versions(order_id, revision)
);
CREATE TABLE IF NOT EXISTS quarantine (
    run_id INTEGER NOT NULL REFERENCES ingestion_runs(run_id),
    source_line INTEGER NOT NULL,
    reason TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    PRIMARY KEY(run_id, source_line)
);
CREATE INDEX IF NOT EXISTS idx_versions_run ON order_versions(ingested_run_id);
CREATE VIEW IF NOT EXISTS orders AS
SELECT v.* FROM current_orders AS c
JOIN order_versions AS v ON v.order_id=c.order_id AND v.revision=c.revision;
