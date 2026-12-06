"""Mobil Depo ve Stok Takip Sistemi - ana uygulama (Streamlit).

Çalıştırma:  streamlit run app.py
"""
import streamlit as st

st.set_page_config(page_title="Mobil Depo ve Stok Takip", page_icon="📦", layout="centered")

from core import services as svc  # noqa: E402
from core.db import DatabaseUnavailable, get_database  # noqa: E402
from ui import admin, common, count, history, home, login, search, stock_forms, transfer  # noqa: E402

# Telefonda butonlar parmakla rahat basılabilsin
st.markdown(
    "<style>div.stButton > button, div.stFormSubmitButton > button {min-height: 2.8rem;}</style>",
    unsafe_allow_html=True,
)


@st.cache_resource
def get_db():
    return get_database()


def pages_for(user):
    pages = {
        common.PAGE_HOME: home.render,
        common.PAGE_SEARCH: search.render,
        common.PAGE_IN: stock_forms.render_in,
        common.PAGE_OUT: stock_forms.render_out,
        common.PAGE_TRANSFER: transfer.render,
        common.PAGE_HISTORY: history.render,
        common.PAGE_COUNT: count.render,
    }
    if user["role"] == svc.ROLE_MANAGER:
        pages[common.PAGE_ADMIN] = admin.render
    return pages


def show_setup_help():
    st.error("Veritabanına bağlanıldı ama tablolar henüz oluşturulmamış.")
    st.markdown(
        "**Yapılacaklar:** Supabase panelinde *SQL Editor* açın, depodaki "
        "`sql/01_schema_postgres.sql` dosyasının tamamını yapıştırıp **Run** deyin. "
        "Sonra bu sayfayı yenileyin."
    )


def sidebar(db, user, pages):
    st.sidebar.markdown(f"**{user['full_name']}**  \n{svc.ROLE_LABELS[user['role']]}")
    if db.is_local:
        st.sidebar.warning("Yerel deneme veritabanı kullanılıyor (canlıda kalıcı değildir).")
    warehouses = svc.accessible_warehouses(db, user)
    if warehouses:
        names = {w["id"]: w["name"] for w in warehouses}
        st.sidebar.selectbox("Çalışılan depo", list(names), format_func=lambda i: names[i],
                             key="active_wh")
    else:
        st.sidebar.error("Size atanmış depo yok. Depo Sorumlusu'na başvurun.")
    labels = list(pages)
    if st.session_state.get("page") not in labels:
        st.session_state["page"] = labels[0]
    st.sidebar.radio("Menü", labels, key="page")
    if st.sidebar.button("Çıkış yap"):
        st.session_state.clear()
        st.rerun()


def main():
    user = st.session_state.get("user")

    # Giriş yapılmamışsa: bağlantı + tablo + ilk kurulum kontrolleri, sonra giriş ekranı.
    # (Giriş yapıldıktan sonra her tıklamada tekrarlanmaz; canlıda gereksiz yavaşlık yaratırdı.)
    if user is None:
        try:
            db = get_db()
            ready = db.schema_ready()
        except DatabaseUnavailable as exc:
            st.error(f"📡 {exc}")
            if exc.detail:  # geçici: bağlantı kurulumu sırasında hata ayıklama için
                st.code(exc.detail)
            st.button("Tekrar dene")
            st.stop()
        if not ready:
            show_setup_help()
            st.stop()
        try:
            if svc.needs_setup(db):
                login.render_setup(db)
            else:
                login.render_login(db)
        except DatabaseUnavailable as exc:
            st.error(f"📡 {exc}")
        return

    db = get_db()
    pages = pages_for(user)
    try:
        sidebar(db, user, pages)
        common.show_flash()
        pages[st.session_state["page"]](db, user)
    except DatabaseUnavailable as exc:
        st.error(f"📡 {exc} Birkaç saniye sonra sayfayı yenileyin.")
    except svc.PermissionDenied as exc:
        # Hesap pasif yapılmış ya da silinmiş olabilir: oturumu kapat.
        st.session_state.clear()
        st.error("⛔ " + exc.message)
        st.button("Giriş ekranına dön")


main()
