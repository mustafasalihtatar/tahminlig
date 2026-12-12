# 02 — Docker

## Ne yapıldı?

- `requirements.txt` ikiye ayrıldı: uygulama için (`fastapi`, `uvicorn`, `jinja2`) ve
  geliştirme için (`requirements-dev.txt`: `-r requirements.txt` + `pytest`, `httpx`).
- `Dockerfile` ve `.dockerignore` yazıldı; imaj derlendi, konteyner çalıştırıldı,
  `/health` `{"status":"ok"}` döndü ve `docker ps` "healthy" gösterdi.

## Neden?

Uygulama "bende çalışıyor" yerine her makinede aynı şekilde çalışsın. Test araçları
imaja girmesin diye bağımlılıklar ayrıldı: imaj küçük kalır, saldırı yüzeyi azalır.

## Kavramlar

- **İmaj:** Uygulamanın ve ortamının donmuş, salt okunur paketi. **Konteyner:** imajın çalışan hâli.
- **Katman:** Dockerfile'daki her komut bir katman üretir. Önce `requirements.txt`
  kopyalanıp kurulur, sonra kod kopyalanır; kod değişince bağımlılık katmanı önbellekten gelir.
- **.dockerignore:** İmaja girmemesi gereken şeyler (`.venv`, `.git`, `.env`, `tests`...).
  Gizli bilgiler ve gereksiz dosyalar imaja sızmaz, derleme hızlanır.
- **HEALTHCHECK:** Docker'ın periyodik olarak `/health`'e istek atıp konteynerin
  sağlıklı olup olmadığını belirlemesi. curl yerine Python kullanıldı (ek paket gerekmez).
- **slim imaj:** Tam Python imajından çok daha küçük (daha hızlı indirme, daha az paket = daha az açık).
- **Root olmayan kullanıcı:** Uygulama ele geçirilse bile saldırgan konteynerde root yetkisine sahip olmaz.
- **PORT değişkeni:** CMD shell biçiminde olduğu için `${PORT:-8000}` açılır; varsayılan 8000.
  (Shell biçiminde shell PID 1 olur ve `docker stop`'un SIGTERM'i uvicorn'a ulaşmayabilir; bu yüzden `exec uvicorn ...` yazıyoruz: shell'in yerine uvicorn geçer, PID 1 olur ve sinyali doğrudan alır.)

## Mülakat soruları

1. **İmaj ile konteyner farkı?** İmaj şablon, konteyner onun çalışan örneği.
2. **Neden önce requirements, sonra kod kopyalanıyor?** Katman önbelleği: kod değişince
   bağımlılıklar yeniden kurulmaz.
3. **Neden root olmayan kullanıcı?** En az yetki ilkesi; güvenlik açığının etkisini sınırlar.
