# 8. Aşama: Sıralama ve tahmin görünürlüğü düzeltmeleri

## Ne yapıldı
- Sıralamada "X tahmin" artık bitmemiş maçları da sayıyor; yanına "· Y sonuçlandı" eklendi. Puan hesabı aynı: sadece FT maçlar puan getirir.
- Kilitli (başlamış/bitmiş) maç kartının altında, en az bir ligi ortak olduğun kişilerin tahminleri görünür. Sen en üstte ve "SEN" etiketlisin. İlk 5 kişi açık, gerisi `<details>` ile "+N kişi daha" altında.
- Lig sayfasında "Bu haftanın başlamış maçları" listesi: son 5 yerine haftanın hepsi, sadece lig üyeleri.
- Puanı ve tam skoru eşit olanlar aynı sırayı alır (1, 1, 3). Biten maç yoksa kürsü yerine "Henüz biten maç yok" kutusu çıkar.
- `app.js`: geri sayımlar her dakika tarayıcıda güncellenir; bir maç başlayınca (kaydedilmemiş değişiklik yoksa) sayfa yenilenir, varsa kaydetme çubuğunda uyarı çıkar.

## Neden
- "0 tahmin" yazması kullanıcıyı yanıltıyordu. Sayfa açık kalınca "Sıradaki kilit" bayatlıyordu.
- Gizlilik kuralı bozulmasın diye "maç başladı mı" kontrolü sunucuda (`shared_predictions`) yapılır; şablon sadece sunucunun verdiği listeyi çizer.

## Kavramlar
- **Ortak lig:** İki kullanıcının aynı `Membership` lig kaydını paylaşması. Sorgu alt sorgularla (subquery) yapılır.
- **`<details>`:** JS olmadan aç/kapa yapan HTML öğesi.
- **Veri özniteliği (`data-kickoff`):** HTML'e gömülen, JS'in okuduğu değer. Saat UTC ISO biçiminde (`...Z`), böylece saat dilimi karışmaz.
- **Aynı sıra (dense olmayan):** 1, 1, 3 — eşit olanlardan sonra sıra atlar.
- **Aşamalı iyileştirme:** JS kapalıysa sayfa eskisi gibi çalışır.

## Mülakat soruları
1. **Başkasının tahminini maç başlamadan görmesini nasıl engelledin?** Sorgu sunucuda `has_started` ile süzer; başlamamış maç için hiç veri döndürmez. HTML'de gizlemek yetmezdi, kaynak koddan görülürdü. Test de bunu doğrular.
2. **Puan neden veritabanında saklanmıyor?** Skor düzelirse ya da maç sonradan bitirilirse tutarsız kalmasın; her istekte tahminlerden hesaplanır.
3. **Tarayıcıdaki geri sayım ile sunucu saati uyuşmazsa ne olur?** Sunucu kural koyucudur: sayfa sadece yenilenir ya da uyarı verir; kilit kontrolü yine sunucuda yapılır.

## Ek: ertelenen maç gizliliği ve zamanında sonuç
- `Match.has_started` artık ertelenen (PST) ve iptal edilen (CANC) maçta saat geçse de `False` döner; tahminler maç gerçekten başlayana (LIVE/FT) kadar gizli kalır. Maç NS'ye dönerse tahmin hâlâ değiştirilebilir, o yüzden açılması yanlış olurdu.
- GitHub Actions zamanlanmış işleri geciktirir/atlar (13 Aralık'ta iki çekme hiç çalışmadı). `sync.yml`: "recent" 11:00-23:59 UTC arası dakika 7 ve 37'de (30 dakikada bir, tam saat başı değil). Kota: API-Football'da 26×2+9=61 istek/gün (sınır 80), football-data.org'da 27.
- Yedek: `app/refresh.py`. `/matches` ya da lig sayfası açılınca son başarılı çekme 20 dakikadan eskiyse ve 110 dakikadan fazla önce başlamış, FT olmayan maç varsa "recent" çekme **arka planda** (`BackgroundTasks`) başlar. Son çekme/tetikleme zamanı `sync_state` tablosunda; tetikleme 20 dakikada en fazla bir; kilit (`threading.Lock`) aynı anda iki çekmeyi engeller.
- Kavramlar: **BackgroundTasks** yanıt gönderildikten sonra çalışır, sayfa beklemez. **Kilit (lock)** ortak işi aynı anda tek çalıştırır. **Atomik UPDATE** iki isteğin aynı hakkı almasını önler.
- Mülakat: *Zamanlanmış iş güvenilmezse ne yaptın?* Verinin bayatladığını sayfa açılışında fark edip kendimiz çektik; zamanlayıcı yedeğe dönüştü, tek kaynak olmaktan çıktı.

