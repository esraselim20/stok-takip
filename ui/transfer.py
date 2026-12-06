"""Depo/raf transferi: başlat -> yolda -> teslim al (veya iptal)."""
import pandas as pd
import streamlit as st

from core import services as svc
from ui import common


def render(db, user):
    st.subheader("🔁 Transfer")
    tab_new, tab_pending = st.tabs(["Yeni transfer", "Yoldaki transferler"])
    with tab_new:
        _new_transfer(db, user)
    with tab_pending:
        _pending(db, user)


def _new_transfer(db, user):
    wh_id = common.active_warehouse_id()
    if wh_id is None:
        st.warning("Çalışabileceğiniz bir depo tanımlı değil.")
        return
    st.caption("Transfer başlatılınca ürün kaynak raftan düşer ve 'Yolda' olur. "
               "Hedefte teslim alınınca hedef rafın stoğuna eklenir.")
    product = common.product_picker(db, "tr")
    if not product:
        return
    common.show_stock(db, product["id"])

    sources = svc.list_locations(db, [wh_id])
    targets = svc.list_locations(db)
    if not sources:
        st.warning("Seçili depoda raf tanımlı değil.")
        return
    src_labels = {l["id"]: l["label"] for l in sources}
    dst_labels = {l["id"]: l["label"] for l in targets}
    pid = product["id"]

    with st.form(common.k("form_tr")):
        src = st.selectbox("Kaynak raf", list(src_labels), format_func=lambda i: src_labels[i],
                           key=common.k("tr_src"))
        dst = st.selectbox("Hedef depo / raf", list(dst_labels),
                           format_func=lambda i: dst_labels[i], key=common.k("tr_dst"))
        c1, c2 = st.columns(2)
        qty = c1.number_input("Miktar", min_value=0.0, value=1.0, step=1.0, key=common.k("tr_qty"))
        unit = c2.selectbox("Birim", svc.UNITS, index=svc.UNITS.index(product["unit"]),
                            key=common.k(f"tr_unit_{pid}"))
        note = st.text_input("Açıklama (isteğe bağlı)", key=common.k("tr_note"))
        confirmed = st.checkbox("Ürünü, miktarı, kaynak ve hedef rafı kontrol ettim",
                                key=common.k("tr_ok"))
        submitted = st.form_submit_button("Transferi başlat", type="primary")

    if not submitted:
        return
    if not confirmed:
        st.error("Lütfen kontrol onay kutusunu işaretleyin.")
        return
    common.run_action(
        lambda: svc.create_transfer(db, user, common.request_id("tr"), pid, src, dst, qty, unit, note),
        "tr",
        lambda r: (f"✅ Transfer #{r['transfer_id']} başlatıldı: {svc.fmt_qty(r['quantity'])} {unit} "
                   f"{r['product']['code']} → {r['to']['label']} (yolda, teslim alınmayı bekliyor)."),
    )


def _pending(db, user):
    pending = svc.pending_transfers(db, user)
    if not pending:
        st.success("Yolda bekleyen transfer yok.")
        return
    for t in pending:
        unit = t["unit"]
        with st.container(border=True):
            st.markdown(
                f"**#{t['id']} — {t['product_code']} {t['product_name']}**  \n"
                f"{svc.fmt_qty(t['quantity'])} {unit}  \n"
                f"{t['from_wh']} / {t['from_code']} → **{t['to_wh']} / {t['to_code']}**  \n"
                f"Başlatan: {t['created_by_name']} • {svc.fmt_ts(t['created_at'])}"
                + (f"  \nNot: {t['note']}" if t["note"] else "")
            )
            if st.button("✅ Teslim al", key=f"recv_{t['id']}", type="primary"):
                common.run_action(
                    lambda t=t: svc.receive_transfer(db, user, t["id"]), None,
                    lambda r, t=t: (f"✅ Transfer #{t['id']} teslim alındı. "
                                    f"{r['to']['label']} stoğuna {svc.fmt_qty(r['quantity'])} {unit} eklendi."),
                )
            with st.expander("Transferi iptal et (kaynağa iade)"):
                reason = st.text_input("İptal gerekçesi", key=f"reason_{t['id']}")
                if st.button("İptal et", key=f"cancel_{t['id']}"):
                    common.run_action(
                        lambda t=t, reason=reason: svc.cancel_transfer(db, user, t["id"], reason), None,
                        lambda r, t=t: (f"↩️ Transfer #{t['id']} iptal edildi. "
                                        f"{svc.fmt_qty(r['quantity'])} {unit} {r['from']['label']} rafına iade edildi."),
                    )
