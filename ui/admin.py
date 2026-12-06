"""Yönetim ekranı (yalnızca Depo Sorumlusu): kritik stok raporu, kullanıcılar, ürünler,
depo/raf tanımları ve güvenlik kayıtları."""
import pandas as pd
import streamlit as st

from core import services as svc
from ui import common


def render(db, user):
    st.subheader("⚙️ Yönetim")
    if user["role"] != svc.ROLE_MANAGER:
        st.error("⛔ Bu ekran yalnızca Depo Sorumlusu içindir.")
        return
    tabs = st.tabs(["Kritik stok", "Kullanıcılar", "Ürünler", "Depo ve raflar", "Güvenlik kayıtları"])
    with tabs[0]:
        _critical(db)
    with tabs[1]:
        _users(db, user)
    with tabs[2]:
        _products(db, user)
    with tabs[3]:
        _warehouses(db, user)
    with tabs[4]:
        _audit(db, user)


def _critical(db):
    rows = svc.critical_stock(db)
    if not rows:
        st.success("Kritik seviyede ürün yok.")
        return
    df = pd.DataFrame([{
        "Ürün kodu": r["code"], "Ürün": r["name"],
        "Mevcut": f"{svc.fmt_qty(r['total'])} {r['unit']}",
        "Kritik seviye": f"{svc.fmt_qty(r['min_stock'])} {r['unit']}",
        "Eksik": f"{svc.fmt_qty(r['shortage'])} {r['unit']}",
    } for r in rows])
    st.dataframe(df, hide_index=True)
    st.download_button("⬇️ CSV olarak indir", df.to_csv(index=False).encode("utf-8-sig"),
                       file_name="kritik_stok.csv", mime="text/csv")


def _users(db, user):
    users = svc.list_users(db, user)
    st.dataframe(pd.DataFrame([{
        "Kullanıcı adı": u["username"], "Ad soyad": u["full_name"],
        "Rol": svc.ROLE_LABELS[u["role"]], "Depolar": u["warehouses"],
        "Durum": "Aktif" if u["is_active"] else "Pasif",
    } for u in users]), hide_index=True)

    warehouses = svc.accessible_warehouses(db, user)
    wh_labels = {w["id"]: w["name"] for w in warehouses}

    with st.expander("➕ Yeni kullanıcı ekle"):
        with st.form(common.k("form_newuser")):
            full_name = st.text_input("Ad soyad", key=common.k("nu_name"))
            username = st.text_input("Kullanıcı adı", key=common.k("nu_user"))
            role = st.selectbox("Rol", list(svc.ROLE_LABELS), format_func=lambda r: svc.ROLE_LABELS[r],
                                key=common.k("nu_role"))
            password = st.text_input("Parola (en az 8 karakter)", type="password", key=common.k("nu_pw"))
            wh_ids = st.multiselect("Çalışabileceği depolar (personel için)", list(wh_labels),
                                    format_func=lambda i: wh_labels[i], key=common.k("nu_wh"))
            ok = st.form_submit_button("Kullanıcıyı oluştur", type="primary")
        if ok:
            common.run_action(
                lambda: svc.create_user(db, user, username, full_name, role, password, wh_ids),
                "newuser", lambda r: f"✅ Kullanıcı '{username.strip().lower()}' oluşturuldu.")

    with st.expander("✏️ Kullanıcı düzenle"):
        labels = {u["id"]: f"{u['full_name']} ({u['username']})" for u in users}
        uid = st.selectbox("Kullanıcı", list(labels), format_func=lambda i: labels[i], key="edit_user")
        target = next(u for u in users if u["id"] == uid)
        c1, c2 = st.columns(2)
        if target["is_active"]:
            if c1.button("Hesabı pasif yap", key="deact"):
                common.run_action(lambda: svc.set_user_active(db, user, uid, False), None,
                                  lambda r: "✅ Hesap pasif yapıldı; kullanıcı artık giriş yapamaz.")
        else:
            if c1.button("Hesabı aktif yap", key="act"):
                common.run_action(lambda: svc.set_user_active(db, user, uid, True), None,
                                  lambda r: "✅ Hesap aktif yapıldı.")
        new_pw = st.text_input("Yeni parola (en az 8 karakter)", type="password", key="reset_pw")
        if st.button("Parolayı sıfırla", key="reset_btn"):
            common.run_action(lambda: svc.reset_user_password(db, user, uid, new_pw), None,
                              lambda r: "✅ Parola güncellendi.")
        if target["role"] == svc.ROLE_STAFF:
            wh_ids = st.multiselect("Çalışabileceği depolar", list(wh_labels),
                                    default=[i for i in target["warehouse_ids"] if i in wh_labels],
                                    format_func=lambda i: wh_labels[i], key=f"edit_wh_{uid}")
            if st.button("Depo yetkilerini kaydet", key="wh_btn"):
                if not wh_ids:
                    st.error("Personel için en az bir depo seçili olmalıdır.")
                    return
                common.run_action(lambda: svc.set_user_warehouses(db, user, uid, wh_ids), None,
                                  lambda r: "✅ Depo yetkileri güncellendi.")


def _products(db, user):
    products = svc.list_products(db)
    st.dataframe(pd.DataFrame([{
        "Kod": p["code"], "Ad": p["name"], "Birim": p["unit"],
        "Kritik seviye": svc.fmt_qty(p["min_stock"]), "Barkod": p["barcode"] or "",
        "Durum": "Aktif" if p["is_active"] else "Pasif",
    } for p in products]), hide_index=True)

    with st.expander("➕ Yeni ürün ekle"):
        with st.form(common.k("form_newprod")):
            code = st.text_input("Ürün kodu", key=common.k("np_code"))
            name = st.text_input("Ürün adı", key=common.k("np_name"))
            c1, c2 = st.columns(2)
            unit = c1.selectbox("Ölçü birimi", svc.UNITS, key=common.k("np_unit"))
            min_stock = c2.number_input("Kritik stok seviyesi", min_value=0.0, value=0.0, step=1.0,
                                        key=common.k("np_min"))
            barcode = st.text_input("Barkod (isteğe bağlı)", key=common.k("np_bar"))
            ok = st.form_submit_button("Ürünü ekle", type="primary")
        if ok:
            common.run_action(
                lambda: svc.create_product(db, user, code, name, unit, min_stock, barcode),
                "newprod", lambda r: f"✅ Ürün '{code.strip().upper()}' eklendi.")

    if products:
        with st.expander("✏️ Ürün düzenle"):
            labels = {p["id"]: f"{p['code']} — {p['name']}" for p in products}
            pid = st.selectbox("Ürün", list(labels), format_func=lambda i: labels[i], key="edit_prod")
            p = next(x for x in products if x["id"] == pid)
            new_name = st.text_input("Ürün adı", value=p["name"], key=f"ep_name_{pid}")
            new_min = st.number_input("Kritik stok seviyesi", min_value=0.0,
                                      value=float(p["min_stock"]), step=1.0, key=f"ep_min_{pid}")
            active = st.checkbox("Aktif", value=p["is_active"], key=f"ep_act_{pid}")
            if st.button("Değişiklikleri kaydet", key="ep_btn"):
                common.run_action(
                    lambda: svc.update_product(db, user, pid, new_name, new_min, active), None,
                    lambda r: "✅ Ürün güncellendi.")


def _warehouses(db, user):
    locations = svc.list_locations(db)
    if locations:
        st.dataframe(pd.DataFrame([{"Depo": l["warehouse_name"], "Raf": l["code"]}
                                   for l in locations]), hide_index=True)
    with st.expander("➕ Yeni depo ekle"):
        with st.form(common.k("form_newwh")):
            wh_name = st.text_input("Depo adı", key=common.k("nw_name"))
            ok = st.form_submit_button("Depoyu ekle", type="primary")
        if ok:
            common.run_action(lambda: svc.create_warehouse(db, user, wh_name), "newwh",
                              lambda r: f"✅ Depo '{wh_name.strip()}' eklendi.")
    warehouses = svc.accessible_warehouses(db, user)
    if warehouses:
        with st.expander("➕ Yeni raf ekle"):
            labels = {w["id"]: w["name"] for w in warehouses}
            with st.form(common.k("form_newloc")):
                wid = st.selectbox("Depo", list(labels), format_func=lambda i: labels[i],
                                   key=common.k("nl_wh"))
                code = st.text_input("Raf kodu (örn. A-01-03)", key=common.k("nl_code"))
                ok = st.form_submit_button("Rafı ekle", type="primary")
            if ok:
                common.run_action(lambda: svc.create_location(db, user, wid, code), "newloc",
                                  lambda r: f"✅ Raf '{code.strip().upper()}' eklendi.")


def _audit(db, user):
    st.caption("Başarısız girişler ve yetkisiz işlem denemeleri burada listelenir.")
    rows = svc.audit_entries(db, user)
    if not rows:
        st.info("Kayıt yok.")
        return
    st.dataframe(pd.DataFrame([{
        "Tarih": svc.fmt_ts(r["created_at"]), "Kullanıcı": r["username"] or "-",
        "Olay": r["action"], "Ayrıntı": r["detail"] or "",
    } for r in rows]), hide_index=True)
