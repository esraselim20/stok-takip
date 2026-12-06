"""Ana ekran: özet ve hızlı işlem seçimi."""
import pandas as pd
import streamlit as st

from core import services as svc
from ui import common


def render(db, user):
    st.subheader(f"Merhaba, {user['full_name']}")
    st.caption(f"Rol: {svc.ROLE_LABELS[user['role']]}")

    critical = svc.critical_stock(db)
    pending = svc.pending_transfers(db, user)
    c1, c2 = st.columns(2)
    c1.metric("Kritik stoktaki ürün", len(critical))
    c2.metric("Yolda bekleyen transfer", len(pending))

    st.markdown("#### Hızlı işlem")
    a, b = st.columns(2)
    a.button(common.PAGE_IN, on_click=common.go, args=(common.PAGE_IN,), key="q_in")
    b.button(common.PAGE_OUT, on_click=common.go, args=(common.PAGE_OUT,), key="q_out")
    c, d = st.columns(2)
    c.button(common.PAGE_TRANSFER, on_click=common.go, args=(common.PAGE_TRANSFER,), key="q_tr")
    d.button(common.PAGE_SEARCH, on_click=common.go, args=(common.PAGE_SEARCH,), key="q_se")

    if pending:
        st.info(f"🔁 {len(pending)} transfer teslim alınmayı bekliyor. Transfer ekranından işlem yapabilirsiniz.")

    if critical:
        st.markdown("#### ⚠️ Kritik stok uyarıları")
        df = pd.DataFrame([{
            "Ürün": f"{c['code']} — {c['name']}",
            "Mevcut": f"{svc.fmt_qty(c['total'])} {c['unit']}",
            "Kritik seviye": f"{svc.fmt_qty(c['min_stock'])} {c['unit']}",
        } for c in critical])
        st.dataframe(df, hide_index=True)
    else:
        st.success("Kritik seviyede ürün yok.")
