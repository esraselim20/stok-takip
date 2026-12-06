"""Stok hareket geçmişi (kim, ne zaman, ne yaptı)."""
import pandas as pd
import streamlit as st

from core import services as svc


def render(db, user):
    st.subheader("📜 Hareket Geçmişi")
    is_manager = user["role"] == svc.ROLE_MANAGER
    if not is_manager:
        st.caption("Yalnızca kendi yaptığınız işlemler listelenir.")

    products = svc.list_products(db)
    prod_labels = {0: "Tüm ürünler"} | {p["id"]: f"{p['code']} — {p['name']}" for p in products}
    type_labels = {"": "Tüm işlem türleri"} | svc.MOVEMENT_LABELS

    f1, f2 = st.columns(2)
    product_id = f1.selectbox("Ürün", list(prod_labels), format_func=lambda i: prod_labels[i])
    mtype = f2.selectbox("İşlem türü", list(type_labels), format_func=lambda i: type_labels[i])

    user_id = None
    if is_manager:
        users = svc.list_users(db, user)
        user_labels = {0: "Tüm kullanıcılar"} | {u["id"]: f"{u['full_name']} ({u['username']})" for u in users}
        user_id = st.selectbox("Kullanıcı", list(user_labels), format_func=lambda i: user_labels[i]) or None

    dates = st.date_input("Tarih aralığı (isteğe bağlı)", value=(), format="DD.MM.YYYY")
    date_from = date_to = None
    if isinstance(dates, (tuple, list)) and len(dates) == 2:
        date_from, date_to = dates

    rows = svc.movement_history(
        db, user, product_id=product_id or None, movement_type=mtype or None,
        user_id=user_id, date_from=date_from, date_to=date_to,
    )
    if not rows:
        st.info("Kayıt bulunamadı.")
        return

    df = pd.DataFrame([{
        "Tarih": svc.fmt_ts(r["created_at"]),
        "Ürün": f"{r['product_code']} {r['product_name']}",
        "Depo / Raf": f"{r['warehouse_name']} / {r['location_code']}",
        "İşlem": svc.MOVEMENT_LABELS[r["movement_type"]],
        "Miktar": ("+" if svc.to_dec(r["delta"]) > 0 else "") + f"{svc.fmt_qty(r['delta'])} {r['unit']}",
        "Kalan": f"{svc.fmt_qty(r['quantity_after'])} {r['unit']}",
        "Kullanıcı": r["user_name"],
        "Açıklama": r["note"] or "",
    } for r in rows])
    st.caption(f"{len(df)} kayıt (en yeni üstte, en fazla 500).")
    st.dataframe(df, hide_index=True)
    st.download_button("⬇️ CSV olarak indir", df.to_csv(index=False).encode("utf-8-sig"),
                       file_name="hareket_gecmisi.csv", mime="text/csv")
