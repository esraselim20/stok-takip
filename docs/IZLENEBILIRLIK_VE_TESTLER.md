# İzlenebilirlik: Senaryo → Sistem Davranışı → Kod → Test

Proje yönergesi (Bölüm 5): *gereksinim → senaryo → süreç → veri → arayüz → uygulama → test*.
Bu tablo, **uygulamada gerçekten ele alınan** kötü/alternatif durumları ve bunların kanıtını verir.
Raporunuzdaki senaryo tablosuna temel olarak kullanabilirsiniz; ancak "Ne tetikledi? Sistem neyi
biliyor? Kullanıcı ne görür? Hangi veri kaydedilir? Kim bilgilendirilir? Nasıl güvenli duruma döner?"
sorularını **kendi cümlelerinizle** yanıtlamanız gerekir.

## Kötü / alternatif durumlar

| # | Senaryo | Sistem davranışı | Kod | Test |
|---|---|---|---|---|
| S1 | Ürün kodu yanlış / ürün bulunamıyor | Ürün listesi boş gelir, "Ürün bulunamadı" uyarısı; kayıt yapılamaz | `search_products`, `_get_product` | T09, T21, UI duman testi |
| S2 | Çıkış miktarı stoktan büyük | İşlem reddedilir, mevcut miktar mesajda gösterilir; stok ve hareket değişmez | `stock_out`, `_decrease` (atomik UPDATE) | T03 |
| S3 | Aynı hareket yanlışlıkla iki kez gönderilir | Her form gösterimine benzersiz `request_id`; ikinci istek "zaten kaydedilmiş" bilgisiyle reddedilir | `_check_duplicate`, `UNIQUE(request_id)` | T04, T17 |
| S4 | İnternet kesilir / sunucu geç yanıt verir | İşlem ya tamamen kaydedilir ya hiç (transaction); kullanıcıya "tekrar gönderin, çift kayıt olmaz" denir; aynı `request_id` ile yeniden gönderim güvenlidir | `Database.transaction`, `common.run_action` | T04 (yeniden gönderim güvenliği); bağlantı kopması canlıda elle denenir |
| S5 | İki kullanıcı aynı anda son stoğa işlem yapar | Tek atomik `UPDATE ... WHERE quantity >= miktar`; yalnızca biri başarılı, diğeri "yetersiz stok" alır; DB `CHECK(quantity >= 0)` ikinci savunma | `_decrease` | T16 |
| S6 | Yanlış depo/raf seçilir | Personel yalnızca kendi depolarında işlem yapabilir (sunucu tarafı kontrol); çıkış/transferde "kontrol ettim" onayı; sonuç mesajında depo/raf adı gösterilir | `_require_warehouse_access` | T06, T11, UI duman testi |
| S7 | Fiziksel stok ≠ sistem stoku | Sorumlu sayım girer, fark hesaplanır, zorunlu gerekçeyle `SAYIM_DUZELTME` hareketi yazılır | `stock_count_adjust` | T14 |
| S8 | Transfer başlar ama hedef teslim almaz | Kaynaktan düşer, hedefe eklenmez; "Yolda" listesinde bekler; iptal edilirse kaynağa iade; çift teslim alma engellenir | `create_transfer`, `receive_transfer`, `cancel_transfer` | T10, T11, T12 |
| S9 | Yetkisiz kullanıcı stok düzeltmesi dener | İşlem reddedilir; deneme `audit_log`'a yazılır, sorumlu Yönetim → Güvenlik kayıtları'nda görür | `_require_manager`, `_run` | T05, T19, UI duman testi |
| S10 | Ölçü birimi yanlış kullanılır | Ürünün birimi dışında işlem yapılamaz; `adet/koli` için ondalık miktar reddedilir | `validate_quantity` | T07 |

**Ekibin kendi eklediği (≥ 6 gerekli) senaryolar için hazır örnekler** – uygulamada çalışıyor, raporda "ekibin türettiği senaryo" olarak
kendi analizinizle anlatabilirsiniz: geçersiz/negatif/ondalıklı miktar (T08) • aynı raflar arası transfer (T13) •
gerekçesiz sayım düzeltmesi (T14) • pasif yapılmış hesabın açık oturumla işlem yapması (T18) • başarısız giriş denemeleri (T18) •
aynı transferin iki kez teslim alınması (T10) • kritik stok seviyesi uyarısı (T21) • personelin başkasının işlem geçmişini görmeye çalışması (T20).

## Test senaryoları (otomatik) — `python -m pytest -v`

| Kod | Ne doğrular | Tür |
|---|---|---|
| T01 | Giriş stoğu artırır; hareket ve işlemi yapan kullanıcı kaydedilir | Normal |
| T02 | Çıkış stoğu azaltır | Normal |
| T03 | Stoktan fazla çıkış engellenir | Kötü durum |
| T04 | Aynı `request_id` ikinci kez gelirse tek kayıt oluşur | Çift işlem |
| T05 | Personel stok düzeltemez, deneme kaydedilir | Yetki |
| T06 | Yetkisiz depoda işlem engellenir | Yetki |
| T07 | Ölçü birimi uyuşmazlığı ve ondalık kuralı | Doğrulama |
| T08 | Geçersiz miktarlar (0, negatif, metin, 4 ondalık, NaN, aşırı büyük) | Doğrulama |
| T09 | Olmayan ürün/raf | Kötü durum |
| T10 | İki aşamalı transfer, çift teslim alma engeli | Normal + kötü |
| T11 | Hedef depoya yetkisi olmayan teslim alamaz | Yetki |
| T12 | Teslim alınmayan transferin iptali ve iade | Kötü durum |
| T13 | Transferde yetersiz stok / aynı konum | Doğrulama |
| T14 | Sayım düzeltmesi, gerekçe zorunluluğu, fark yoksa kayıt yok | Kötü durum |
| T15 | **Veri tutarlılığı:** her konumda Σ(hareket) = güncel stok | Tutarlılık |
| T16 | **Eşzamanlılık:** stok 10, 8 kişi 3'er çeker → tam 3 başarı | Eşzamanlılık |
| T17 | **Eşzamanlılık + çift gönderim:** aynı istek 5 kez aynı anda → 1 kayıt | Eşzamanlılık |
| T18 | Yanlış parola, pasif hesap, açık oturumda yetki kaybı | Güvenlik |
| T19 | Personel yönetim işlemlerini yapamaz | Yetki |
| T20 | Personel yalnızca kendi işlem geçmişini görür | Yetki |
| T21 | Türkçe karakter duyarsız arama, kritik stok listesi | Normal |
| T22 | Örnek veri yükleme, ikinci kurulumun engellenmesi | Normal |
| UI | Ekranların uçtan uca duman testi (giriş, giriş/çıkış, transfer, sayım, yönetim, personel akışı) | Arayüz |

Raporda **gerçekleşen sonuç** sütununu doldururken testi kendiniz çalıştırın; canlı sistemde de en az 8 senaryoyu elle deneyip ekran görüntüsüyle kaydedin.

## Gereksinim → veri → arayüz eşlemesi (özet)

| Gereksinim | Veri (tablo) | Arayüz | Kod |
|---|---|---|---|
| Kullanıcı girişi, 2 rol | `users`, `user_warehouses` | Giriş, Yönetim → Kullanıcılar | `authenticate`, `_fresh_actor` |
| Ürün kartı ve arama | `products` | Stok Sorgula, ürün seçici | `search_products` |
| Stok girişi / çıkışı | `stock`, `stock_movements` | Stok Girişi / Çıkışı | `stock_in`, `stock_out` |
| Depo/raf transferi | `transfers`, `stock_movements` | Transfer | `create_transfer`, `receive_transfer` |
| Güncel stok ve konum | `stock`, `locations`, `warehouses` | Stok Sorgula | `product_stock_detail` |
| Hareket geçmişi + kullanıcı | `stock_movements.user_id` | Hareket Geçmişi | `movement_history` |
| Kritik stok uyarısı | `products.min_stock` | Ana Sayfa, Yönetim | `critical_stock` |
| Sayım/düzeltme | `stock_movements` (SAYIM_DUZELTME) | Sayım / Düzeltme | `stock_count_adjust` |
| Güvenlik izleme | `audit_log` | Yönetim → Güvenlik kayıtları | `_log_audit` |
