# 01 — Proje iskeleti

## Ne yapıldı?

- Python sanal ortamı (`.venv`) kuruldu.
- Kullanılan kütüphaneler sabit sürümleriyle `requirements.txt` dosyasına yazıldı.
- `app/main.py` içinde bir FastAPI uygulaması oluşturuldu. İki adresi var:
  - `/` → Jinja2 şablonundan (`app/templates/index.html`) üretilen "tahminlig — yakında" sayfası
  - `/health` → `{"status": "ok"}` döndüren sağlık kontrolü
- `tests/test_main.py` içinde bu iki adres için birer test yazıldı.
- `.gitignore`, `.env.example`, `README.md` ve `CLAUDE.md` eklendi.
- Git deposu başlatıldı ve GitHub'a gönderildi.

## Neden böyle yapıldı?

- **Önce iskelet:** Kullanıcı, lig, tahmin gibi asıl özelliklere geçmeden önce
  "çalışan en küçük uygulama" hazır olsun istedik. Böylece sonraki aşamalarda
  (Docker, CI) üzerinde deneme yapabileceğimiz sağlam bir zemin var.
- **Sabit sürümler:** `fastapi==0.165.2` gibi yazınca projeyi kim, ne zaman kurarsa
  aynı sürümleri alır. "Bende çalışıyordu" sorununu azaltır. Docker ve CI'da da
  aynı sürümler kurulacak.
- **/health uç noktası:** Uygulamanın ayakta olup olmadığını bir programın
  kolayca sorabilmesi için. İleride Docker'ın sağlık kontrolü ve CI'da "uygulama
  açıldı mı?" denetimi bu adresi kullanacak.
- **Testler baştan:** İki küçük test bile olsa, GitHub Actions kurduğumuzda
  çalıştıracağımız bir şey olmuş oluyor.

## Kavramlar

- **Sanal ortam (venv):** Projeye özel, bilgisayardaki diğer Python
  projelerinden ayrı bir kütüphane klasörü. `.venv` klasöründe durur. Böylece bir
  projede FastAPI'nin bir sürümünü, başka projede başka sürümünü kullanabilirsin.
  `.venv` depoya konmaz; herkes `requirements.txt` ile kendi bilgisayarında kurar.
- **requirements.txt:** Projenin ihtiyaç duyduğu kütüphanelerin listesi.
  `pip install -r requirements.txt` hepsini tek seferde kurar.
- **FastAPI:** Python ile web uygulaması/API yazmaya yarayan bir çatı (framework).
- **Uvicorn:** FastAPI uygulamasını çalıştıran web sunucusu. Tarayıcıdan gelen
  istekleri alıp uygulamaya iletir.
- **Uç nokta (endpoint):** Uygulamanın cevap verdiği bir adres + yöntem ikilisi.
  Örneğin `GET /health`. Kodda `@app.get("/health")` satırı bunu tanımlar.
- **Jinja2 şablonu:** İçine sonradan veri yerleştirilebilen HTML dosyası. Şimdilik
  düz bir sayfa; ileride lig tablosu gibi verileri buraya basacağız.
- **JSON:** Programların birbirine veri göndermek için kullandığı metin biçimi.
  `/health` cevabı JSON'dur.
- **Test (pytest):** Kodun beklendiği gibi çalıştığını otomatik denetleyen küçük
  fonksiyonlar. `TestClient` sunucuyu gerçekten başlatmadan uygulamaya istek
  gönderir; `assert` satırı beklenen sonucu kontrol eder, tutmazsa test kırılır.
- **.gitignore:** Git'in takip etmeyeceği dosyaların listesi (`.venv`, `.env`,
  `*.db` gibi).
- **.env / .env.example:** `.env` gizli ayarları (API anahtarı gibi) tutar ve
  depoya girmez. `.env.example` ise hangi ayarların gerektiğini gösteren, gerçek
  değer içermeyen şablondur.

## Mülakatta sorulabilecek 3 soru

**1. Neden sanal ortam kullandın?**
Her projenin bağımlılıkları birbirinden ayrı olsun diye. Böylece projeler
arasında sürüm çakışması olmaz ve projenin tam olarak neye ihtiyaç duyduğu
`requirements.txt` ile belli olur.

**2. /health uç noktası ne işe yarar?**
Uygulamanın çalışıp çalışmadığını dışarıdan basitçe kontrol etmeye yarar.
Docker, Kubernetes, yük dengeleyiciler veya izleme araçları bu adrese düzenli
istek atar; cevap gelmezse uygulamayı yeniden başlatabilir ya da trafiği
kesebilir.

**3. Kütüphane sürümlerini neden sabitledin?**
Tekrarlanabilirlik için. Sürüm sabit olmazsa yarın yeni bir sürüm çıktığında
aynı komut farklı bir sonuç verebilir ve uygulama bir anda bozulabilir. Sabit
sürümle geliştirme bilgisayarı, CI ve sunucu aynı ortamı kurar.
