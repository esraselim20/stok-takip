-- =====================================================================
-- İSTEĞE BAĞLI AMA ÖNERİLİR: "En az yetki" ilkesi için uygulamaya özel DB rolü
--
-- Neden? Proje yönergesi (Bölüm 8): veritabanında tam yetkili anahtar kullanmak
-- yerine uygulamanın yalnızca ihtiyaç duyduğu yetkilere sahip olması beklenir.
-- Bu rol: tablo OLUŞTURAMAZ/SİLEMEZ, kayıt SİLEMEZ (user_warehouses hariç),
-- yalnızca okuma/ekleme/güncelleme yapabilir.
--
-- NASIL ÇALIŞTIRILIR:
--   1) Aşağıdaki  BURAYA_GUCLU_PAROLA_YAZIN  yazısını kendi parolanızla değiştirin
--      (yalnızca harf ve rakam kullanın; özel karakter bağlantı adresini bozabilir).
--   2) Supabase > SQL Editor'a yapıştırıp çalıştırın.
--   3) Bağlantı adresinde kullanıcı adı olarak  stok_app.PROJE_REF  yazın
--      (PROJE_REF = mevcut bağlantı adresindeki "postgres." sonrasındaki kısım).
--      Parola olarak yukarıda belirlediğiniz parolayı kullanın.
-- =====================================================================

CREATE ROLE stok_app LOGIN PASSWORD 'BURAYA_GUCLU_PAROLA_YAZIN';

GRANT USAGE ON SCHEMA public TO stok_app;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO stok_app;
GRANT DELETE ON user_warehouses TO stok_app;          -- yetkili depo listesini güncellemek için
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO stok_app;

-- RLS açık olduğu için bu role açıkça izin veren politika gerekir.
CREATE POLICY stok_app_all ON users            FOR ALL TO stok_app USING (true) WITH CHECK (true);
CREATE POLICY stok_app_all ON warehouses       FOR ALL TO stok_app USING (true) WITH CHECK (true);
CREATE POLICY stok_app_all ON locations        FOR ALL TO stok_app USING (true) WITH CHECK (true);
CREATE POLICY stok_app_all ON user_warehouses  FOR ALL TO stok_app USING (true) WITH CHECK (true);
CREATE POLICY stok_app_all ON products         FOR ALL TO stok_app USING (true) WITH CHECK (true);
CREATE POLICY stok_app_all ON stock            FOR ALL TO stok_app USING (true) WITH CHECK (true);
CREATE POLICY stok_app_all ON transfers        FOR ALL TO stok_app USING (true) WITH CHECK (true);
CREATE POLICY stok_app_all ON stock_movements  FOR ALL TO stok_app USING (true) WITH CHECK (true);
CREATE POLICY stok_app_all ON audit_log        FOR ALL TO stok_app USING (true) WITH CHECK (true);
