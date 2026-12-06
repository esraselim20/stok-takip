"""İş kuralları: stok giriş/çıkış, transfer, sayım düzeltme, yetkilendirme, raporlar.

Bu dosyada Streamlit YOKTUR; ekranlardan bağımsızdır, bu yüzden otomatik testlerle
doğrulanabilir (bkz. tests/test_services.py).

Temel güvenlik/tutarlılık ilkeleri
  * Her işlem tek bir veritabanı işleminde (transaction) yapılır: ya tamamı olur ya hiçbiri.
  * Stok düşümü tek bir atomik UPDATE ile yapılır (quantity >= miktar koşuluyla);
    iki kişi aynı anda son stoğu almaya çalışsa yalnızca biri başarılı olur.
  * Her işlemin benzersiz bir request_id'si vardır; aynı istek ikinci kez gelirse reddedilir.
  * Yetki kontrolü ekranda değil, BURADA (sunucu tarafında) yapılır; kullanıcının
    rolü ve aktifliği her işlemde veritabanından yeniden okunur.
"""
import re
from datetime import datetime, timedelta, timezone, time as dtime
from decimal import Decimal, InvalidOperation

from . import auth
from .db import is_unique_violation

ROLE_STAFF = "personel"
ROLE_MANAGER = "sorumlu"
ROLE_LABELS = {ROLE_STAFF: "Depo Personeli", ROLE_MANAGER: "Depo Sorumlusu"}

UNITS = ["adet", "koli", "kg", "lt", "metre"]
INTEGER_UNITS = {"adet", "koli"}  # bu birimlerde ondalıklı miktar girilemez

MOVEMENT_LABELS = {
    "GIRIS": "Stok girişi",
    "CIKIS": "Stok çıkışı",
    "TRANSFER_CIKIS": "Transfer çıkışı (yolda)",
    "TRANSFER_GIRIS": "Transfer girişi (teslim alındı)",
    "TRANSFER_IPTAL": "Transfer iptali (iade)",
    "SAYIM_DUZELTME": "Sayım düzeltmesi",
}
STATUS_LABELS = {"YOLDA": "Yolda", "TESLIM_ALINDI": "Teslim alındı", "IPTAL": "İptal edildi"}

TR_TZ = timezone(timedelta(hours=3))  # Türkiye UTC+3 (yaz saati uygulaması yok)
MAX_QUANTITY = Decimal("1000000")


# ---------------------------------------------------------------- hatalar
class ServiceError(Exception):
    """Kullanıcıya gösterilebilen, beklenen iş kuralı hataları."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class ValidationError(ServiceError):
    """Girilen veri geçersiz."""


class NotFound(ServiceError):
    """Ürün/konum/kayıt bulunamadı."""


class PermissionDenied(ServiceError):
    """Kullanıcının bu işlem için yetkisi yok."""


class InsufficientStock(ServiceError):
    """Çıkış/transfer miktarı mevcut stoktan fazla."""


class DuplicateRequest(ServiceError):
    """Aynı işlem ikinci kez gönderildi (çift kayıt engellendi)."""


class ConflictError(ServiceError):
    """Veri, işlem sırasında başka biri tarafından değiştirildi."""


DUPLICATE_MESSAGE = (
    "Bu işlem zaten kaydedilmiş (aynı istek ikinci kez gönderildi) ya da aynı anda başka bir "
    "işlem yapıldı. Çift kayıt oluşturulmadı; lütfen Hareket Geçmişi'ni kontrol edin."
)


# ---------------------------------------------------------------- yardımcılar
def to_dec(value) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        return Decimal(repr(round(value, 3)))
    return Decimal(str(value))


def fmt_qty(value) -> str:
    """12.000 -> '12', 2.500 -> '2.5'"""
    return format(to_dec(value).normalize(), "f")


def fmt_ts(value) -> str:
    """Veritabanındaki UTC zamanı 'gg.aa.yyyy ss:dd' (Türkiye saati) olarak yazar."""
    if value is None:
        return ""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace(" ", "T"))
        except ValueError:
            return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(TR_TZ).strftime("%d.%m.%Y %H:%M")


def norm_text(text) -> str:
    """Türkçe karakterleri sadeleştirip küçültür (arama için)."""
    table = str.maketrans("ıİşŞğĞüÜöÖçÇ", "iissgguuoocc")
    return (text or "").translate(table).lower().strip()


def _need_request_id(request_id):
    if not request_id or not str(request_id).strip():
        raise ValidationError("İşlem kimliği (request_id) eksik; sayfayı yenileyip tekrar deneyin.")
    return str(request_id).strip()


def validate_quantity(quantity, product, unit=None) -> Decimal:
    """Miktar ve ölçü birimi kontrolü."""
    try:
        q = Decimal(str(quantity).replace(",", "."))
    except (InvalidOperation, ValueError):
        raise ValidationError("Miktar sayısal olmalıdır.")
    if not q.is_finite():
        raise ValidationError("Miktar sayısal olmalıdır.")
    if q <= 0:
        raise ValidationError("Miktar sıfırdan büyük olmalıdır.")
    if q > MAX_QUANTITY:
        raise ValidationError("Girilen miktar olağan dışı büyük; lütfen kontrol edin.")
    if q != q.quantize(Decimal("0.001")):
        raise ValidationError("Miktar en fazla 3 ondalık basamak içerebilir.")
    if unit is not None and unit != product["unit"]:
        raise ValidationError(
            f"Bu ürün '{product['unit']}' biriminde takip ediliyor; '{unit}' ile işlem yapılamaz. "
            "Lütfen ölçü birimini kontrol edin."
        )
    if product["unit"] in INTEGER_UNITS and q != q.to_integral_value():
        raise ValidationError(f"'{product['unit']}' biriminde miktar tam sayı olmalıdır.")
    return q


def _log_audit(db, user, action, detail, username=None):
    """Güvenlik kaydı; ayrı bir işlemde yazılır (asıl işlem geri alınsa bile kalır)."""
    try:
        with db.transaction() as tx:
            tx.execute(
                "INSERT INTO audit_log (user_id, username, action, detail) VALUES (?, ?, ?, ?)",
                (user["id"] if user else None, username or (user or {}).get("username"),
                 action, detail),
            )
    except Exception:
        pass  # günlük yazılamadı diye asıl hata gizlenmemeli


def _fresh_actor(tx, user):
    """İşlemi yapanı veritabanından yeniden okur (rol/aktiflik değişmiş olabilir)."""
    row = tx.one(
        "SELECT id, username, full_name, role, is_active FROM users WHERE id = ?",
        (user["id"],),
    )
    if not row or not row["is_active"]:
        raise PermissionDenied("Hesabınız pasif veya bulunamadı. Lütfen yeniden giriş yapın.")
    return row


def _run(db, user, work, unique_message=DUPLICATE_MESSAGE, readonly=False):
    """work(tx, actor) işini bir veritabanı işleminde çalıştırır."""
    try:
        with db.transaction(readonly=readonly) as tx:
            actor = _fresh_actor(tx, user)
            return work(tx, actor)
    except PermissionDenied as exc:
        _log_audit(db, user, "YETKISIZ_ISLEM", exc.message)
        raise
    except ServiceError:
        raise
    except Exception as exc:
        if is_unique_violation(exc):
            raise DuplicateRequest(unique_message) from exc
        raise


def _require_manager(actor, what="Bu işlem"):
    if actor["role"] != ROLE_MANAGER:
        raise PermissionDenied(f"{what} yalnızca Depo Sorumlusu tarafından yapılabilir.")


def _allowed_warehouse_ids(tx, actor):
    """None = tüm depolar (sorumlu); aksi halde izinli depo kimlikleri kümesi."""
    if actor["role"] == ROLE_MANAGER:
        return None
    rows = tx.all("SELECT warehouse_id FROM user_warehouses WHERE user_id = ?", (actor["id"],))
    return {r["warehouse_id"] for r in rows}


def _require_warehouse_access(tx, actor, location, what):
    allowed = _allowed_warehouse_ids(tx, actor)
    if allowed is not None and location["warehouse_id"] not in allowed:
        raise PermissionDenied(
            f"'{location['warehouse_name']}' deposunda {what} yetkiniz yok. "
            "Yanlış depoyu seçmiş olabilirsiniz."
        )


def _get_product(tx, product_id, must_be_active=True):
    product = tx.one("SELECT * FROM products WHERE id = ?", (product_id,))
    if not product:
        raise NotFound("Ürün sistemde bulunamadı. Ürün kodunu kontrol edin.")
    product["is_active"] = bool(product["is_active"])
    if must_be_active and not product["is_active"]:
        raise ValidationError("Bu ürün pasif durumda; işlem yapılamaz.")
    return product


def _get_location(tx, location_id):
    loc = tx.one(
        "SELECT l.id, l.code, l.warehouse_id, w.name AS warehouse_name "
        "FROM locations l JOIN warehouses w ON w.id = l.warehouse_id WHERE l.id = ?",
        (location_id,),
    )
    if not loc:
        raise NotFound("Depo/raf bulunamadı.")
    loc["label"] = f"{loc['warehouse_name']} / {loc['code']}"
    return loc


def _stock_qty(tx, product_id, location_id) -> Decimal:
    row = tx.one(
        "SELECT quantity FROM stock WHERE product_id = ? AND location_id = ?",
        (product_id, location_id),
    )
    return to_dec(row["quantity"]) if row else Decimal(0)


def _increase(tx, product_id, location_id, qty):
    tx.execute(
        "INSERT INTO stock (product_id, location_id, quantity) VALUES (?, ?, ?) "
        "ON CONFLICT (product_id, location_id) DO UPDATE SET "
        "quantity = stock.quantity + excluded.quantity, updated_at = CURRENT_TIMESTAMP",
        (product_id, location_id, qty),
    )


def _decrease(tx, product_id, location_id, qty) -> bool:
    """Atomik düşüm: yalnızca stok yeterliyse düşer. Başarılıysa True."""
    cur = tx.execute(
        "UPDATE stock SET quantity = quantity - ?, updated_at = CURRENT_TIMESTAMP "
        "WHERE product_id = ? AND location_id = ? AND quantity >= ?",
        (qty, product_id, location_id, qty),
    )
    return cur.rowcount == 1


def _insert_movement(tx, request_id, product_id, location_id, mtype, delta, after, note,
                     user_id, transfer_id=None):
    tx.execute(
        "INSERT INTO stock_movements (request_id, product_id, location_id, movement_type, "
        "delta, quantity_after, note, transfer_id, user_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (request_id, product_id, location_id, mtype, delta, after, (note or "").strip() or None,
         transfer_id, user_id),
    )


def _check_duplicate(tx, table, request_id):
    if tx.one(f"SELECT 1 AS x FROM {table} WHERE request_id = ?", (request_id,)):
        raise DuplicateRequest(DUPLICATE_MESSAGE)


# ---------------------------------------------------------------- giriş / kullanıcılar
def authenticate(db, username, password):
    """Doğruysa kullanıcı sözlüğü, değilse None döner (hata nedeni ifşa edilmez)."""
    username = (username or "").strip().lower()
    with db.transaction(readonly=True) as tx:
        row = tx.one("SELECT * FROM users WHERE username = ?", (username,))
    if row and row["is_active"] and auth.verify_password(password or "", row["password_hash"]):
        return {k: row[k] for k in ("id", "username", "full_name", "role")}
    _log_audit(db, None, "GIRIS_BASARISIZ", f"Başarısız giriş denemesi: '{username[:40]}'",
               username=username[:40])
    return None


def needs_setup(db) -> bool:
    with db.transaction(readonly=True) as tx:
        return tx.one("SELECT COUNT(*) AS n FROM users")["n"] == 0


def _validate_new_user(username, full_name, password, role):
    username = (username or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_.-]{3,30}", username):
        raise ValidationError(
            "Kullanıcı adı 3-30 karakter olmalı; yalnızca küçük harf (a-z), rakam, nokta, "
            "tire ve alt çizgi içerebilir."
        )
    if not (full_name or "").strip():
        raise ValidationError("Ad soyad boş olamaz.")
    if len(password or "") < 8:
        raise ValidationError("Parola en az 8 karakter olmalıdır.")
    if role not in ROLE_LABELS:
        raise ValidationError("Geçersiz rol.")
    return username, full_name.strip()


def _insert_user(tx, username, full_name, password, role):
    row = tx.one(
        "INSERT INTO users (username, full_name, role, password_hash) VALUES (?, ?, ?, ?) "
        "RETURNING id",
        (username, full_name, role, auth.hash_password(password)),
    )
    return row["id"]


def initial_setup(db, username, full_name, password, load_demo=True):
    """İlk kurulum: ilk Depo Sorumlusu hesabını (ve istenirse örnek veriyi) oluşturur."""
    username, full_name = _validate_new_user(username, full_name, password, ROLE_MANAGER)
    try:
        with db.transaction() as tx:
            if tx.one("SELECT COUNT(*) AS n FROM users")["n"] > 0:
                raise ServiceError("Kurulum zaten yapılmış.")
            uid = _insert_user(tx, username, full_name, password, ROLE_MANAGER)
            if load_demo:
                _load_demo_data(tx, uid)
    except Exception as exc:
        if is_unique_violation(exc):
            raise ServiceError("Kurulum zaten yapılmış.") from exc
        raise


def _load_demo_data(tx, manager_id):
    """Örnek (sentetik) depo, raf, ürün ve başlangıç stoğu."""
    wh = {}
    for name in ("Ana Depo", "Üretim Hattı Deposu"):
        wh[name] = tx.one("INSERT INTO warehouses (name) VALUES (?) RETURNING id", (name,))["id"]
    loc = {}
    for wname, code in [("Ana Depo", "A-01-01"), ("Ana Depo", "A-01-02"), ("Ana Depo", "B-02-01"),
                        ("Ana Depo", "C-03-01"), ("Üretim Hattı Deposu", "HAT-01"),
                        ("Üretim Hattı Deposu", "HAT-02")]:
        loc[code] = tx.one(
            "INSERT INTO locations (warehouse_id, code) VALUES (?, ?) RETURNING id",
            (wh[wname], code),
        )["id"]
    products = [
        ("VID-001", "M6x30 Cıvata", "adet", 200), ("SOM-001", "M6 Somun", "adet", 200),
        ("RUL-010", "6204 Rulman", "adet", 30), ("BOY-005", "Beyaz Boya (20 kg kutu)", "koli", 5),
        ("CEL-100", "Çelik Sac 2 mm", "kg", 500), ("YAG-020", "Hidrolik Yağı", "lt", 100),
        ("KBL-050", "Enerji Kablosu 3x2.5", "metre", 300), ("ELD-001", "İş Eldiveni", "koli", 10),
        ("BNT-001", "Koli Bandı", "adet", 50), ("CNT-020", "Conta Seti", "adet", 20),
        ("STR-001", "Palet Streç Film", "adet", 15), ("BRK-007", "Montaj Braketi", "adet", 40),
    ]
    pid = {}
    for code, name, unit, min_stock in products:
        pid[code] = tx.one(
            "INSERT INTO products (code, name, unit, min_stock) VALUES (?, ?, ?, ?) RETURNING id",
            (code, name, unit, min_stock),
        )["id"]
    initial = [
        ("VID-001", "A-01-01", 800), ("VID-001", "HAT-01", 300), ("SOM-001", "A-01-01", 650),
        ("RUL-010", "A-01-02", 12), ("BOY-005", "B-02-01", 3), ("BOY-005", "HAT-02", 1),
        ("CEL-100", "C-03-01", 1800), ("YAG-020", "B-02-01", 260), ("KBL-050", "C-03-01", 950),
        ("ELD-001", "A-01-02", 25), ("BNT-001", "A-01-01", 140), ("CNT-020", "HAT-01", 18),
        ("STR-001", "B-02-01", 60), ("BRK-007", "A-01-02", 120),
    ]
    for code, lcode, qty in initial:
        _increase(tx, pid[code], loc[lcode], qty)
        _insert_movement(tx, f"seed:{code}:{lcode}", pid[code], loc[lcode], "GIRIS", qty, qty,
                         "Başlangıç stoğu (örnek veri)", manager_id)


def create_user(db, user, username, full_name, role, password, warehouse_ids=()):
    username, full_name = _validate_new_user(username, full_name, password, role)

    def work(tx, actor):
        _require_manager(actor, "Kullanıcı oluşturma")
        if role == ROLE_STAFF and not warehouse_ids:
            raise ValidationError("Depo personeli için en az bir depo seçilmelidir.")
        uid = _insert_user(tx, username, full_name, password, role)
        if role == ROLE_STAFF:
            for wid in warehouse_ids:
                tx.execute("INSERT INTO user_warehouses (user_id, warehouse_id) VALUES (?, ?)",
                           (uid, wid))
        return uid

    return _run(db, user, work, unique_message="Bu kullanıcı adı zaten kullanılıyor.")


def list_users(db, user):
    def work(tx, actor):
        _require_manager(actor, "Kullanıcı listesini görme")
        users = tx.all("SELECT id, username, full_name, role, is_active, created_at "
                       "FROM users ORDER BY id")
        links = tx.all("SELECT uw.user_id, uw.warehouse_id, w.name FROM user_warehouses uw "
                       "JOIN warehouses w ON w.id = uw.warehouse_id ORDER BY w.name")
        for u in users:
            u["is_active"] = bool(u["is_active"])
            u["warehouse_ids"] = [l["warehouse_id"] for l in links if l["user_id"] == u["id"]]
            if u["role"] == ROLE_MANAGER:
                u["warehouses"] = "Tüm depolar"
            else:
                u["warehouses"] = ", ".join(l["name"] for l in links if l["user_id"] == u["id"])
        return users

    return _run(db, user, work, readonly=True)


def set_user_active(db, user, target_id, active):
    def work(tx, actor):
        _require_manager(actor, "Hesap durumu değiştirme")
        if target_id == actor["id"] and not active:
            raise ValidationError("Kendi hesabınızı pasif yapamazsınız.")
        tx.execute("UPDATE users SET is_active = ? WHERE id = ?", (bool(active), target_id))

    _run(db, user, work)


def reset_user_password(db, user, target_id, new_password):
    if len(new_password or "") < 8:
        raise ValidationError("Parola en az 8 karakter olmalıdır.")

    def work(tx, actor):
        _require_manager(actor, "Parola sıfırlama")
        tx.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                   (auth.hash_password(new_password), target_id))

    _run(db, user, work)


def set_user_warehouses(db, user, target_id, warehouse_ids):
    def work(tx, actor):
        _require_manager(actor, "Depo yetkisi değiştirme")
        tx.execute("DELETE FROM user_warehouses WHERE user_id = ?", (target_id,))
        for wid in warehouse_ids:
            tx.execute("INSERT INTO user_warehouses (user_id, warehouse_id) VALUES (?, ?)",
                       (target_id, wid))

    _run(db, user, work)


# ---------------------------------------------------------------- depo / raf / ürün yönetimi
def accessible_warehouses(db, user):
    def work(tx, actor):
        allowed = _allowed_warehouse_ids(tx, actor)
        rows = tx.all("SELECT id, name FROM warehouses ORDER BY name")
        return [r for r in rows if allowed is None or r["id"] in allowed]

    return _run(db, user, work, readonly=True)


def list_locations(db, warehouse_ids=None):
    sql = ("SELECT l.id, l.code, l.warehouse_id, w.name AS warehouse_name "
           "FROM locations l JOIN warehouses w ON w.id = l.warehouse_id")
    params = ()
    if warehouse_ids is not None:
        ids = list(warehouse_ids)
        if not ids:
            return []
        sql += " WHERE l.warehouse_id IN (" + ",".join("?" * len(ids)) + ")"
        params = tuple(ids)
    with db.transaction(readonly=True) as tx:
        rows = tx.all(sql + " ORDER BY w.name, l.code", params)
    for r in rows:
        r["label"] = f"{r['warehouse_name']} / {r['code']}"
    return rows


def create_warehouse(db, user, name):
    name = (name or "").strip()
    if not name:
        raise ValidationError("Depo adı boş olamaz.")

    def work(tx, actor):
        _require_manager(actor, "Depo oluşturma")
        tx.execute("INSERT INTO warehouses (name) VALUES (?)", (name,))

    _run(db, user, work, unique_message="Bu isimde bir depo zaten var.")


def create_location(db, user, warehouse_id, code):
    code = (code or "").strip().upper()
    if not code:
        raise ValidationError("Raf kodu boş olamaz.")

    def work(tx, actor):
        _require_manager(actor, "Raf oluşturma")
        tx.execute("INSERT INTO locations (warehouse_id, code) VALUES (?, ?)",
                   (warehouse_id, code))

    _run(db, user, work, unique_message="Bu depoda aynı raf kodu zaten var.")


def create_product(db, user, code, name, unit, min_stock=0, barcode=None):
    code = (code or "").strip().upper()
    name = (name or "").strip()
    if not code or not name:
        raise ValidationError("Ürün kodu ve adı boş olamaz.")
    if unit not in UNITS:
        raise ValidationError("Geçersiz ölçü birimi.")
    try:
        min_stock = Decimal(str(min_stock))
    except InvalidOperation:
        raise ValidationError("Kritik stok seviyesi sayısal olmalıdır.")
    if min_stock < 0:
        raise ValidationError("Kritik stok seviyesi negatif olamaz.")

    def work(tx, actor):
        _require_manager(actor, "Ürün oluşturma")
        tx.execute(
            "INSERT INTO products (code, name, unit, min_stock, barcode) VALUES (?, ?, ?, ?, ?)",
            (code, name, unit, min_stock, (barcode or "").strip() or None),
        )

    _run(db, user, work, unique_message="Bu ürün kodu (veya barkod) zaten kayıtlı.")


def update_product(db, user, product_id, name, min_stock, is_active):
    if not (name or "").strip():
        raise ValidationError("Ürün adı boş olamaz.")
    if to_dec(min_stock) < 0:
        raise ValidationError("Kritik stok seviyesi negatif olamaz.")

    def work(tx, actor):
        _require_manager(actor, "Ürün güncelleme")
        tx.execute("UPDATE products SET name = ?, min_stock = ?, is_active = ? WHERE id = ?",
                   (name.strip(), min_stock, bool(is_active), product_id))

    _run(db, user, work)


# ---------------------------------------------------------------- sorgular
def search_products(db, text, include_inactive=False, limit=50):
    """Ürün kodu, adı veya barkoduna göre arar (Türkçe karakter duyarsız)."""
    tokens = norm_text(text).split()
    if not tokens:
        return []
    with db.transaction(readonly=True) as tx:
        rows = tx.all("SELECT * FROM products ORDER BY code")
    result = []
    for p in rows:
        p["is_active"] = bool(p["is_active"])
        if not p["is_active"] and not include_inactive:
            continue
        haystack = norm_text(f"{p['code']} {p['name']} {p['barcode'] or ''}")
        if all(t in haystack for t in tokens):
            result.append(p)
    return result[:limit]


def list_products(db, include_inactive=True):
    with db.transaction(readonly=True) as tx:
        rows = tx.all("SELECT * FROM products ORDER BY code")
    for p in rows:
        p["is_active"] = bool(p["is_active"])
    return [p for p in rows if include_inactive or p["is_active"]]


def product_stock_detail(db, product_id):
    """Ürünün konum bazlı stoğu, toplamı ve yoldaki (teslim edilmemiş) miktarı."""
    with db.transaction(readonly=True) as tx:
        product = _get_product(tx, product_id, must_be_active=False)
        rows = tx.all(
            "SELECT w.name AS warehouse_name, l.code AS location_code, s.quantity, l.id AS location_id "
            "FROM stock s JOIN locations l ON l.id = s.location_id "
            "JOIN warehouses w ON w.id = l.warehouse_id "
            "WHERE s.product_id = ? AND s.quantity > 0 ORDER BY w.name, l.code",
            (product_id,),
        )
        transit = tx.one(
            "SELECT COALESCE(SUM(quantity), 0) AS q FROM transfers "
            "WHERE product_id = ? AND status = 'YOLDA'", (product_id,))["q"]
    total = sum((to_dec(r["quantity"]) for r in rows), Decimal(0))
    return {"product": product, "rows": rows, "total": total, "in_transit": to_dec(transit)}


def stock_overview(db, warehouse_id=None):
    """Tüm güncel stok satırları (ürün x konum), isteğe bağlı depo filtresiyle."""
    sql = ("SELECT p.code AS product_code, p.name AS product_name, p.unit, "
           "w.name AS warehouse_name, l.code AS location_code, s.quantity "
           "FROM stock s JOIN products p ON p.id = s.product_id "
           "JOIN locations l ON l.id = s.location_id JOIN warehouses w ON w.id = l.warehouse_id "
           "WHERE s.quantity > 0")
    params = ()
    if warehouse_id:
        sql += " AND w.id = ?"
        params = (warehouse_id,)
    with db.transaction(readonly=True) as tx:
        return tx.all(sql + " ORDER BY p.code, w.name, l.code", params)


def critical_stock(db):
    """Toplam stoğu kritik seviyeye eşit veya altında olan aktif ürünler."""
    with db.transaction(readonly=True) as tx:
        rows = tx.all(
            "SELECT p.id, p.code, p.name, p.unit, p.min_stock, "
            "COALESCE(SUM(s.quantity), 0) AS total "
            "FROM products p LEFT JOIN stock s ON s.product_id = p.id "
            "WHERE p.is_active = ? "
            "GROUP BY p.id, p.code, p.name, p.unit, p.min_stock "
            "ORDER BY p.code", (True,))
    result = []
    for r in rows:
        total, minimum = to_dec(r["total"]), to_dec(r["min_stock"])
        if minimum > 0 and total <= minimum:
            r["total"], r["min_stock"] = total, minimum
            r["shortage"] = minimum - total
            result.append(r)
    return result


def _day_start_utc(d):
    return (datetime.combine(d, dtime.min) - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S")


def movement_history(db, user, product_id=None, movement_type=None, user_id=None,
                     date_from=None, date_to=None, limit=500):
    """Hareket geçmişi. Personel yalnızca KENDİ işlemlerini görür; sorumlu hepsini."""
    def work(tx, actor):
        where, params = [], []
        uid = user_id if actor["role"] == ROLE_MANAGER else actor["id"]
        if uid:
            where.append("m.user_id = ?"); params.append(uid)
        if product_id:
            where.append("m.product_id = ?"); params.append(product_id)
        if movement_type:
            where.append("m.movement_type = ?"); params.append(movement_type)
        if date_from:
            where.append("m.created_at >= ?"); params.append(_day_start_utc(date_from))
        if date_to:
            where.append("m.created_at < ?"); params.append(_day_start_utc(date_to + timedelta(days=1)))
        sql = (
            "SELECT m.id, m.created_at, p.code AS product_code, p.name AS product_name, p.unit, "
            "w.name AS warehouse_name, l.code AS location_code, m.movement_type, m.delta, "
            "m.quantity_after, m.note, u.full_name AS user_name, u.username "
            "FROM stock_movements m JOIN products p ON p.id = m.product_id "
            "JOIN locations l ON l.id = m.location_id JOIN warehouses w ON w.id = l.warehouse_id "
            "JOIN users u ON u.id = m.user_id "
            + ("WHERE " + " AND ".join(where) + " " if where else "")
            + "ORDER BY m.created_at DESC, m.id DESC LIMIT ?"
        )
        return tx.all(sql, tuple(params) + (limit,))

    return _run(db, user, work, readonly=True)


def pending_transfers(db, user):
    """Yolda olan transferler (personel yalnızca kendi depolarıyla ilgili olanları görür)."""
    def work(tx, actor):
        allowed = _allowed_warehouse_ids(tx, actor)
        rows = tx.all(
            "SELECT t.id, t.quantity, t.note, t.created_at, t.created_by, p.code AS product_code, "
            "p.name AS product_name, p.unit, lf.code AS from_code, wf.name AS from_wh, "
            "wf.id AS from_wh_id, lt.code AS to_code, wt.name AS to_wh, wt.id AS to_wh_id, "
            "u.full_name AS created_by_name "
            "FROM transfers t JOIN products p ON p.id = t.product_id "
            "JOIN locations lf ON lf.id = t.from_location_id JOIN warehouses wf ON wf.id = lf.warehouse_id "
            "JOIN locations lt ON lt.id = t.to_location_id JOIN warehouses wt ON wt.id = lt.warehouse_id "
            "JOIN users u ON u.id = t.created_by "
            "WHERE t.status = 'YOLDA' ORDER BY t.created_at, t.id"
        )
        if allowed is not None:
            rows = [r for r in rows if r["from_wh_id"] in allowed or r["to_wh_id"] in allowed]
        return rows

    return _run(db, user, work, readonly=True)


def audit_entries(db, user, limit=200):
    def work(tx, actor):
        _require_manager(actor, "Güvenlik kayıtlarını görme")
        return tx.all("SELECT id, created_at, username, action, detail FROM audit_log "
                      "ORDER BY id DESC LIMIT ?", (limit,))

    return _run(db, user, work, readonly=True)


# ---------------------------------------------------------------- stok işlemleri
def stock_in(db, user, request_id, product_id, location_id, quantity, unit, note=""):
    request_id = _need_request_id(request_id)

    def work(tx, actor):
        product = _get_product(tx, product_id)
        loc = _get_location(tx, location_id)
        _require_warehouse_access(tx, actor, loc, "stok girişi yapma")
        q = validate_quantity(quantity, product, unit)
        _check_duplicate(tx, "stock_movements", request_id)
        _increase(tx, product["id"], loc["id"], q)
        after = _stock_qty(tx, product["id"], loc["id"])
        _insert_movement(tx, request_id, product["id"], loc["id"], "GIRIS", q, after, note,
                         actor["id"])
        return {"product": product, "location": loc, "quantity": q, "balance": after}

    return _run(db, user, work)


def stock_out(db, user, request_id, product_id, location_id, quantity, unit, note=""):
    request_id = _need_request_id(request_id)

    def work(tx, actor):
        product = _get_product(tx, product_id)
        loc = _get_location(tx, location_id)
        _require_warehouse_access(tx, actor, loc, "stok çıkışı yapma")
        q = validate_quantity(quantity, product, unit)
        _check_duplicate(tx, "stock_movements", request_id)
        if not _decrease(tx, product["id"], loc["id"], q):
            current = _stock_qty(tx, product["id"], loc["id"])
            raise InsufficientStock(
                f"Yetersiz stok: {loc['label']} konumunda {fmt_qty(current)} {product['unit']} var, "
                f"{fmt_qty(q)} {product['unit']} çıkış istendi. İşlem yapılmadı."
            )
        after = _stock_qty(tx, product["id"], loc["id"])
        _insert_movement(tx, request_id, product["id"], loc["id"], "CIKIS", -q, after, note,
                         actor["id"])
        return {"product": product, "location": loc, "quantity": q, "balance": after}

    return _run(db, user, work)


def create_transfer(db, user, request_id, product_id, from_location_id, to_location_id,
                    quantity, unit, note=""):
    """Transferi başlatır: kaynaktan düşer, 'YOLDA' olarak bekler; hedefte TESLİM ALINCA artar."""
    request_id = _need_request_id(request_id)

    def work(tx, actor):
        product = _get_product(tx, product_id)
        src = _get_location(tx, from_location_id)
        dst = _get_location(tx, to_location_id)
        if src["id"] == dst["id"]:
            raise ValidationError("Kaynak ve hedef konum aynı olamaz.")
        _require_warehouse_access(tx, actor, src, "bu konumdan transfer başlatma")
        q = validate_quantity(quantity, product, unit)
        _check_duplicate(tx, "transfers", request_id)
        if not _decrease(tx, product["id"], src["id"], q):
            current = _stock_qty(tx, product["id"], src["id"])
            raise InsufficientStock(
                f"Yetersiz stok: {src['label']} konumunda {fmt_qty(current)} {product['unit']} var, "
                f"{fmt_qty(q)} {product['unit']} transfer istendi. İşlem yapılmadı."
            )
        tid = tx.one(
            "INSERT INTO transfers (request_id, product_id, from_location_id, to_location_id, "
            "quantity, note, created_by) VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (request_id, product["id"], src["id"], dst["id"], q, (note or "").strip() or None,
             actor["id"]),
        )["id"]
        after = _stock_qty(tx, product["id"], src["id"])
        _insert_movement(tx, f"{request_id}:out", product["id"], src["id"], "TRANSFER_CIKIS", -q,
                         after, note, actor["id"], transfer_id=tid)
        return {"transfer_id": tid, "product": product, "from": src, "to": dst, "quantity": q}

    return _run(db, user, work)


def _load_pending_transfer(tx, transfer_id):
    t = tx.one("SELECT * FROM transfers WHERE id = ?", (transfer_id,))
    if not t:
        raise NotFound("Transfer kaydı bulunamadı.")
    return t


def receive_transfer(db, user, transfer_id):
    """Hedef depoda transferi teslim alır; stok hedef konuma işlenir."""
    def work(tx, actor):
        t = _load_pending_transfer(tx, transfer_id)
        dst = _get_location(tx, t["to_location_id"])
        _require_warehouse_access(tx, actor, dst, "bu transferi teslim alma")
        cur = tx.execute(
            "UPDATE transfers SET status = 'TESLIM_ALINDI', received_by = ?, "
            "received_at = CURRENT_TIMESTAMP WHERE id = ? AND status = 'YOLDA'",
            (actor["id"], t["id"]),
        )
        if cur.rowcount != 1:
            raise ConflictError("Bu transfer zaten işlem görmüş (teslim alınmış veya iptal edilmiş).")
        q = to_dec(t["quantity"])
        _increase(tx, t["product_id"], dst["id"], q)
        after = _stock_qty(tx, t["product_id"], dst["id"])
        _insert_movement(tx, f"transfer:{t['id']}:in", t["product_id"], dst["id"],
                         "TRANSFER_GIRIS", q, after, t["note"], actor["id"], transfer_id=t["id"])
        return {"transfer_id": t["id"], "to": dst, "quantity": q}

    return _run(db, user, work)


def cancel_transfer(db, user, transfer_id, reason):
    """Yoldaki transferi iptal eder; miktar kaynak konuma iade edilir."""
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise ValidationError("İptal gerekçesi yazılmalıdır.")

    def work(tx, actor):
        t = _load_pending_transfer(tx, transfer_id)
        if actor["role"] != ROLE_MANAGER and t["created_by"] != actor["id"]:
            raise PermissionDenied("Transferi yalnızca başlatan kişi veya Depo Sorumlusu iptal edebilir.")
        src = _get_location(tx, t["from_location_id"])
        cur = tx.execute(
            "UPDATE transfers SET status = 'IPTAL', received_by = ?, "
            "received_at = CURRENT_TIMESTAMP WHERE id = ? AND status = 'YOLDA'",
            (actor["id"], t["id"]),
        )
        if cur.rowcount != 1:
            raise ConflictError("Bu transfer zaten işlem görmüş (teslim alınmış veya iptal edilmiş).")
        q = to_dec(t["quantity"])
        _increase(tx, t["product_id"], src["id"], q)
        after = _stock_qty(tx, t["product_id"], src["id"])
        _insert_movement(tx, f"transfer:{t['id']}:cancel", t["product_id"], src["id"],
                         "TRANSFER_IPTAL", q, after, f"İptal: {reason}", actor["id"],
                         transfer_id=t["id"])
        return {"transfer_id": t["id"], "from": src, "quantity": q}

    return _run(db, user, work)


def current_stock(db, user, product_id, location_id):
    """Sayım ekranında 'sistemdeki miktar' göstermek için."""
    with db.transaction(readonly=True) as tx:
        return _stock_qty(tx, product_id, location_id)


def stock_count_adjust(db, user, request_id, product_id, location_id, counted_quantity, reason):
    """Sayım sonucu sistem stoğunu düzeltir (YALNIZCA Depo Sorumlusu)."""
    request_id = _need_request_id(request_id)

    def work(tx, actor):
        _require_manager(actor, "Stok düzeltmesi")
        reason_text = (reason or "").strip()
        if len(reason_text) < 3:
            raise ValidationError("Sayım farkı için gerekçe yazılmalıdır.")
        product = _get_product(tx, product_id)
        loc = _get_location(tx, location_id)
        try:
            counted = Decimal(str(counted_quantity).replace(",", "."))
        except (InvalidOperation, ValueError):
            raise ValidationError("Sayılan miktar sayısal olmalıdır.")
        if not counted.is_finite() or counted < 0:
            raise ValidationError("Sayılan miktar sıfır veya daha büyük olmalıdır.")
        if counted > 0:
            validate_quantity(counted, product)
        row = tx.one("SELECT quantity FROM stock WHERE product_id = ? AND location_id = ?",
                     (product["id"], loc["id"]))
        current = to_dec(row["quantity"]) if row else Decimal(0)
        diff = counted - current
        if diff == 0:
            return {"changed": False, "product": product, "location": loc,
                    "system": current, "counted": counted, "diff": diff}
        _check_duplicate(tx, "stock_movements", request_id)
        if row is None:
            tx.execute("INSERT INTO stock (product_id, location_id, quantity) VALUES (?, ?, ?)",
                       (product["id"], loc["id"], counted))
        else:
            cur = tx.execute(
                "UPDATE stock SET quantity = ?, updated_at = CURRENT_TIMESTAMP "
                "WHERE product_id = ? AND location_id = ? AND quantity = ?",
                (counted, product["id"], loc["id"], row["quantity"]),
            )
            if cur.rowcount != 1:
                raise ConflictError("Stok bu sırada başka bir işlemle değişti; ekranı yenileyip tekrar deneyin.")
        note = f"Sayım: sistem {fmt_qty(current)}, sayılan {fmt_qty(counted)}. Gerekçe: {reason_text}"
        _insert_movement(tx, request_id, product["id"], loc["id"], "SAYIM_DUZELTME", diff,
                         counted, note, actor["id"])
        return {"changed": True, "product": product, "location": loc, "system": current,
                "counted": counted, "diff": diff}

    return _run(db, user, work)
