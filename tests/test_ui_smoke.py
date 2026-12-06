"""Arayüz duman testi.

Streamlit bu ortamda kurulu olmadığında bile ekran kodunu uçtan uca çalıştırabilmek için
SAHTE bir 'streamlit' modülü kullanılır: widget'lara betikle değer verilir, butonlara
'tıklanır', ekrandaki hata/başarı mesajları toplanır. Gerçek Streamlit varsa bile bu test
yalnızca ekran kodunun çökmeden ve doğru servis çağrılarıyla çalıştığını doğrular.
"""
import os
import runpy
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
APP = str(ROOT / "app.py")


class RerunSignal(BaseException):
    pass


class StopSignal(BaseException):
    pass


class SessionState(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name)

    def __setattr__(self, name, value):
        self[name] = value


class FakeStreamlit(types.ModuleType):
    """Gerçek Streamlit'in kullandığımız küçük bir alt kümesinin sahtesi."""

    def __init__(self):
        super().__init__("streamlit")
        self.session_state = SessionState()
        self.inputs, self.clicks, self.messages, self.seen = {}, set(), [], []

    # --- test kontrolü
    def begin_run(self):
        self.messages.clear()
        self.seen.clear()

    def _pick(self, key, label, default):
        if key in self.inputs:
            return self.inputs[key]
        if label in self.inputs:
            return self.inputs[label]
        if key and key in self.session_state:
            return self.session_state[key]
        return default

    def _msg(self, kind, text):
        self.messages.append((kind, str(text)))

    # --- kapsayıcılar (hepsi aynı nesne)
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    sidebar = property(lambda self: self)
    secrets = property(lambda self: {})

    def columns(self, n, **kw):
        return [self] * n

    def tabs(self, labels, **kw):
        return [self] * len(labels)

    def form(self, *a, **kw):
        return self

    def expander(self, *a, **kw):
        return self

    def container(self, *a, **kw):
        return self

    # --- akış
    def rerun(self):
        raise RerunSignal()

    def stop(self):
        raise StopSignal()

    def set_page_config(self, **kw):
        pass

    def cache_resource(self, fn=None, **kw):
        if fn is None:
            return lambda f: f
        cache = {}
        return lambda *a, **k: cache.setdefault("v", fn(*a, **k))

    # --- mesajlar
    def error(self, t, **kw): self._msg("error", t)
    def warning(self, t, **kw): self._msg("warning", t)
    def success(self, t, **kw): self._msg("success", t)
    def info(self, t, **kw): self._msg("info", t)
    def markdown(self, t, **kw): self.seen.append(str(t))
    def caption(self, t, **kw): self.seen.append(str(t))
    def title(self, t, **kw): self.seen.append(str(t))
    def subheader(self, t, **kw): self.seen.append(str(t))
    def metric(self, label, value, **kw): self.seen.append(f"{label}: {value}")
    def dataframe(self, df, **kw): self.seen.append(df)
    def download_button(self, *a, **kw): return False

    # --- girdiler
    def text_input(self, label, value="", key=None, **kw):
        return self._pick(key, label, value)

    def number_input(self, label, min_value=None, value=0.0, key=None, **kw):
        return self._pick(key, label, value)

    def checkbox(self, label, value=False, key=None, **kw):
        return self._pick(key, label, value)

    def multiselect(self, label, options, default=None, format_func=str, key=None, **kw):
        [format_func(o) for o in options]
        return self._pick(key, label, list(default or []))

    def date_input(self, label, value=None, key=None, **kw):
        return self._pick(key, label, value)

    def selectbox(self, label, options, index=0, format_func=str, key=None, **kw):
        options = list(options)
        [format_func(o) for o in options]
        value = self._pick(key, label, options[index] if options else None)
        if options and value not in options:
            value = options[index]
        if key:
            self.session_state[key] = value
        return value

    def radio(self, label, options, key=None, **kw):
        options = list(options)
        value = self._pick(key, label, options[0])
        if key:
            self.session_state[key] = value
        return value

    def button(self, label, key=None, on_click=None, args=(), **kw):
        clicked = (key in self.clicks) or (label in self.clicks)
        if clicked and on_click:
            on_click(*args)
        return clicked

    def form_submit_button(self, label, **kw):
        return label in self.clicks

    def __getattr__(self, name):          # bilinmeyen çağrıları sessizce yut
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: self


@pytest.fixture
def st_fake(tmp_path, monkeypatch):
    fake = FakeStreamlit()
    monkeypatch.setitem(sys.modules, "streamlit", fake)
    for name in [m for m in sys.modules if m == "ui" or m.startswith("ui.")]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'smoke.db'}")
    from core import auth
    monkeypatch.setattr(auth, "ITERATIONS", 1000)
    return fake


def run(st, **kw):
    """Betiği bir kez çalıştırır (rerun olursa Streamlit gibi yeniden çalıştırır)."""
    st.inputs = kw.get("inputs", {})
    st.clicks = set(kw.get("clicks", ()))
    if "page" in kw:
        st.session_state["page"] = kw["page"]
    for attempt in range(6):
        st.begin_run()
        try:
            runpy.run_path(APP, run_name="smoke")
            return "done"
        except RerunSignal:
            st.clicks = set()          # tıklama yalnızca ilk çalıştırmada geçerlidir
            continue
        except StopSignal:
            return "stop"
    raise AssertionError("Sonsuz rerun döngüsü")


def texts(st, kind):
    return " | ".join(t for k, t in st.messages if k == kind)


def test_arayuz_uctan_uca(st_fake):
    from core import services as svc
    from core.db import Database
    from ui import common as c  # sahte streamlit ile içe aktarılır

    st = st_fake

    # 1) İlk kurulum
    assert run(st) == "done"
    assert any("İlk Kurulum" in s for s in st.seen if isinstance(s, str))
    run(st, inputs={"Ad soyad": "Sema Sorumlu", "Kullanıcı adı": "sorumlu1",
                    "Parola (en az 8 karakter)": "parola1234", "Parola (tekrar)": "parola1234"},
        clicks={"Kurulumu tamamla"})
    db = Database(os.environ["DATABASE_URL"])
    assert not svc.needs_setup(db)

    # 2) Yanlış ve doğru giriş
    run(st, inputs={"Kullanıcı adı": "sorumlu1", "Parola": "yanlis"}, clicks={"Giriş yap"})
    assert "hatalı" in texts(st, "error")
    run(st, inputs={"Kullanıcı adı": "sorumlu1", "Parola": "parola1234"}, clicks={"Giriş yap"})
    assert st.session_state["user"]["username"] == "sorumlu1"

    # 3) Tüm sayfalar çökmeden açılıyor
    for page in [c.PAGE_HOME, c.PAGE_SEARCH, c.PAGE_IN, c.PAGE_OUT, c.PAGE_TRANSFER,
                 c.PAGE_HISTORY, c.PAGE_COUNT, c.PAGE_ADMIN]:
        assert run(st, page=page) == "done", page
        assert not texts(st, "error"), (page, texts(st, "error"))

    prod = {p["code"]: p["id"] for p in svc.list_products(db)}
    loc = {l["label"]: l["id"] for l in svc.list_locations(db)}
    a0101, hat01 = loc["Ana Depo / A-01-01"], loc["Üretim Hattı Deposu / HAT-01"]
    qty = lambda code, lid: svc.current_stock(db, None, prod[code], lid)  # noqa: E731
    before = qty("VID-001", a0101)

    # 4) Stok girişi
    run(st, page=c.PAGE_IN, inputs={"Ürün kodu veya adı": "VID-001", "Miktar": 5.0},
        clicks={"Girişi kaydet"})
    assert qty("VID-001", a0101) == before + 5
    run(st, page=c.PAGE_IN)
    assert "girişi yapıldı" not in texts(st, "error")

    # 5) Stok çıkışı: onaysız engellenir, onaylı yapılır, fazla miktar reddedilir
    out = {"Ürün kodu veya adı": "VID-001", "Miktar": 5.0}
    run(st, page=c.PAGE_OUT, inputs=out, clicks={"Çıkışı kaydet"})
    assert "onay kutusunu" in texts(st, "error") and qty("VID-001", a0101) == before + 5
    ok = out | {"Ürünü, miktarı ve rafı kontrol ettim": True}
    run(st, page=c.PAGE_OUT, inputs=ok, clicks={"Çıkışı kaydet"})
    assert qty("VID-001", a0101) == before
    run(st, page=c.PAGE_OUT, inputs=ok | {"Miktar": 99999.0}, clicks={"Çıkışı kaydet"})
    assert "Yetersiz stok" in texts(st, "error") and qty("VID-001", a0101) == before
    run(st, page=c.PAGE_OUT, inputs=ok | {"Ürün kodu veya adı": "yokboyleurun"})
    assert "bulunamadı" in texts(st, "warning")

    # 6) Transfer: başlat -> yolda -> teslim al
    tr = {"Ürün kodu veya adı": "VID-001", "Miktar": 10.0, "Hedef depo / raf": hat01,
          "Ürünü, miktarı, kaynak ve hedef rafı kontrol ettim": True}
    run(st, page=c.PAGE_TRANSFER, inputs=tr, clicks={"Transferi başlat"})
    assert qty("VID-001", a0101) == before - 10 and qty("VID-001", hat01) == 300
    pending = svc.pending_transfers(db, st.session_state["user"])
    assert len(pending) == 1
    run(st, page=c.PAGE_TRANSFER, clicks={f"recv_{pending[0]['id']}"})
    assert qty("VID-001", hat01) == 310 and not svc.pending_transfers(db, st.session_state["user"])

    # 7) Sayım düzeltme (sorumlu)
    cnt = {"Ürün kodu veya adı": "RUL-010", "Sayılan (fiziksel) miktar (adet)": 20.0,
           "Fark gerekçesi (zorunlu)": "raf sayımı"}
    run(st, page=c.PAGE_COUNT, inputs=cnt, clicks={"Düzeltmeyi uygula"})
    assert qty("RUL-010", a0101) == 20

    # 8) Yönetim: kullanıcı ve ürün ekleme
    wh = {w["name"]: w["id"] for w in svc.accessible_warehouses(db, st.session_state["user"])}
    run(st, page=c.PAGE_ADMIN,
        inputs={"Ad soyad": "Ali Personel", "Kullanıcı adı": "ali",
                "Parola (en az 8 karakter)": "parola1234",
                "Çalışabileceği depolar (personel için)": [wh["Ana Depo"]]},
        clicks={"Kullanıcıyı oluştur"})
    assert svc.authenticate(db, "ali", "parola1234")
    run(st, page=c.PAGE_ADMIN, inputs={"Ürün kodu": "TST-001", "Ürün adı": "Test ürünü"},
        clicks={"Ürünü ekle"})
    assert svc.search_products(db, "TST-001")
    run(st, page=c.PAGE_HISTORY)
    assert not texts(st, "error")

    # 9) Personel olarak giriş: yönetim menüsü yok, sayım denemesi reddedilir ve kaydedilir
    run(st, clicks={"Çıkış yap"})
    run(st, inputs={"Kullanıcı adı": "ali", "Parola": "parola1234"}, clicks={"Giriş yap"})
    assert st.session_state["user"]["role"] == "personel"
    for page in [c.PAGE_HOME, c.PAGE_SEARCH, c.PAGE_IN, c.PAGE_OUT, c.PAGE_TRANSFER,
                 c.PAGE_HISTORY, c.PAGE_COUNT]:
        assert run(st, page=page) == "done", page
        assert not texts(st, "error"), (page, texts(st, "error"))
    run(st, page=c.PAGE_COUNT, inputs={"Ürün kodu veya adı": "VID-001",
                                       "Fark gerekçesi (zorunlu)": "deneme",
                                       "Sayılan (fiziksel) miktar (adet)": 1.0},
        clicks={"Düzeltmeyi uygula"})
    assert "yalnızca Depo Sorumlusu" in texts(st, "error")
    mgr = svc.authenticate(db, "sorumlu1", "parola1234")
    assert any(e["action"] == "YETKISIZ_ISLEM" for e in svc.audit_entries(db, mgr))
