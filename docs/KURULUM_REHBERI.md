# Kurulum ve Yayınlama Rehberi (adım adım)

Toplam süre: yaklaşık 45–60 dakika. Hiçbir adımda kod yazmanız gerekmez.

## 0) Hesaplar (üçü de ücretsiz)

1. **GitHub**: https://github.com
2. **Supabase**: https://supabase.com (GitHub ile giriş yapabilirsiniz)
3. **Streamlit Community Cloud**: https://share.streamlit.io (GitHub ile giriş)

## 1) Kodu GitHub'a yükleyin

1. GitHub'da **New repository** → ad: `stok-takip` → *Public* (hoca erişebilsin) → Create.
2. Proje klasörünü bilgisayarınıza açın (zip'ten çıkarın).
3. Depo sayfasında **Add file → Upload files** ile dosyaları **parça parça** yükleyin; her parça için
   altta commit mesajını yazıp *Commit changes* deyin. Önerilen sıra (≥ 5 anlamlı commit):

| # | Yüklenecekler | Commit mesajı |
|---|---|---|
| 1 | `README.md`, `.gitignore`, `requirements.txt`, `.streamlit/secrets.toml.example` | `Proje iskeleti: README, bağımlılıklar, gizli bilgi koruması` |
| 2 | `sql/` klasörü | `Veri modeli: PostgreSQL şeması ve RLS` |
| 3 | `core/` klasörü + `tests/` klasörü | `İş kuralları: stok giriş/çıkış/transfer/sayım ve testler` |
| 4 | `ui/` klasörü + `app.py` | `Arayüz: giriş, roller, stok ekranları ve yönetim` |
| 5 | `docs/` klasörü | `Dokümantasyon: kurulum rehberi, izlenebilirlik, test tablosu` |

> **Önemli:** `.streamlit/secrets.toml` adlı gerçek bir dosya oluşturursanız **asla yüklemeyin**.
> `.gitignore` bunu engeller ama web arayüzünden yüklerken kendiniz de dikkat edin.
> Sonraki düzeltmeleri de ayrı commitlerle yapın (ör. `Düzeltme: ...`); bu, geliştirme sürecini gösterir.

## 2) Supabase veritabanı

1. Supabase → **New project** → ad: `stok-takip`, **Database password**: yalnızca **harf ve rakamdan**
   oluşan güçlü bir parola (özel karakter kullanmayın; bağlantı adresini bozabilir). Parolayı bir yere kaydedin.
   Bölge: size yakın (ör. Frankfurt). Projenin hazır olmasını bekleyin.
2. Sol menü **SQL Editor → New query**. `sql/01_schema_postgres.sql` dosyasının **tamamını** yapıştırın → **Run**.
   "Success" görmelisiniz. (Sol menü *Table Editor*'de 9 tablo görünür.)
3. *(Önerilir)* `sql/02_en_az_yetkili_rol_postgres.sql` dosyasını açın, `BURAYA_GUCLU_PAROLA_YAZIN` yerine
   yeni bir parola yazıp aynı şekilde çalıştırın. Bu, uygulamaya tam yetkili hesap yerine kısıtlı bir hesap verir.
4. Üstteki **Connect** düğmesi → **Session pooler** → URI'yi kopyalayın. Şuna benzer:
   `postgresql://postgres.PROJEREF:[YOUR-PASSWORD]@aws-0-bolge.pooler.supabase.com:5432/postgres`
   * `[YOUR-PASSWORD]` yerine veritabanı parolanızı yazın.
   * 3. adımı yaptıysanız kullanıcı adını `postgres.PROJEREF` yerine `stok_app.PROJEREF`, parolayı da
     `stok_app` için belirlediğinizle değiştirin.
   * **Direct connection** değil **Session pooler** kullanın (Streamlit Cloud IPv4 kullanır; doğrudan bağlantı IPv6'dır).

## 3) (İsteğe bağlı) Bilgisayarınızda deneme

Python kuruluysa proje klasöründe: `pip install -r requirements.txt` sonra `streamlit run app.py`.
Secrets tanımlamazsanız uygulama kendiliğinden yerel `yerel_deneme.db` (SQLite) ile açılır; bu, canlıda kalıcı değildir.

## 4) Streamlit Community Cloud'a yayınlayın

1. https://share.streamlit.io → **Create app** (veya *New app*) → GitHub deponuzu seçin.
2. Branch: `main`, Main file path: `app.py`.
3. **Advanced settings → Secrets** kutusuna şunu yapıştırın (kendi adresinizle):

```toml
[database]
url = "postgresql://postgres.PROJEREF:PAROLANIZ@aws-0-bolge.pooler.supabase.com:5432/postgres"
```

4. Python sürümü olarak 3.12 veya 3.13 seçin → **Deploy**. İlk kurulum birkaç dakika sürer.
5. Açılan adres sizin **canlı URL**'nizdir; README'ye yazın.

## 5) İlk kullanım

1. Uygulama açılınca **İlk Kurulum** ekranı gelir: Depo Sorumlusu hesabınızı oluşturun,
   "Örnek veriyi yükle" kutusu işaretli kalsın.
2. Giriş yapın → **⚙️ Yönetim → Kullanıcılar → Yeni kullanıcı ekle** ile bir **Depo Personeli** hesabı açın
   ve çalışabileceği depoları seçin. Öğretim elemanı için test hesaplarını (iki rol) README'ye yazın.
3. Telefonunuzdan canlı adresi açıp deneyin.

## Sorun giderme

| Belirti | Çözüm |
|---|---|
| "Tablolar henüz oluşturulmamış" | 2. adımdaki SQL'i çalıştırmadınız ya da yanlış projeye bağlısınız. |
| "Veritabanına bağlanılamadı" | Secrets'taki adresi kontrol edin: *Session pooler*, parola doğru, parolada özel karakter yok. |
| Uygulama hata verip açılmıyor | Streamlit Cloud'da **Manage app → Logs** bölümündeki hatayı bana (veya yapay zekâya) yapıştırın. |
| Değişiklik canlıya yansımadı | GitHub'a commit edilince otomatik yenilenir; olmazsa **Manage app → Reboot**. |
| Uzun süre kullanılmadı, uygulama uyuyor | Ücretsiz planlarda normaldir; **sunumdan önce açıp** giriş yaparak test edin. Supabase ücretsiz projeleri de uzun süre kullanılmazsa duraklatılabilir; panelden *Restore/Resume* edin. |

> Ücretsiz plan kotaları zamanla değişebilir; dönem içindeki güncel koşulları kontrol etmek sizin sorumluluğunuzdadır (proje yönergesi, Bölüm 8).

## Sunum günü kontrolü (projedeki liste)

- [ ] Canlı URL telefonda ve başka bir tarayıcıda açılıyor
- [ ] İki test hesabı giriş yapabiliyor; personel "Yönetim" menüsünü görmüyor
- [ ] Giriş, çıkış, transfer (başlat + teslim al) çalışıyor; sayfa yenilenince veriler duruyor
- [ ] Stoktan fazla çıkış, çift gönderim, yetkisiz düzeltme, yanlış depo senaryoları gösterilebiliyor
- [ ] GitHub'da ≥ 5 commit, README'de canlı link ve test hesabı var, gizli anahtar yok
