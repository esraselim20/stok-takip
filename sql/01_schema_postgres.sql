-- =====================================================================
-- Mobil Depo ve Stok Takip Sistemi - VERİ MODELİ (PostgreSQL / Supabase)
-- CENG 409 Dönem Projesi
--
-- NASIL ÇALIŞTIRILIR:
--   Supabase panelinde  SQL Editor > New query  açın, bu dosyanın TAMAMINI
--   yapıştırıp "Run" tuşuna basın. Bir kez çalıştırmak yeterlidir.
--
-- TASARIM ÖZETİ
--   * Her stok değişimi stock_movements tablosuna +/- (delta) olarak yazılır
--     ("defter" mantığı). Bir konumun stoğu = o konumdaki hareketlerin toplamı.
--   * stock tablosu güncel miktarı hızlı okumak için tutulur; quantity >= 0
--     CHECK kısıtı sayesinde stok HİÇBİR koşulda eksiye düşemez.
--   * request_id (UNIQUE): aynı işlemin iki kez gönderilmesini engeller.
--   * transfers: iki aşamalı transfer (YOLDA -> TESLIM_ALINDI / IPTAL).
--   * Tüm tablolarda Row Level Security (RLS) AÇIK; politika yok => Supabase'in
--     herkese açık API anahtarı (anon) ile hiçbir veri okunamaz/yazılamaz.
--     Uygulama, sunucu tarafından (Streamlit Secrets'taki bağlantı ile) bağlanır.
-- =====================================================================

-- 1) KULLANICILAR ------------------------------------------------------
CREATE TABLE users (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username      TEXT        NOT NULL UNIQUE,
    full_name     TEXT        NOT NULL,
    role          TEXT        NOT NULL CHECK (role IN ('personel', 'sorumlu')),
    password_hash TEXT        NOT NULL,           -- düz parola ASLA saklanmaz
    is_active     BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 2) DEPOLAR ve RAFLAR (KONUMLAR) -------------------------------------
CREATE TABLE warehouses (
    id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE
);

CREATE TABLE locations (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    warehouse_id BIGINT NOT NULL REFERENCES warehouses(id),
    code         TEXT   NOT NULL,                 -- raf kodu, örn. A-01-02
    UNIQUE (warehouse_id, code)
);

-- Hangi personel hangi depoda çalışabilir? (Sorumlu tüm depolara erişir.)
CREATE TABLE user_warehouses (
    user_id      BIGINT NOT NULL REFERENCES users(id),
    warehouse_id BIGINT NOT NULL REFERENCES warehouses(id),
    PRIMARY KEY (user_id, warehouse_id)
);

-- 3) ÜRÜNLER -----------------------------------------------------------
CREATE TABLE products (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code       TEXT          NOT NULL UNIQUE,     -- ürün kodu
    name       TEXT          NOT NULL,
    unit       TEXT          NOT NULL CHECK (unit IN ('adet', 'koli', 'kg', 'lt', 'metre')),
    min_stock  NUMERIC(14,3) NOT NULL DEFAULT 0 CHECK (min_stock >= 0),  -- kritik stok seviyesi
    barcode    TEXT          UNIQUE,              -- isteğe bağlı
    is_active  BOOLEAN       NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ   NOT NULL DEFAULT now()
);

-- 4) GÜNCEL STOK (ürün x konum) ---------------------------------------
CREATE TABLE stock (
    product_id  BIGINT        NOT NULL REFERENCES products(id),
    location_id BIGINT        NOT NULL REFERENCES locations(id),
    quantity    NUMERIC(14,3) NOT NULL CHECK (quantity >= 0),   -- eksi stok imkansız
    updated_at  TIMESTAMPTZ   NOT NULL DEFAULT now(),
    PRIMARY KEY (product_id, location_id)
);

-- 5) TRANSFERLER (iki aşamalı: yolda -> teslim alındı / iptal) --------
CREATE TABLE transfers (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id       TEXT          NOT NULL UNIQUE,   -- çift gönderim koruması
    product_id       BIGINT        NOT NULL REFERENCES products(id),
    from_location_id BIGINT        NOT NULL REFERENCES locations(id),
    to_location_id   BIGINT        NOT NULL REFERENCES locations(id),
    quantity         NUMERIC(14,3) NOT NULL CHECK (quantity > 0),
    status           TEXT          NOT NULL DEFAULT 'YOLDA'
                         CHECK (status IN ('YOLDA', 'TESLIM_ALINDI', 'IPTAL')),
    note             TEXT,
    created_by       BIGINT        NOT NULL REFERENCES users(id),
    created_at       TIMESTAMPTZ   NOT NULL DEFAULT now(),
    received_by      BIGINT        REFERENCES users(id),
    received_at      TIMESTAMPTZ,
    CHECK (from_location_id <> to_location_id)
);

-- 6) STOK HAREKETLERİ (değiştirilemez defter) -------------------------
CREATE TABLE stock_movements (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id     TEXT          NOT NULL UNIQUE,     -- aynı işlem iki kez yazılamaz
    product_id     BIGINT        NOT NULL REFERENCES products(id),
    location_id    BIGINT        NOT NULL REFERENCES locations(id),
    movement_type  TEXT          NOT NULL CHECK (movement_type IN
                       ('GIRIS', 'CIKIS', 'TRANSFER_CIKIS', 'TRANSFER_GIRIS',
                        'TRANSFER_IPTAL', 'SAYIM_DUZELTME')),
    delta          NUMERIC(14,3) NOT NULL CHECK (delta <> 0),   -- + giriş, - çıkış
    quantity_after NUMERIC(14,3) NOT NULL CHECK (quantity_after >= 0),
    note           TEXT,
    transfer_id    BIGINT        REFERENCES transfers(id),
    user_id        BIGINT        NOT NULL REFERENCES users(id),   -- işlemi yapan
    created_at     TIMESTAMPTZ   NOT NULL DEFAULT now()
);
CREATE INDEX idx_movements_product ON stock_movements (product_id, created_at DESC);
CREATE INDEX idx_movements_user    ON stock_movements (user_id, created_at DESC);
CREATE INDEX idx_transfers_status  ON transfers (status);

-- 7) GÜVENLİK KAYITLARI (başarısız giriş, yetkisiz deneme) ------------
CREATE TABLE audit_log (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    BIGINT REFERENCES users(id),
    username   TEXT,
    action     TEXT        NOT NULL,
    detail     TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 8) GÜVENLİK: Row Level Security ------------------------------------
-- RLS açık + politika yok = Supabase API'sinden (anon/authenticated) erişim YOK.
ALTER TABLE users            ENABLE ROW LEVEL SECURITY;
ALTER TABLE warehouses       ENABLE ROW LEVEL SECURITY;
ALTER TABLE locations        ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_warehouses  ENABLE ROW LEVEL SECURITY;
ALTER TABLE products         ENABLE ROW LEVEL SECURITY;
ALTER TABLE stock            ENABLE ROW LEVEL SECURITY;
ALTER TABLE transfers        ENABLE ROW LEVEL SECURITY;
ALTER TABLE stock_movements  ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log        ENABLE ROW LEVEL SECURITY;

-- Ek önlem: herkese açık API rollerinin tablo yetkilerini kaldır.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon;
        REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        REVOKE ALL ON ALL TABLES IN SCHEMA public FROM authenticated;
        REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM authenticated;
    END IF;
END $$;
