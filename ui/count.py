"""Sayım ve stok düzeltme: fiziksel sayım ile sistem stoğu uyuşmadığında."""
import streamlit as st

from core import services as svc
from ui import common


def render(db, user):
    st.subheader("🧮 Sayım / Stok Düzeltme")
    if user["role"] != svc.ROLE_MANAGER:
        st.warning(
            "Stok düzeltmesi yalnızca **Depo Sorumlusu** yetkisindedir. "
            "Buradan deneme yaparsanız işlem reddedilir ve deneme güvenlik kaydına yazılır."
        )
    st.caption("Raftaki fiziksel sayımı girin; sistem farkı hesaplar ve gerekçesiyle birlikte kaydeder.")

    product = common.product_picker(db, "cnt")
    if not product:
        return
    wh_id = common.active_warehouse_id()
    if user["role"] == svc.ROLE_MANAGER:
        locations = svc.list_locations(db, None)
    else:
        locations = svc.list_locations(db, [wh_id] if wh_id else [])
    if not locations:
        st.warning("Raf bulunamadı.")
        return
    labels = {l["id"]: l["label"] for l in locations}
    loc_id = st.selectbox("Raf", list(labels), format_func=lambda i: labels[i],
                          key=common.k("cnt_loc"))
    pid, unit = product["id"], product["unit"]
    system_qty = svc.current_stock(db, user, pid, loc_id)
    st.metric("Sistemdeki miktar", f"{svc.fmt_qty(system_qty)} {unit}")

    counted = st.number_input(f"Sayılan (fiziksel) miktar ({unit})", min_value=0.0,
                              value=float(system_qty), step=1.0,
                              key=common.k(f"cnt_qty_{pid}_{loc_id}"))
    diff = svc.to_dec(counted) - system_qty
    if diff == 0:
        st.success("Fark yok: sayım sistemle uyumlu.")
    else:
        st.warning(f"Fark: {'+' if diff > 0 else ''}{svc.fmt_qty(diff)} {unit}")
    reason = st.text_input("Fark gerekçesi (zorunlu)", key=common.k("cnt_reason"),
                           placeholder="örn. raf sayımında 3 adet eksik çıktı")

    if st.button("Düzeltmeyi uygula", type="primary", key=common.k("cnt_btn")):
        common.run_action(
            lambda: svc.stock_count_adjust(db, user, common.request_id("cnt"), pid, loc_id,
                                           counted, reason),
            "cnt",
            lambda r: ("✅ Stok düzeltildi: " if r["changed"] else "ℹ️ Fark yok, kayıt yapılmadı. ")
            + f"{r['location']['label']} sistem {svc.fmt_qty(r['system'])} → sayılan "
              f"{svc.fmt_qty(r['counted'])} {unit}",
        )
