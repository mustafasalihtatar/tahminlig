# 04 — Kullanıcılar ve ligler

## Ne yapıldı?

- Kayıt, giriş, çıkış; lig kurma; davet koduyla ya da linkiyle lige katılma.
- SQLite + SQLAlchemy ile `users`, `leagues`, `memberships` tabloları.
- Şifreler `hashlib.scrypt` ile özetlenip saklanıyor; oturum imzalı çerezde; her POST formunda CSRF token'ı var.
- Koyu temalı sayfalar: Jinja2 şablonları + tek `static/style.css` (`docs/tasarim/` rehberine göre).
- Ayarlar ortam değişkenlerinden: `DATABASE_URL`, `SECRET_KEY`, `ENV`.

## Neden?

Tahmin ligi için önce "kim" (kullanıcı) ve "kiminle" (lig) sorularının cevabı gerekir. Şifre, oturum ve CSRF gibi güvenlik parçalarını hazır paketlere bırakmadan kendimiz kurduk ki her birinin ne işe yaradığını anlatabilelim.

## Kavramlar

- **ORM (SQLAlchemy):** Tabloları Python sınıfı, satırları nesne olarak kullanmamızı sağlar; SQL'i çoğunlukla o üretir.
- **Model:** Bir tabloyu tarif eden sınıf (`User`, `League`, `Membership`). `UniqueConstraint` aynı kullanıcının aynı lige iki kez girmesini veritabanı düzeyinde engeller.
- **Şifre özetleme (hash) ve salt:** Şifre asla düz saklanmaz; geri döndürülemeyen bir özeti saklanır. Salt, her şifreye eklenen rastgele değerdir; aynı şifre iki kişide farklı özet verir, hazır özet tabloları (rainbow table) işe yaramaz. scrypt kasıtlı olarak yavaş ve bellek yiyen bir algoritmadır; kaba kuvveti pahalılaştırır. Karşılaştırma `hmac.compare_digest` ile yapılır (süre bilgisi sızmasın).
- **Oturum çerezi:** Sunucu `user_id`'yi `SECRET_KEY` ile imzalayıp çerezde tarayıcıya verir. İçeriği okunabilir ama değiştirilemez; anahtar sızarsa herkes sahte oturum üretebilir.
- **CSRF:** Kötü bir site, giriş yapmış kullanıcının tarayıcısına senin adına form gönderttirebilir. Önlem: oturumda rastgele bir token tutulur, formda gizli alanla gelir, sunucu eşleştirir. Başka site token'ı bilemez.
- **Bağımlılık enjeksiyonu (`Depends`):** Bir fonksiyonun ihtiyacını (veritabanı oturumu, giriş yapmış kullanıcı) kendisi üretmez, FastAPI hazırlayıp verir. Testlerde `get_db` geçici veritabanıyla değiştirilebilir.

## Mülakat soruları

1. **Şifreyi neden düz ya da hızlı bir özetle (MD5) saklamıyorsun?** Veritabanı sızarsa düz şifre ortada olur; hızlı özet saniyede milyarlarca denenir. Salt'lı, yavaş scrypt hem tabloları hem kaba kuvveti zorlaştırır.
2. **CSRF nedir, token nasıl korur?** Tarayıcı çerezi otomatik gönderdiği için başka site senin adına istek atabilir. Token yalnızca bizim sayfamızda görünür; saldırgan tahmin edemez, istek reddedilir.
3. **Lig sayfasında üye olmayana neden 403 yerine 404 dönüyor?** Böylece o numarada bir lig olup olmadığı sızmaz.
