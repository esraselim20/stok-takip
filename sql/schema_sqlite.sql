-- YALNIZCA bilgisayarınızda deneme ve otomatik testler içindir (SQLite).
-- Canlı sistem PostgreSQL (Supabase) kullanır: bkz. 01_schema_postgres.sql
-- İki dosyanın tablo/kolon yapısı aynı tutulmalıdır.

CREATE TABLE users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    full_name     TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('personel', 'sorumlu')),
    password_hash TEXT NOT NULL,
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE warehouses (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE locations (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),
    code         TEXT NOT NULL,
    UNIQUE (warehouse_id, code)
);

CREATE TABLE user_warehouses (
    user_id      INTEGER NOT NULL REFERENCES users(id),
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),
    PRIMARY KEY (user_id, warehouse_id)
);

CREATE TABLE products (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    code       TEXT NOT NULL UNIQUE,
    name       TEXT NOT NULL,
    unit       TEXT NOT NULL CHECK (unit IN ('adet', 'koli', 'kg', 'lt', 'metre')),
    min_stock  REAL NOT NULL DEFAULT 0 CHECK (min_stock >= 0),
    barcode    TEXT UNIQUE,
    is_active  INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE stock (
    product_id  INTEGER NOT NULL REFERENCES products(id),
    location_id INTEGER NOT NULL REFERENCES locations(id),
    quantity    REAL NOT NULL CHECK (quantity >= 0),
    updated_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (product_id, location_id)
);

CREATE TABLE transfers (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id       TEXT NOT NULL UNIQUE,
    product_id       INTEGER NOT NULL REFERENCES products(id),
    from_location_id INTEGER NOT NULL REFERENCES locations(id),
    to_location_id   INTEGER NOT NULL REFERENCES locations(id),
    quantity         REAL NOT NULL CHECK (quantity > 0),
    status           TEXT NOT NULL DEFAULT 'YOLDA'
                         CHECK (status IN ('YOLDA', 'TESLIM_ALINDI', 'IPTAL')),
    note             TEXT,
    created_by       INTEGER NOT NULL REFERENCES users(id),
    created_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    received_by      INTEGER REFERENCES users(id),
    received_at      TEXT,
    CHECK (from_location_id <> to_location_id)
);

CREATE TABLE stock_movements (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id     TEXT NOT NULL UNIQUE,
    product_id     INTEGER NOT NULL REFERENCES products(id),
    location_id    INTEGER NOT NULL REFERENCES locations(id),
    movement_type  TEXT NOT NULL CHECK (movement_type IN
                       ('GIRIS', 'CIKIS', 'TRANSFER_CIKIS', 'TRANSFER_GIRIS',
                        'TRANSFER_IPTAL', 'SAYIM_DUZELTME')),
    delta          REAL NOT NULL CHECK (delta <> 0),
    quantity_after REAL NOT NULL CHECK (quantity_after >= 0),
    note           TEXT,
    transfer_id    INTEGER REFERENCES transfers(id),
    user_id        INTEGER NOT NULL REFERENCES users(id),
    created_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_movements_product ON stock_movements (product_id, created_at);
CREATE INDEX idx_movements_user    ON stock_movements (user_id, created_at);
CREATE INDEX idx_transfers_status  ON transfers (status);

CREATE TABLE audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER REFERENCES users(id),
    username   TEXT,
    action     TEXT NOT NULL,
    detail     TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
