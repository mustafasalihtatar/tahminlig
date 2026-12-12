# 06 — Fikstür ve sonuçları API'den çekme

## Ne yapıldı?

- `app/football_api.py`: API-Football'a istek atan küçük istemci (httpx, 10 sn zaman aşımı). Her yanıtta kalan günlük kotayı loglar. Anahtar sadece `x-apisports-key` başlığında gider.
- `app/sync.py`: `python -m app.sync full|recent`. `full` dünden 7 gün sonrasına (9 istek), `recent` dün ve bugün (2 istek). Her tarih için bir istek; gelen yüzlerce maçtan sadece bizim 7 lig süzülür, API durumları bizimkilere (`NS`, `LIVE`, `FT`, `PST`, `CANC`) çevrilir. Skor olarak 90 dakika sonucu (`score.fulltime`) alınır; canlı maçta o boş olduğu için anlık skor (`goals`). Takım logoları ve canlı maçın dakikası da saklanır.
- Günlük istek sayacı `api_usage` tablosunda. 80'i geçecekse çekme durur.
- `POST /admin/sync?mode=full|recent`: aynı işi HTTP ile tetikler, `Authorization: Bearer <SYNC_TOKEN>` ister.
- `.github/workflows/sync.yml`: her gün 03:00 UTC `full`, 12:00-22:00 UTC arası 2 saatte bir `recent`, ayrıca elle tetikleme. `vars.SYNC_ENABLED` `true` olana kadar çalışmaz.
- `python -m app.seed --clear`: örnek maçları (ve tahminlerini) siler, gerçek maçlara dokunmaz.

## Neden?

Maçları elle girmek sürdürülemez. Veri otomatik ve düzenli gelmeli, skorlar maç bitince kendiliğinden yazılmalı ki puanlar hesaplansın.

## Kavramlar

- **Harici API ve kota:** Başkasının sunucusuna istek atarız; ücretsiz planda günde 100 istek var. Sayacı kendimiz de tutarız ve 80'de dururuz ki elle denemelere pay kalsın, gün ortasında kota bitip skorlar takılmasın.
- **Upsert:** "Varsa güncelle, yoksa ekle." Maçı API'deki numarasıyla (`api_id`, benzersiz) ararız. Aynı çekmeyi iki kez çalıştırmak kopya üretmez (idempotent); bu yüzden zamanlanmış işin tekrar denemesi güvenli.
- **Zamanlanmış iş (cron):** GitHub Actions belirli saatlerde kendiliğinden çalışır. `"0 12-22/2 * * *"`: 12'den 22'ye her 2 saatte bir, 0. dakikada. Saatler UTC'dir.
- **Token ile korunan uç nokta:** `/admin/sync` herkese açık internette durur; token olmadan 401 döner. Token kodda değil, ortam değişkeninde (`SYNC_TOKEN`) ve GitHub Secrets'tadır. `hmac.compare_digest` karşılaştırmayı her zaman aynı sürede yapar; normal `==` ilk farklı karakterde durduğu için süreden token tahmin edilebilir (zamanlama saldırısı).
- **Testte taklit (mock):** Testler gerçek API'ye gitmez: yavaş olur, kota harcar, CI'da anahtar gerekir ve sonuç her gün değişir. `httpx.MockTransport` isteği ağa göndermek yerine bizim fonksiyonumuza verir; o da `tests/fixtures/` içindeki örnek JSON'u döner.
- **Bağımlılık değiştirme:** FastAPI'de `app.dependency_overrides` ile uç noktanın kullandığı API istemcisini testte sahtesiyle değiştiririz.

## Mülakat soruları

1. **Zamanlanmış iş aynı anda ya da iki kez çalışırsa ne olur?** Upsert `api_id`'ye göre yapıldığı için ikinci çalıştırma kopya eklemez, sadece aynı değerleri tekrar yazar. Tek bedeli kotadan fazladan istek; onu da sayaç sınırlar.
2. **Neden API'yi uygulamanın içinden değil de GitHub Actions'tan tetikliyorsun?** Ücretsiz sunucu boştayken uyuyor; uygulama içinde zamanlayıcı çalışmaz. Dışarıdan gelen istek hem uyandırır hem işi başlatır. Bu yüzden zaman aşımı 120 saniye ve 2 deneme.
3. **Harici servise bağlı kodu nasıl test ettin?** HTTP katmanını taklit ettim: `MockTransport` sabit bir örnek yanıt döndü. Böylece testler ağsız, hızlı ve her seferinde aynı sonucu veriyor; kota, hata mesajı ve durum eşlemesi gibi durumları da istediğim gibi kurabildim.
