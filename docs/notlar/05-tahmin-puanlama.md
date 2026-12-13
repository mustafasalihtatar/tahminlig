# 05 — Maçlar, tahminler ve puanlama

## Ne yapıldı?

- `matches` ve `predictions` tabloları. Bir kullanıcı bir maça tek tahmin yapar; tahmin lige değil kullanıcıya bağlıdır, bütün liglerinde sayılır.
- `app/scoring.py`: `points()` fonksiyonu. Tam skor 3, doğru gol farkı 2, doğru sonuç 1, gerisi 0.
- Kilit: maç başladıysa ya da durumu `NS` değilse tahmin kaydedilemez ve değiştirilemez. Kontrol sunucuda yapılır.
- `/matches`: önümüzdeki 7 günün maçları, güne ve organizasyona göre gruplu, İstanbul saatiyle.
- `/leagues/{id}`: "Bu hafta" ve "Genel" sıralaması, son maçlarda üyelerin tahminleri. Başkalarının tahmini maç başlayana kadar gizli.
- `python -m app.seed`: 18 örnek maç. Tekrar çalıştırılırsa bir şey eklemez.
- Arayüz: alt menü, Liglerim kartlarında sıra ve haftalık puan, favicon. Davet linkiyle giriş/kayıt yapan kişi doğrudan lige katılıyor.

## Neden?

Uygulamanın asıl işi bu: tahmin et, puan al, arkadaşlarınla yarış. Puanlama kuralı ve kilit oyunun adaletini belirler, bu yüzden en çok test edilen yer burası.

## Kavramlar

- **UTC ve saat dilimi:** Veritabanında her zaman UTC saklanır; İstanbul saatine sadece ekranda çevrilir. Böylece sunucu nerede çalışırsa çalışsın aynı sonuç çıkar. "Bu hafta" da İstanbul'a göre hesaplanır: Pazar 23:30 maçı (UTC 20:30) o haftada, Pazartesi 00:30 maçı (UTC'de hâlâ Pazar 21:30!) yeni haftadadır. Türkiye 2016'dan beri yaz saati uygulamadığı için sabit +3 saat kullandık; `zoneinfo` Windows'ta ek paket (`tzdata`) istiyordu.
- **"Şimdi"yi tek yerden almak:** Kod saati `clock.now()` ile okur. Testte bu fonksiyon sabit bir zamana döndürülür (`monkeypatch`), böylece "başlamadan 1 dakika önce" gibi durumlar beklemeden test edilir.
- **Saf fonksiyon:** Sadece aldığı değerlere bakar, dışarıyı (veritabanı, saat) okumaz ve değiştirmez. Aynı girdiye hep aynı çıktıyı verir; test etmesi en kolay koddur.
- **Parametreli test:** `@pytest.mark.parametrize` ile tek test fonksiyonu 14 farklı girdiyle çalışır. Her satır ayrı test olarak raporlanır.
- **Hesaplanmış ve saklanmış veri:** Puanlar tabloya yazılmaz, her istekte tahmin ve skorlardan hesaplanır. Skor düzeltilirse ya da kural değişirse sıralama kendiliğinden doğru olur; iki kopyanın birbirini tutmaması riski yoktur. Bedeli her istekte hesaplama yapmak; veri büyürse ileride önbellek düşünülür.
- **Sunucu tarafı kontrol:** Formu gizlemek yetmez; biri isteği elle de gönderebilir. Kilit ve gizlilik kuralları sunucuda uygulanır.

## Mülakat soruları

1. **Tarihleri neden UTC saklıyorsun?** UTC tek ve kaymayan bir referanstır. Yerel saat (yaz saati, farklı sunucu ayarları) karışıklık çıkarır. Sadece gösterirken kullanıcının saat dilimine çeviririm.
2. **Puanları neden veritabanında saklamıyorsun?** Hesaplanabilen veriyi saklarsam, skor düzelince onu da güncellemeyi unutabilirim. Hesaplamak tek doğru kaynak bırakır. Yavaşlarsa önbellek eklerim.
3. **Zamana bağlı kodu nasıl test ettin?** "Şimdi"yi tek bir fonksiyondan aldım ve testte onu sabit bir zamana döndüren bir fonksiyonla değiştirdim. Böylece kilitten 1 dakika önce ve sonrasını beklemeden test ettim.

## Toplu kaydetme

Fikstürdeki bütün kilitsiz maçlar tek formda; kutular `home_<maç id>` / `away_<maç id>` adını taşır ve ekranın altındaki "Tümünü kaydet" çubuğu `POST /matches/predict` ister.

- **Kural:** Her maç ayrı değerlendirilir. İki kutu doluysa kaydedilir ya da güncellenir; ikisi de boşsa maça dokunulmaz (var olan tahmin silinmez); biri boşsa ya da skor geçersizse o maç atlanır; kilitli maç sunucuda atlanır. Hatalı bir maç diğerlerini engellemez.
- **Tek seferlik mesaj (flash):** Sonuç sayıları oturuma yazılır, `/matches` bir kez gösterip siler. Yenileyince mesaj tekrar çıkmaz.
- **JavaScript:** `app.js` değişen kutuları sayar (`input.defaultValue` ile karşılaştırarak), çubuğu günceller ve kaydetmeden çıkarken tarayıcı uyarısı (`beforeunload`) gösterir. JS kapalıysa buton hep görünür ve form yine çalışır. Güvenlik yine sunucudadır.
- **Mülakat sorusu — Tek formda biri hatalıysa neden hepsini reddetmedin?** Kullanıcı 10 tahmin girip biri eksik diye hepsini kaybetmesin; geçerli olanı kaydedip hatalıyı özette bildirmek daha az can sıkıcı. Bedeli: sonucu açıkça göstermek gerekir, bu yüzden özet mesajı var.
