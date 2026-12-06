"""Ekranların ortak yardımcıları: mesajlar, çift gönderim koruması, ürün seçici."""
import uuid

import pandas as pd
import streamlit as st

from core import services as svc
from core.db import DatabaseUnavailable

# Menü adları (app.py ve ana sayfadaki hızlı butonlar aynı adları kullanır)
PAGE_HOME = "🏠 Ana Sayfa"
PAGE_SEARCH = "🔎 Stok Sorgula"
PAGE_IN = "📥 Stok Girişi"
PAGE_OUT = "📤 Stok Çıkışı"
PAGE_TRANSFER = "🔁 Transfer"
PAGE_HISTORY = "📜 Hareket Geçmişi"
PAGE_COUNT = "🧮 Sayım / Düzeltme"
PAGE_ADMIN = "⚙️ Yönetim"


# ---------------------------------------------------------------- form anahtarları
def nonce() -> int:
    return st.session_state.setdefault("nonce", 0)


def k(name: str) -> str:
    """Widget anahtarı. Başarılı işlemden sonra nonce artar -> form alanları sıfırlanır."""
    return f"{name}_{nonce()}"


def request_id(form: str) -> str:
    """Her form gösterimi için benzersiz işlem kimliği. Başarılı kayıt olana kadar AYNI kalır;
    böylece bağlantı kopup form yeniden gönderilirse çift kayıt oluşmaz."""
    key = f"rid_{form}"
    if key not in st.session_state:
        st.session_state[key] = uuid.uuid4().hex
    return st.session_state[key]


def finish_form(form):
    if form:
        st.session_state.pop(f"rid_{form}", None)
    st.session_state["nonce"] = nonce() + 1


def go(page: str):
    st.session_state["page"] = page


def active_warehouse_id():
    return st.session_state.get("active_wh")


# ---------------------------------------------------------------- mesajlar
def flash(kind: str, message: str):
    st.session_state["flash"] = (kind, message)


def show_flash():
    item = st.session_state.pop("flash", None)
    if item:
        kind, message = item
        {"success": st.success, "info": st.info, "warning": st.warning,
         "error": st.error}.get(kind, st.info)(message)


def run_action(action, form, success_text):
    """Servis çağrısını yapar; hataları kullanıcıya anlaşılır biçimde gösterir.
    Başarılıysa mesajı kaydedip sayfayı yeniler (st.rerun)."""
    try:
        result = action()
    except svc.DuplicateRequest as exc:
        finish_form(form)
        flash("info", "ℹ️ " + exc.message)
        st.rerun()
    except svc.PermissionDenied as exc:
        st.error("⛔ " + exc.message)
        return None
    except svc.ServiceError as exc:
        st.error("⚠️ " + exc.message)
        return None
    except DatabaseUnavailable as exc:
        st.error(
            f"📡 {exc} İşlemin kaydedilip kaydedilmediğinden emin olamıyoruz. Aynı formu tekrar "
            "göndermeniz güvenlidir (aynı işlem iki kez kaydedilmez); emin olmak için Hareket "
            "Geçmişi'ne de bakabilirsiniz."
        )
        return None
    except Exception as exc:  # beklenmeyen hata: işlem geri alınmıştır
        st.error("Beklenmeyen bir hata oluştu; işlem kaydedilmedi. Tekrar deneyin, sorun sürerse "
                 "Depo Sorumlusu'na bildirin.")
        st.caption(f"Teknik ayrıntı: {type(exc).__name__}: {str(exc)[:200]}")
        return None
    finish_form(form)
    flash("success", success_text(result))
    st.rerun()


# ---------------------------------------------------------------- ortak ekran parçaları
def product_picker(db, key: str, label: str = "Ürün kodu veya adı"):
    """Arama kutusu + sonuç listesi. Seçilen ürünü (sözlük) döndürür; yoksa None."""
    text = st.text_input(label, key=k(f"{key}_q"), placeholder="örn. VID-001 veya cıvata")
    if not text.strip():
        st.caption("Ürün kodunun veya adının bir kısmını yazıp Enter'a basın.")
        return None
    products = svc.search_products(db, text)
    if not products:
        st.warning("🔎 Ürün bulunamadı. Kodu/adı kontrol edin (pasif ürünler listelenmez).")
        return None
    labels = {p["id"]: f"{p['code']} — {p['name']} ({p['unit']})" for p in products}
    pid = st.selectbox("Ürün seçin", list(labels), format_func=lambda i: labels[i],
                       key=k(f"{key}_sel"))
    return next(p for p in products if p["id"] == pid)


def show_stock(db, product_id):
    """Ürünün konum bazlı güncel stoğunu ve kritik seviye uyarısını gösterir."""
    detail = svc.product_stock_detail(db, product_id)
    p, unit = detail["product"], detail["product"]["unit"]
    c1, c2, c3 = st.columns(3)
    c1.metric("Toplam stok", f"{svc.fmt_qty(detail['total'])} {unit}")
    c2.metric("Kritik seviye", f"{svc.fmt_qty(p['min_stock'])} {unit}")
    c3.metric("Yolda", f"{svc.fmt_qty(detail['in_transit'])} {unit}")
    if svc.to_dec(p["min_stock"]) > 0 and detail["total"] <= svc.to_dec(p["min_stock"]):
        st.warning("⚠️ Kritik stok seviyesinde veya altında.")
    if detail["rows"]:
        df = pd.DataFrame([{
            "Depo": r["warehouse_name"], "Raf": r["location_code"],
            "Miktar": f"{svc.fmt_qty(r['quantity'])} {unit}",
        } for r in detail["rows"]])
        st.dataframe(df, hide_index=True)
    else:
        st.info("Bu üründen hiçbir rafta stok yok.")
    return detail
