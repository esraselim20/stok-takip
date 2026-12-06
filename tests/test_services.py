"""Otomatik testler. Çalıştırma:  python -m pytest -v
Her testin başındaki T-kodu, raporunuzdaki test senaryosu tablosuyla eşleşir."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest

from core import services as svc
from conftest import count_rows, rid, stock_of


def put_stock(w, code="VID-001", loc="A-01", qty=10):
    svc.stock_in(w.db, w.manager, rid(), w.prod[code], w.loc[loc], qty,
                 "adet" if code == "VID-001" else "lt")


# ------------------------------------------------------------ normal akış
def test_T01_stok_girisi_stogu_artirir_ve_kullaniciyi_kaydeder(world):
    """Normal durum: giriş yapılır, stok artar, hareket + işlemi yapan kullanıcı kaydedilir."""
    r = svc.stock_in(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                     25, "adet", "ilk giriş")
    assert r["balance"] == 25
    assert stock_of(world, "VID-001", "A-01") == 25
    hist = svc.movement_history(world.db, world.manager)
    assert len(hist) == 1
    assert hist[0]["username"] == "ali" and hist[0]["movement_type"] == "GIRIS"
    assert Decimal(str(hist[0]["delta"])) == 25


def test_T02_stok_cikisi_stogu_azaltir(world):
    put_stock(world, qty=10)
    r = svc.stock_out(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                      4, "adet")
    assert r["balance"] == 6
    assert stock_of(world, "VID-001", "A-01") == 6


# ------------------------------------------------------------ kötü durumlar
def test_T03_cikis_miktari_stoktan_buyukse_engellenir(world):
    """Kötü durum: stoktan fazla çıkış. İşlem reddedilir, stok ve hareket değişmez."""
    put_stock(world, qty=10)
    before = count_rows(world.db, "stock_movements")
    with pytest.raises(svc.InsufficientStock):
        svc.stock_out(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                      11, "adet")
    assert stock_of(world, "VID-001", "A-01") == 10
    assert count_rows(world.db, "stock_movements") == before


def test_T04_ayni_islem_iki_kez_gonderilirse_tek_kayit_olusur(world):
    """Kötü durum: çift gönderim (aynı request_id)."""
    same = rid()
    svc.stock_in(world.db, world.ali, same, world.prod["VID-001"], world.loc["A-01"], 5, "adet")
    with pytest.raises(svc.DuplicateRequest):
        svc.stock_in(world.db, world.ali, same, world.prod["VID-001"], world.loc["A-01"], 5, "adet")
    assert stock_of(world, "VID-001", "A-01") == 5
    assert count_rows(world.db, "stock_movements") == 1


def test_T05_personel_stok_duzeltmesi_yapamaz_ve_deneme_kaydedilir(world):
    """Kötü durum: yetkisiz kullanıcı sayım/düzeltme dener."""
    put_stock(world, qty=10)
    with pytest.raises(svc.PermissionDenied):
        svc.stock_count_adjust(world.db, world.ali, rid(), world.prod["VID-001"],
                               world.loc["A-01"], 99, "deneme")
    assert stock_of(world, "VID-001", "A-01") == 10
    log = svc.audit_entries(world.db, world.manager)
    assert any(e["action"] == "YETKISIZ_ISLEM" and e["username"] == "ali" for e in log)


def test_T06_personel_yetkisiz_depoda_islem_yapamaz(world):
    """Kötü durum: yanlış/yetkisiz depo seçimi."""
    with pytest.raises(svc.PermissionDenied):
        svc.stock_in(world.db, world.veli, rid(), world.prod["VID-001"], world.loc["H-01"],
                     5, "adet")
    assert stock_of(world, "VID-001", "H-01") == 0


def test_T07_olcu_birimi_ve_ondalik_kontrolu(world):
    """Kötü durum: ölçü birimi yanlış / adet ürüne ondalık miktar."""
    with pytest.raises(svc.ValidationError):  # ürün 'adet', kullanıcı 'koli' seçti
        svc.stock_in(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                     1, "koli")
    with pytest.raises(svc.ValidationError):  # adet için 2.5 olamaz
        svc.stock_in(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                     2.5, "adet")
    r = svc.stock_in(world.db, world.ali, rid(), world.prod["YAG-001"], world.loc["A-01"],
                     2.5, "lt")  # litrede ondalık serbest
    assert r["balance"] == Decimal("2.5")


@pytest.mark.parametrize("bad", [0, -3, "abc", "", "1.2345", float("nan"), 10**9])
def test_T08_gecersiz_miktarlar_reddedilir(world, bad):
    with pytest.raises(svc.ValidationError):
        svc.stock_in(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                     bad, "adet")
    assert count_rows(world.db, "stock_movements") == 0


def test_T09_olmayan_urun_veya_raf_bulunamaz(world):
    with pytest.raises(svc.NotFound):
        svc.stock_in(world.db, world.ali, rid(), 99999, world.loc["A-01"], 1, "adet")
    with pytest.raises(svc.NotFound):
        svc.stock_in(world.db, world.ali, rid(), world.prod["VID-001"], 99999, 1, "adet")


# ------------------------------------------------------------ transfer
def test_T10_transfer_iki_asamali_calisir(world):
    """Transfer: kaynaktan düşer, hedefe ancak teslim alınınca eklenir; çift teslim engellenir."""
    put_stock(world, qty=10)
    t = svc.create_transfer(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                            world.loc["H-01"], 4, "adet")
    assert stock_of(world, "VID-001", "A-01") == 6
    assert stock_of(world, "VID-001", "H-01") == 0          # henüz yolda
    pend = svc.pending_transfers(world.db, world.ali)
    assert len(pend) == 1 and pend[0]["id"] == t["transfer_id"]
    svc.receive_transfer(world.db, world.ali, t["transfer_id"])
    assert stock_of(world, "VID-001", "H-01") == 4
    with pytest.raises(svc.ConflictError):                   # ikinci teslim alma
        svc.receive_transfer(world.db, world.ali, t["transfer_id"])
    assert stock_of(world, "VID-001", "H-01") == 4
    assert svc.pending_transfers(world.db, world.ali) == []


def test_T11_hedef_depoya_yetkisi_olmayan_teslim_alamaz(world):
    put_stock(world, qty=10)
    t = svc.create_transfer(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                            world.loc["H-01"], 4, "adet")
    with pytest.raises(svc.PermissionDenied):                # veli yalnızca Ana Depo
        svc.receive_transfer(world.db, world.veli, t["transfer_id"])
    assert stock_of(world, "VID-001", "H-01") == 0


def test_T12_teslim_alinmayan_transfer_iptal_edilince_stok_iade_olur(world):
    """Kötü durum: transfer başlatıldı ama hedef teslim almadı."""
    put_stock(world, qty=10)
    t = svc.create_transfer(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                            world.loc["H-01"], 4, "adet")
    with pytest.raises(svc.ValidationError):                 # gerekçesiz iptal
        svc.cancel_transfer(world.db, world.ali, t["transfer_id"], "")
    with pytest.raises(svc.PermissionDenied):                # başkasının transferi
        svc.cancel_transfer(world.db, world.veli, t["transfer_id"], "yanlış")
    svc.cancel_transfer(world.db, world.manager, t["transfer_id"], "hedef depo teslim almadı")
    assert stock_of(world, "VID-001", "A-01") == 10
    with pytest.raises(svc.ConflictError):
        svc.receive_transfer(world.db, world.ali, t["transfer_id"])


def test_T13_transferde_stok_yetersizse_engellenir_ve_ayni_konum_olmaz(world):
    put_stock(world, qty=3)
    with pytest.raises(svc.InsufficientStock):
        svc.create_transfer(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                            world.loc["H-01"], 5, "adet")
    with pytest.raises(svc.ValidationError):
        svc.create_transfer(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                            world.loc["A-01"], 1, "adet")
    assert stock_of(world, "VID-001", "A-01") == 3
    assert count_rows(world.db, "transfers") == 0


# ------------------------------------------------------------ sayım
def test_T14_sayim_duzeltmesi_farki_kaydeder(world):
    """Kötü durum: fiziksel stok ile sistem stoku uyuşmuyor."""
    put_stock(world, qty=10)
    r = svc.stock_count_adjust(world.db, world.manager, rid(), world.prod["VID-001"],
                               world.loc["A-01"], 7, "raf sayımında 3 adet eksik çıktı")
    assert r["changed"] and r["diff"] == -3
    assert stock_of(world, "VID-001", "A-01") == 7
    hist = svc.movement_history(world.db, world.manager, movement_type="SAYIM_DUZELTME")
    assert len(hist) == 1 and "raf sayımında" in hist[0]["note"]
    with pytest.raises(svc.ValidationError):                 # gerekçesiz düzeltme
        svc.stock_count_adjust(world.db, world.manager, rid(), world.prod["VID-001"],
                               world.loc["A-01"], 5, "")
    r2 = svc.stock_count_adjust(world.db, world.manager, rid(), world.prod["VID-001"],
                                world.loc["A-01"], 7, "tekrar sayım")
    assert r2["changed"] is False                            # fark yok -> kayıt yok


# ------------------------------------------------------------ tutarlılık / eşzamanlılık
def test_T15_hareket_defteri_ile_guncel_stok_tutarlidir(world):
    """Veri bütünlüğü: her konumda sum(delta) == güncel stok."""
    put_stock(world, qty=20)
    svc.stock_out(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"], 5, "adet")
    t = svc.create_transfer(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                            world.loc["H-01"], 6, "adet")
    svc.receive_transfer(world.db, world.ali, t["transfer_id"])
    t2 = svc.create_transfer(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                             world.loc["H-01"], 2, "adet")
    svc.cancel_transfer(world.db, world.ali, t2["transfer_id"], "vazgeçildi")
    svc.stock_count_adjust(world.db, world.manager, rid(), world.prod["VID-001"],
                           world.loc["H-01"], 5, "sayım")
    with world.db.transaction(readonly=True) as tx:
        sums = tx.all("SELECT product_id, location_id, SUM(delta) AS s FROM stock_movements "
                      "GROUP BY product_id, location_id")
        stocks = {(r["product_id"], r["location_id"]): r["quantity"]
                  for r in tx.all("SELECT * FROM stock")}
    assert sums
    for row in sums:
        key = (row["product_id"], row["location_id"])
        assert abs(float(row["s"]) - float(stocks[key])) < 1e-9


def test_T16_ayni_anda_son_stok_icin_yarisan_cikislar(world):
    """Eşzamanlılık: stok 10, 8 kişi aynı anda 3'er adet çekmeye çalışır -> tam 3 başarı."""
    put_stock(world, qty=10)

    def attempt(_):
        try:
            svc.stock_out(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                          3, "adet")
            return "ok"
        except svc.InsufficientStock:
            return "yetersiz"

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(8)))
    assert results.count("ok") == 3
    assert stock_of(world, "VID-001", "A-01") == 1


def test_T17_ayni_istek_ayni_anda_5_kez_gonderilirse_tek_kayit_olur(world):
    """Eşzamanlılık + çift gönderim: aynı request_id ile 5 eş zamanlı istek."""
    same = rid()

    def attempt(_):
        try:
            svc.stock_in(world.db, world.ali, same, world.prod["VID-001"], world.loc["A-01"],
                         7, "adet")
            return "ok"
        except svc.DuplicateRequest:
            return "tekrar"

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(attempt, range(5)))
    assert results.count("ok") == 1
    assert stock_of(world, "VID-001", "A-01") == 7


# ------------------------------------------------------------ giriş, roller, sorgular
def test_T18_yanlis_parola_pasif_hesap_ve_rol_degisikligi(world):
    assert svc.authenticate(world.db, "ali", "yanlis-parola") is None
    assert svc.authenticate(world.db, "olmayan", "parola1234") is None
    log = svc.audit_entries(world.db, world.manager)
    assert sum(1 for e in log if e["action"] == "GIRIS_BASARISIZ") == 2

    svc.set_user_active(world.db, world.manager, world.ali["id"], False)
    assert svc.authenticate(world.db, "ali", "parola1234") is None      # artık giremez
    with pytest.raises(svc.PermissionDenied):                            # açık oturum da işlem yapamaz
        svc.stock_in(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"],
                     1, "adet")


def test_T19_personel_yonetim_islemlerini_yapamaz(world):
    with pytest.raises(svc.PermissionDenied):
        svc.create_product(world.db, world.ali, "X-1", "Deneme", "adet", 1)
    with pytest.raises(svc.PermissionDenied):
        svc.create_user(world.db, world.ali, "hacker", "H", "sorumlu", "parola1234")
    with pytest.raises(svc.PermissionDenied):
        svc.audit_entries(world.db, world.ali)


def test_T20_gecmis_gorunurlugu_personel_yalniz_kendi_islemlerini_gorur(world):
    svc.stock_in(world.db, world.ali, rid(), world.prod["VID-001"], world.loc["A-01"], 5, "adet")
    svc.stock_in(world.db, world.veli, rid(), world.prod["VID-001"], world.loc["A-02"], 3, "adet")
    assert {h["username"] for h in svc.movement_history(world.db, world.ali)} == {"ali"}
    assert {h["username"] for h in svc.movement_history(world.db, world.manager)} == {"ali", "veli"}
    only_veli = svc.movement_history(world.db, world.manager, user_id=world.veli["id"])
    assert {h["username"] for h in only_veli} == {"veli"}


def test_T21_arama_turkce_karakter_duyarsiz_ve_kritik_stok_listesi(world):
    assert [p["code"] for p in svc.search_products(world.db, "CIVATA")] == ["VID-001"]
    assert [p["code"] for p in svc.search_products(world.db, "cıvata")] == ["VID-001"]
    assert [p["code"] for p in svc.search_products(world.db, "vid-0")] == ["VID-001"]
    assert svc.search_products(world.db, "yokboyleurun") == []
    put_stock(world, qty=10)                                  # eşik = 10 -> kritik
    codes = {c["code"] for c in svc.critical_stock(world.db)}
    assert "VID-001" in codes
    put_stock(world, qty=5)                                   # 15 > 10 -> kritik değil
    assert "VID-001" not in {c["code"] for c in svc.critical_stock(world.db)}


def test_T22_ornek_veri_yuklenir_ve_kritik_urunler_gorunur(db):
    svc.initial_setup(db, "yonetici", "Yönetici", "parola1234", load_demo=True)
    assert not svc.needs_setup(db)
    manager = svc.authenticate(db, "yonetici", "parola1234")
    assert len(svc.list_products(db)) == 12
    crit = {c["code"] for c in svc.critical_stock(db)}
    assert {"RUL-010", "BOY-005"} <= crit
    with pytest.raises(svc.ServiceError):                     # ikinci kurulum engellenir
        svc.initial_setup(db, "baska", "Baska", "parola1234")
    assert svc.accessible_warehouses(db, manager)
