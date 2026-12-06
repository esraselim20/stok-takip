"""Stok girişi ve stok çıkışı ekranları."""
import streamlit as st

from core import services as svc
from ui import common


def render_in(db, user):
    _render(db, user, "in")


def render_out(db, user):
    _render(db, user, "out")


def _render(db, user, mode):
    is_in = mode == "in"
    st.subheader("📥 Stok Girişi" if is_in else "📤 Stok Çıkışı")

    wh_id = common.active_warehouse_id()
    if wh_id is None:
        st.warning("Çalışabileceğiniz bir depo tanımlı değil. Depo Sorumlusu'na başvurun.")
        return

    product = common.product_picker(db, mode)
    if not product:
        return
    common.show_stock(db, product["id"])

    locations = svc.list_locations(db, [wh_id])
    if not locations:
        st.warning("Seçili depoda raf tanımlı değil.")
        return
    codes = {loc["id"]: loc["code"] for loc in locations}
    pid = product["id"]

    with st.form(common.k(f"form_{mode}")):
        loc_id = st.selectbox("Raf / konum", list(codes), format_func=lambda i: codes[i],
                              key=common.k(f"{mode}_loc"))
        c1, c2 = st.columns(2)
        qty = c1.number_input("Miktar", min_value=0.0, value=1.0, step=1.0,
                              key=common.k(f"{mode}_qty"))
        unit = c2.selectbox("Birim", svc.UNITS, index=svc.UNITS.index(product["unit"]),
                            key=common.k(f"{mode}_unit_{pid}"))
        note = st.text_input("Açıklama (isteğe bağlı)", key=common.k(f"{mode}_note"))
        confirmed = True
        if not is_in:
            confirmed = st.checkbox("Ürünü, miktarı ve rafı kontrol ettim",
                                    key=common.k(f"{mode}_ok"))
        submitted = st.form_submit_button("Girişi kaydet" if is_in else "Çıkışı kaydet",
                                          type="primary")

    if not submitted:
        return
    if not confirmed:
        st.error("Lütfen kontrol onay kutusunu işaretleyin.")
        return

    if is_in:
        def action():
            return svc.stock_in(db, user, common.request_id(mode), pid, loc_id, qty, unit, note)
        verb = "girişi yapıldı"
    else:
        def action():
            return svc.stock_out(db, user, common.request_id(mode), pid, loc_id, qty, unit, note)
        verb = "çıkışı yapıldı"

    common.run_action(
        action, mode,
        lambda r: (f"✅ {svc.fmt_qty(r['quantity'])} {unit} {r['product']['code']} {verb}. "
                   f"{r['location']['label']} güncel stok: {svc.fmt_qty(r['balance'])} {unit}"),
    )
