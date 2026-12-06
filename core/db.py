"""Veritabanı bağlantısı.

Canlı sistemde PostgreSQL (Supabase), bilgisayarda deneme/test için SQLite kullanılır.
Bağlantı adresi şu sırayla aranır:
  1) DATABASE_URL ortam değişkeni
  2) Streamlit Secrets:  [database] url = "..."
  3) Hiçbiri yoksa yerel deneme için  sqlite:///yerel_deneme.db
"""
import logging
import os
import sqlite3
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

log = logging.getLogger("stok-takip")

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
LOCAL_URL = "sqlite:///yerel_deneme.db"

# SQLite, Decimal tipini bilmez; sayı olarak yazdır.
sqlite3.register_adapter(Decimal, lambda d: float(d))


class DatabaseUnavailable(Exception):
    """Veritabanına ulaşılamadı (ağ kesintisi, zaman aşımı vb.).
    detail: teknik ayrıntı (parola içermez); hata ayıklama için."""

    def __init__(self, message, detail=""):
        super().__init__(message)
        self.detail = detail


def is_unique_violation(exc: BaseException) -> bool:
    """Benzersizlik (UNIQUE) kısıtı ihlali mi? (PostgreSQL ve SQLite için)"""
    if getattr(exc, "pgcode", None) == "23505":
        return True
    return isinstance(exc, sqlite3.IntegrityError) and "UNIQUE" in str(exc).upper()


class Tx:
    """Tek bir işlem (transaction) içinde SQL çalıştırmak için küçük yardımcı."""

    def __init__(self, conn, kind):
        self.conn = conn
        self.kind = kind
        self.cursor = conn.cursor()

    def execute(self, sql, params=()):
        if self.kind == "postgres":
            sql = sql.replace("?", "%s")  # SQL'de ? yalnızca parametre yeridir
        self.cursor.execute(sql, params)
        return self.cursor

    def one(self, sql, params=()):
        cur = self.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row is not None else None

    def all(self, sql, params=()):
        cur = self.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


class Database:
    def __init__(self, url: str):
        self.url = url
        self.kind = "sqlite" if url.startswith("sqlite") else "postgres"
        self.path = url.split("sqlite:///", 1)[1] if self.kind == "sqlite" else None

    def masked_info(self) -> str:
        """Hata ayıklama için bağlantı özeti (PAROLA GÖSTERİLMEZ; yalnızca uzunluğu)."""
        from urllib.parse import unquote, urlsplit
        try:
            u = urlsplit(self.url)
            return (f"[kullanılan bağlantı] kullanıcı={u.username} sunucu={u.hostname} "
                    f"port={u.port} veritabanı={u.path.lstrip('/')} "
                    f"parola_uzunluğu={len(unquote(u.password or ''))}")
        except Exception:
            return "[bağlantı adresi çözümlenemedi: biçimi bozuk]"

    @property
    def is_local(self) -> bool:
        return self.kind == "sqlite"

    # -- bağlantı ---------------------------------------------------------
    def _connect(self):
        if self.kind == "sqlite":
            conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        import psycopg2
        import psycopg2.extras
        try:
            return psycopg2.connect(
                self.url, connect_timeout=10,
                cursor_factory=psycopg2.extras.RealDictCursor,
            )
        except psycopg2.OperationalError as exc:
            # Asıl hata yalnızca sunucu günlüğüne (Manage app > Logs) yazılır; ekranda görünmez.
            detail = (str(exc).strip().splitlines() or [""])[0][:300] + "\n" + self.masked_info()
            print("Veritabanı bağlantı hatası:", detail, flush=True)
            raise DatabaseUnavailable(
                "Veritabanına bağlanılamadı. İnternet bağlantınızı kontrol edip tekrar deneyin.",
                detail=detail,
            ) from exc

    @contextmanager
    def transaction(self, readonly=False):
        """Bir işlem açar; hata olursa HİÇBİR değişiklik kaydedilmez (rollback)."""
        conn = self._connect()
        try:
            if self.kind == "sqlite" and not readonly:
                conn.execute("BEGIN IMMEDIATE")  # yazan işlemleri sıraya dizer
            yield Tx(conn, self.kind)
            conn.commit()
        except BaseException as exc:
            try:
                conn.rollback()
            except Exception:
                pass
            if self.kind == "postgres":
                import psycopg2
                if isinstance(exc, (psycopg2.OperationalError, psycopg2.InterfaceError)):
                    detail = str(exc).strip()[:400]
                    print("Veritabanı işlem hatası:", detail, flush=True)
                    raise DatabaseUnavailable(
                        "Sunucuyla bağlantı koptu veya yanıt gecikti.", detail=detail
                    ) from exc
            raise
        finally:
            try:
                conn.close()
            except Exception:
                pass

    # -- şema -------------------------------------------------------------
    def schema_ready(self) -> bool:
        """Tablolar oluşturulmuş mu?"""
        try:
            with self.transaction(readonly=True) as tx:
                tx.one("SELECT COUNT(*) AS n FROM users")
            return True
        except DatabaseUnavailable:
            raise
        except Exception:
            return False

    def init_local_schema(self):
        """Yalnızca SQLite: yerel deneme veritabanı tablolarını oluşturur."""
        if self.kind != "sqlite":
            raise RuntimeError("Tablolar PostgreSQL'de sql/01_schema_postgres.sql ile oluşturulur.")
        script = (SQL_DIR / "schema_sqlite.sql").read_text(encoding="utf-8")
        conn = sqlite3.connect(self.path, timeout=30)
        try:
            conn.executescript(script)
            conn.commit()
        finally:
            conn.close()


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    try:
        import streamlit as st
        return st.secrets["database"]["url"]
    except Exception:
        return LOCAL_URL


def get_database() -> Database:
    db = Database(database_url())
    if db.is_local and not db.schema_ready():
        db.init_local_schema()
    return db
