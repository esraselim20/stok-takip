# AI Development Log (şablon)

Yönerge: en az 5 önemli etkileşim; her biri için araç/amaç, istem özeti, AI çıktısı,
ekibin kabul/değiştirme/reddetme kararı ve **nasıl doğrulandığı**. "AI böyle önerdi" gerekçe değildir.

> ⚠️ Aşağıdaki 1. kayıt, bu projenin başlangıcında gerçekten yapılan etkileşimin **taslağıdır**.
> "Kabul / değiştirme / reddetme" ve "doğrulama" alanlarını **ekip olarak kendiniz** doldurun; yapmadığınız bir şeyi yazmayın.

| # | AI aracı ve amaç | İstem (özet) | AI'nın önerdiği çıktı | Ekibin kararı (kabul / değiştirme / ret) | Nasıl doğrulandı |
|---|---|---|---|---|---|
| 1 | Claude – proje belgesinden mimari ve kod iskeleti | Dönem projesi belgesini (B yolu: Python/Streamlit) verip "birlikte uygulamayı geliştirelim" dedim | Streamlit + Supabase mimarisi; tablo yapısı; iş kuralları; testler; kurulum rehberi | *(doldurun)* | 29 otomatik test çalıştırıldı (`python -m pytest`); canlıda elle test *(yaptıktan sonra yazın)*; veri modelini kendi analizimizle karşılaştırdık *(yaptıktan sonra yazın)* |
| 2 | | | | | |
| 3 | | | | | |
| 4 | | | | | |
| 5 | | | | | |

## İpuçları

* Hata ayıklama etkileşimleri de değerlidir: "Streamlit Logs'taki şu hata → AI şunu önerdi → şunu değiştirdik → canlıda şöyle doğruladık".
* Reddettiğiniz/değiştirdiğiniz öneriler (ör. "AI service-role anahtarını istemciye koymayı önerdi, reddettik") değerlendirmede çok güçlü kanıttır.
* Gerçek parola/anahtarı hiçbir zaman AI sohbetine yapıştırmayın; yapıştırdıysanız **iptal edip yenileyin**.
