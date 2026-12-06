# 📦 Mobil Depo ve Stok Takip Sistemi

CENG 409 – Sistem Analizi ve Tasarımı, 2026-2027 Dönem Projesi.
Mobil uyumlu web uygulaması: stok giriş/çıkış, depo/raf transferi, sayım düzeltme,
kritik stok uyarısı, rol bazlı yetkilendirme ve hareket geçmişi.

| | |
|---|---|
| **Canlı uygulama** | `BURAYA CANLI URL YAZIN` (örn. https://xxxx.streamlit.app) |
| **GitHub deposu** | `BURAYA DEPO ADRESİNİ YAZIN` |
| **Depo Sorumlusu test hesabı** | kullanıcı adı: `BURAYA` / parola: `BURAYA` |
| **Depo Personeli test hesabı** | kullanıcı adı: `BURAYA` / parola: `BURAYA` |

> Test hesapları yalnızca sentetik demo verisi içindir; başka yerlerde kullandığınız bir parolayı yazmayın.

## Kullanılan teknoloji

* **Arayüz + uygulama:** Python + [Streamlit](https://streamlit.io) (mobil uyumlu, tek sütun)
* **Veritabanı:** PostgreSQL (Supabase) – kalıcı; uygulama kapansa da veri korunur
* **Yayın:** GitHub → Streamlit Community Cloud
* **Test:** pytest (iş kuralları + arayüz duman testi)

## Özellikler

* Giriş, iki rol: **Depo Personeli** ve **Depo Sorumlusu**; personel yalnızca kendisine atanan depolarda çalışır
* Ürün kodu/adı/barkod ile arama (Türkçe karakter duyarsız)
* Stok girişi, stok çıkışı (eksi stok imkânsız)
* İki aşamalı transfer: *yolda → teslim alındı / iptal*
* Sayım ve stok düzeltme (yalnızca sorumlu, gerekçe zorunlu)
* Kritik stok uyarısı, hareket geçmişi (kim, ne zaman, ne yaptı), CSV indirme
* Güvenlik kaydı: başarısız girişler ve yetkisiz denemeler

## Kötü durumlara karşı alınan önlemler

Ayrıntılı tablo: [`docs/IZLENEBILIRLIK_VE_TESTLER.md`](docs/IZLENEBILIRLIK_VE_TESTLER.md)

Stoktan fazla çıkış • çift gönderim (benzersiz `request_id`) • aynı anda son stok için yarış
(atomik güncelleme) • bağlantı kopması (güvenli yeniden gönderim) • yanlış/yetkisiz depo •
ölçü birimi hatası • sayım farkı • teslim alınmayan transfer • yetkisiz stok düzeltme

## Kurulum ve çalıştırma

Adım adım rehber: [`docs/KURULUM_REHBERI.md`](docs/KURULUM_REHBERI.md)

Kısaca (bilgisayarda deneme – veritabanı kurmadan, yerel SQLite ile):

```bash
pip install -r requirements.txt
streamlit run app.py
```

Canlı sistem için `.streamlit/secrets.toml` (veya Streamlit Cloud *Secrets*) içine Supabase bağlantısı yazılır:

```toml
[database]
url = "postgresql://..."
```

Testler: `pip install pytest` ardından `python -m pytest -v`

## Güvenlik notları

* Bağlantı adresi/parolalar **GitHub'da yoktur**; yalnızca Streamlit Secrets'ta durur (`.gitignore` ile korunur).
* Tarayıcıya hiçbir veritabanı anahtarı gönderilmez; veritabanına yalnızca sunucu tarafı kod erişir.
* Tüm tablolarda Row Level Security açıktır (herkese açık API'den erişim kapalı).
* İsteğe bağlı en az yetkili veritabanı rolü: `sql/02_en_az_yetkili_rol_postgres.sql`.
* Parolalar tuzlu PBKDF2-SHA256 ile saklanır; yetki kontrolü sunucu tarafında, her işlemde yapılır.

## Klasör yapısı

```
app.py                    Ana uygulama, menü, oturum
core/db.py                Veritabanı bağlantısı (PostgreSQL / SQLite)
core/services.py          İş kuralları ve yetkilendirme (Streamlit'ten bağımsız)
core/auth.py              Parola özetleme
ui/                       Ekranlar (giriş, ana sayfa, giriş/çıkış, transfer, sayım, yönetim...)
sql/01_schema_postgres.sql  Veri modeli (Supabase'de çalıştırılır)
sql/02_en_az_yetkili_rol_postgres.sql  İsteğe bağlı en az yetkili rol
tests/                    Otomatik testler
docs/                     Kurulum rehberi, izlenebilirlik, geliştirme planı, AI log şablonu
```
