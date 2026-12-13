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
