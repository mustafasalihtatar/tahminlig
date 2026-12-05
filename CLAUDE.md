# CLAUDE.md

Bu dosya, bu depoda çalışan Claude için kuralları içerir.

## Proje

tahminlig: arkadaş grupları için skor tahmin ligi. Kullanıcı DevOps'a odaklı bir
üniversite öğrencisi; proje CV içindir. Amaç abartısız, her parçasını kullanıcının
anlayıp anlatabileceği bir proje.

## Teknoloji

- Python + FastAPI, sayfalar Jinja2 şablonlarıyla aynı uygulamadan. React/Node yok.
- Veritabanı: SQLite. PostgreSQL ileride ayrı bir aşama.
- Testler: pytest.
- Bağımlılıklar `requirements.txt` içinde sabit sürümlerle tutulur.

## Komutlar

- Sunucu: `uvicorn app.main:app --reload`
- Testler: `pytest`

## Kurallar

1. **Basitlik:** Kod basit ve okunur olsun. Yeni bir kütüphane ya da teknoloji
   eklemeden önce kullanıcıya sor ve onay al.
2. **Aşama notları:** Her aşamanın sonunda `docs/notlar/` altına Türkçe, yeni
   başlayan birinin anlayacağı bir not yaz (`NN-asama-adi.md`). İçeriği:
   - ne yapıldı,
   - neden yapıldı,
   - hangi kavramlar geçti (ör. venv, uç nokta, test) ve kısa açıklamaları,
   - mülakatta sorulabilecek 3 soru ve kısa cevapları.
3. **Dockerfile ve GitHub Actions dosyalarını kullanıcı kendisi yazar.** Sen adım
   adım yol göster, açıkla, yazdığını kontrol et ve hatalarını söyle. Kullanıcı
   açıkça istemedikçe bu dosyaları onun yerine yazma.
4. **Gizli bilgiler:** Anahtar, şifre ve token hiçbir zaman koda, loga ya da depoya
   girmez. Yerelde `.env` (gitignore'da), CI'da GitHub Secrets kullanılır.
   `.env.example` yalnızca değişken adlarını ve sahte örnek değerleri içerir.
   Depo public'tir.
