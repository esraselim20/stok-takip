# Geliştirme Planı ve Sizin Yapacaklarınız

## Yönergedeki 6 adım ile eşleme (Bölüm 7.4)

| Adım | Hedef | Bu projede | Kontrol |
|---|---|---|---|
| 1 İskelet | Canlı URL açılıyor | `app.py`, Streamlit Cloud dağıtımı | URL açılıyor, giriş ekranı geliyor |
| 2 Veri | Veriler kalıcı DB'den okunuyor | `sql/01_schema_postgres.sql`, Supabase | Ürün/stok listesi görünüyor |
| 3 İşlem | Giriş/çıkış uçtan uca | `stock_in`, `stock_out`, Transfer | İşlem sonrası sayfa yenilenince veri duruyor |
| 4 Rol | İki rolün erişim farkı | `users.role`, `user_warehouses` | Personel Yönetim'i görmüyor, düzeltme yapamıyor |
| 5 İstisna | ≥ 4 kötü durum | 10 senaryo (bkz. izlenebilirlik) | Canlıda gösterilebiliyor |
| 6 Doğrulama | Mobil test, test senaryoları, README | `tests/`, README | Telefonda denendi, tablo dolduruldu |

## Kodu sizin anlamanız (sunumda sorulacak)

Hoca "bu veri nereden geliyor / bu durumda sistem neden böyle davranıyor / anahtar nerede?" diye soracak.
Şu 6 cümleyi kendi sözcüklerinizle anlatabilir olun:

1. **Stok neden eksiye düşmez?** Düşüm tek bir `UPDATE ... WHERE quantity >= miktar` ile yapılır; ayrıca veritabanında `CHECK (quantity >= 0)` vardır.
2. **Çift kayıt neden olmaz?** Her form gösteriminde benzersiz `request_id` üretilir; veritabanında `UNIQUE`'tir. Başarılı olana kadar aynı kalır, bu yüzden bağlantı koptuğunda yeniden göndermek güvenlidir.
3. **Yetki nerede kontrol ediliyor?** Ekranda değil `core/services.py`'de, her işlemde rol veritabanından yeniden okunarak.
4. **Transfer neden iki aşamalı?** Hedef teslim almazsa ürün "kaybolmasın"; yolda görünür ve iptal edilince kaynağa döner.
5. **Gizli bilgi nerede?** Yalnızca Streamlit Secrets'ta; GitHub'da ve tarayıcıda yok. Tabloda RLS açık, herkese açık API kapalı.
6. **Veri bütünlüğü nasıl kanıtlanıyor?** Her stok değişimi `stock_movements`'a +/- yazılır; T15 testi her konumda toplam hareketin güncel stoğa eşit olduğunu doğrular.

## Geriye kalan işler (birlikte yapacağız)

- [ ] Supabase + GitHub + Streamlit Cloud kurulumu ve canlı URL (bkz. KURULUM_REHBERI)
- [ ] Telefonda gerçek test; bulunan hataları ayrı commitlerle düzeltme
- [ ] **Analiz çıktıları** (rapor için, kodla aynı mantıkta olmalı): problem/paydaş/gereksinim, iş akış diyagramı, süreç akış (kulvarlı) diyagramı, bağlam + Seviye-0 + Seviye-1 DFD, veri modeli (ER), UX/UI ekranları
- [ ] Raporda: senaryo tablosu (≥ 10), test tablosu (≥ 8, beklenen/gerçekleşen), AI Development Log (≥ 5 etkileşim)
- [ ] Sunum: asansör konuşması + canlı demo provası (her ekip üyesi akışı anlatabilmeli)

## İsteğe bağlı geliştirmeler (çekirdek bittikten sonra)

* Kamerayla barkod okutma (ürün tablosunda `barcode` alanı hazır; arama barkodla da çalışır)
* Yavaş hissedilirse bağlantı havuzu (her işlem şu an kısa ömürlü yeni bağlantı açar)
* Kritik stok için e-posta/bildirim
