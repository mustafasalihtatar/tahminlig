# 06 — Fikstür ve sonuçları API'den çekme

## Ne yapıldı?

- `app/providers/api_football.py`: API-Football'a istek atan küçük istemci (httpx, 10 sn zaman aşımı). Her yanıtta kalan günlük kotayı loglar. Anahtar sadece `x-apisports-key` başlığında gider.
- `app/sync.py`: `python -m app.sync full|recent`. `full` dünden 7 gün sonrasına (9 istek), `recent` dün ve bugün (2 istek). Her tarih için bir istek; gelen yüzlerce maçtan sadece bizim 7 lig süzülür, API durumları bizimkilere (`NS`, `LIVE`, `FT`, `PST`, `CANC`) çevrilir. Skor olarak 90 dakika sonucu (`score.fulltime`) alınır; canlı maçta o boş olduğu için anlık skor (`goals`). Takım logoları ve canlı maçın dakikası da saklanır.
- Günlük istek sayacı `api_usage` tablosunda. 80'i geçecekse çekme durur.
- `POST /admin/sync?mode=full|recent`: aynı işi HTTP ile tetikler, `Authorization: Bearer <SYNC_TOKEN>` ister.
- `.github/workflows/sync.yml`: her gün 03:00 UTC `full`, 12:00-22:00 UTC arası 2 saatte bir `recent`, ayrıca elle tetikleme. `vars.SYNC_ENABLED` `true` olana kadar çalışmaz.
- `python -m app.seed --clear`: örnek maçları (ve tahminlerini) siler, gerçek maçlara dokunmaz.

## Sağlayıcı soyutlaması (sonradan eklendi)

API-Football hesabı askıya alınınca geçici ikinci kaynak olarak football-data.org eklendi. `app/sync.py` artık doğrudan API-Football'u bilmiyor; `app/providers/` altındaki her modül aynı fonksiyonları sunuyor: `make_client`, `batches` (tarihleri isteklere böler) ve `fetch` (bir isteği atar, maçları ortak `MatchData` biçimine çevirir). Hangisinin kullanılacağını `DATA_PROVIDER` seçer (`api_football` varsayılan, `football_data`). Upsert ve kota sayacı ortak kaldı.

- football-data aralığı tek istekte verir (`dateFrom`/`dateTo`; `dateTo` dışlayıcı olduğu için son gün +1). Dakikada 10 istek sınırı var; bir çekme 1 istek attığı için sınıra uyar, aşılırsa 429 hata olarak raporlanır.
- İki kaynağın maç numaraları çakışabilir. Şemayı değiştirmemek için football-data numaralarına 1.000.000.000 eklenir (`ID_OFFSET`).
- Süper Lig bu kaynakta yok; durum adları ve organizasyon kodları (`PD`→`LL`, `BL1`→`BL`, `FL1`→`L1`, `CL`→`UCL`) eşlenir.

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
2. **Veri kaynağını değiştirmek ne kadar kod gerektirdi?** Yalnızca yeni bir sağlayıcı modülü (istek + eşleme) ve testleri. Upsert, kota, `/admin/sync` ve sayfalar ortak `MatchData` biçimini gördüğü için dokunulmadı; seçim bir ortam değişkeniyle yapılıyor.
3. **Harici servise bağlı kodu nasıl test ettin?** HTTP katmanını taklit ettim: `MockTransport` sabit bir örnek yanıt döndü. Böylece testler ağsız, hızlı ve her seferinde aynı sonucu veriyor; kota, hata mesajı ve durum eşlemesi gibi durumları da istediğim gibi kurabildim.
