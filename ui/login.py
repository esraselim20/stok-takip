"""Giriş ve ilk kurulum ekranları."""
import streamlit as st

from core import services as svc
from core.db import DatabaseUnavailable


def render_login(db):
    st.title("📦 Mobil Depo ve Stok Takip")
    st.caption("Lütfen hesabınızla giriş yapın.")
    with st.form("login_form"):
        username = st.text_input("Kullanıcı adı")
        password = st.text_input("Parola", type="password")
        submitted = st.form_submit_button("Giriş yap", type="primary")
    if submitted:
        try:
            user = svc.authenticate(db, username, password)
        except DatabaseUnavailable as exc:
            st.error(f"📡 {exc}")
            return
        if user is None:
            st.error("Kullanıcı adı veya parola hatalı.")
            return
        st.session_state.clear()
        st.session_state["user"] = user
        st.rerun()


def render_setup(db):
    st.title("🛠️ İlk Kurulum")
    st.info(
        "Sistemde henüz kullanıcı yok. Aşağıdan ilk **Depo Sorumlusu** hesabını oluşturun. "
        "Diğer kullanıcıları (depo personeli) giriş yaptıktan sonra Yönetim ekranından ekleyebilirsiniz."
    )
    with st.form("setup_form"):
        full_name = st.text_input("Ad soyad")
        username = st.text_input("Kullanıcı adı", help="Küçük harf, rakam, nokta, tire, alt çizgi")
        password = st.text_input("Parola (en az 8 karakter)", type="password")
        password2 = st.text_input("Parola (tekrar)", type="password")
        demo = st.checkbox("Örnek (sentetik) depo, raf, ürün ve stok verisini yükle", value=True)
        submitted = st.form_submit_button("Kurulumu tamamla", type="primary")
    if submitted:
        if password != password2:
            st.error("Parolalar aynı değil.")
            return
        try:
            svc.initial_setup(db, username, full_name, password, load_demo=demo)
        except svc.ServiceError as exc:
            st.error(exc.message)
            return
        except DatabaseUnavailable as exc:
            st.error(f"📡 {exc}")
            return
        st.success("Kurulum tamamlandı. Şimdi giriş yapabilirsiniz.")
        st.rerun()
