"""Stok sorgulama: ürün kodu/adı ile arama, konum bazlı stok, son hareketler."""
import pandas as pd
import streamlit as st

from core import services as svc
from ui import common


def render(db, user):
    st.subheader("🔎 Stok Sorgula")
    tab_one, tab_all = st.tabs(["Ürün ara", "Tüm stok listesi"])

    with tab_one:
        product = common.product_picker(db, "search")
        if product:
            common.show_stock(db, product["id"])
            hist = svc.movement_history(db, user, product_id=product["id"], limit=10)
            title = "Son hareketler" if user["role"] == svc.ROLE_MANAGER else "Bu ürün için son işlemleriniz"
            with st.expander(title):
                if hist:
                    st.dataframe(pd.DataFrame([{
                        "Tarih": svc.fmt_ts(h["created_at"]),
                        "İşlem": svc.MOVEMENT_LABELS[h["movement_type"]],
                        "Raf": f"{h['warehouse_name']} / {h['location_code']}",
                        "Miktar": f"{svc.fmt_qty(h['delta'])} {h['unit']}",
                        "Kullanıcı": h["user_name"],
                    } for h in hist]), hide_index=True)
                else:
                    st.caption("Kayıt yok.")

    with tab_all:
        rows = svc.stock_overview(db, common.active_warehouse_id())
        st.caption("Seçili depodaki tüm güncel stok.")
        if rows:
            st.dataframe(pd.DataFrame([{
                "Ürün kodu": r["product_code"], "Ürün": r["product_name"],
                "Raf": r["location_code"],
                "Miktar": f"{svc.fmt_qty(r['quantity'])} {r['unit']}",
            } for r in rows]), hide_index=True)
        else:
            st.info("Bu depoda stok kaydı yok.")
