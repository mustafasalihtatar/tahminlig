# 07 — Yayın: PostgreSQL ve Render

## Ne yapıldı?

- `psycopg[binary]` eklendi. `DATABASE_URL` `postgresql://` ile başlıyorsa kodda `postgresql+psycopg://` yapılır; `?sslmode=require` olduğu gibi kalır. Engine'de `pool_pre_ping=True`.
- `ENV=production` iken `SECRET_KEY`, `SYNC_TOKEN`, `DATABASE_URL` yoksa uygulama açılmaz. Oturum çerezi production'da yalnızca HTTPS ile gider.
- Dockerfile'daki uvicorn komutuna `--proxy-headers --forwarded-allow-ips="*"` eklendi. Dockerfile'daki varsayılan `DATABASE_URL` kaldırıldı: yoksa "DATABASE_URL eksik" kontrolü hiç tetiklenmezdi.
- CI'a `test-postgres` işi: `postgres:16` servis konteyneri, aynı testler PostgreSQL'de. `docker` işi iki test işini de bekler.
- Uygulama Render'da (Docker), veritabanı Neon'da; zamanlanmış veri çekme GitHub Actions'ta.

## Neden?

SQLite tek bir dosyadır; Render'ın ücretsiz diski kalıcı değil, yeniden başlayınca dosya ve tüm tahminler gider. Veri uygulamanın dışında, yönetilen bir veritabanında durmalı. SQLite'ta geçen test PostgreSQL'de geçmeyebilir (tip ve kısıt farkları), bu yüzden CI ikisini de dener.

## Kavramlar

- **PaaS (Platform as a Service):** Sunucu, ağ, HTTPS sertifikası platformun işi; biz imajı/kodu veririz. Render repoyu izler, Dockerfile'dan imajı derler, çalıştırır.
- **Ortam değişkenleri ve gizli bilgiler:** Aynı imaj her yerde çalışır, farklı olan ayarlar dışarıdan gelir. Anahtarlar depoda değil Render'ın ve GitHub'ın gizli alanındadır. Production'da eksik ayarla açılmamak, hatayı dağıtımda hemen görmemizi sağlar; sessizce yerel varsayılana düşmekten iyidir.
- **Yönetilen veritabanı (Neon):** Yedekleme, güncelleme, bakım sağlayıcıda. Biz sadece bağlantı adresini veririz. `sslmode=require` bağlantıyı şifreler.
- **Proxy arkası ve `X-Forwarded-*`:** Tarayıcı HTTPS ile Render'ın proxy'sine bağlanır, proxy bize düz HTTP ile iletir. `--proxy-headers` olmazsa uygulama kendini `http://` sanar ve davet linkleri yanlış çıkar. `"*"` güvenli, çünkü konteynere yalnızca platformun proxy'si ulaşır; herkese açık bir sunucuda başlıkları taklit etmek mümkün olurdu.
- **Soğuk başlangıç:** Ücretsiz Render servisi ~15 dk istek gelmezse uyur; ilk istek 30-60 sn sürer. Zamanlanmış işin `--max-time 120` ve yeniden deneme kullanması bu yüzden.
- **Bağlantı havuzu ve `pool_pre_ping`:** Her istekte yeni bağlantı açmak yavaş; SQLAlchemy açık bağlantıları havuzda tutar. Neon boştaki bağlantıyı kapatınca havuzdaki bağlantı ölü kalır. `pool_pre_ping` her kullanımdan önce küçük bir `SELECT 1` ile dener, ölüyse yenisini açar.
- **Servis konteyneri (CI):** GitHub Actions işi için yanında geçici bir `postgres:16` açar; iş bitince silinir. Testler yalnızca `localhost`'a bağlanır: tabloları sildikleri için gerçek veritabanına yanlışlıkla çalışmasınlar.

## Mülakat soruları

1. **Neden SQLite yerine PostgreSQL?** Konteyner dosya sistemi geçicidir, yeniden dağıtımda SQLite verisi kaybolur. PostgreSQL ayrı bir serviste durur, aynı anda çok bağlantıyı iyi yönetir, yedeklenir. Ayrıca üretimdeki veritabanıyla CI'da da test etmiş oluyorum.
2. **`pool_pre_ping` ne işe yarar?** Havuzdan alınan bağlantıyı kullanmadan önce canlı mı diye sınar. Neon uykuya geçince bağlantıları kapatır; bu olmadan ilk istek "bağlantı kapalı" hatası verirdi.
3. **Uygulama davet linkini neden `http://` üretiyordu, nasıl düzelttin?** TLS proxy'de sonlanıyor, uygulamaya HTTP geliyor. Proxy'nin gönderdiği `X-Forwarded-Proto` başlığına güvenmesi için uvicorn'a `--proxy-headers --forwarded-allow-ips="*"` verdim.
