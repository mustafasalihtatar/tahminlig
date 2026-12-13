FROM python:3.12-slim

# Python çıktısı tamponlanmasın, .pyc dosyaları yazılmasın
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8000

WORKDIR /code

# Önce bağımlılıklar: requirements.txt değişmediği sürece bu katman önbellekten gelir
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Sonra uygulama kodu (sık değişir)
COPY app/ app/

# Root olmayan kullanıcı
# /code appuser'a ait: DATABASE_URL verilmezse SQLite dosyası (tahminlig.db) buraya yazılır
RUN useradd --create-home appuser && chown appuser /code
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/health')"

# Shell biçimi: ${PORT:-8000} açılsın; exec: uvicorn shell'in yerine geçip PID 1 olsun, SIGTERM'i doğrudan alsın
# --proxy-headers --forwarded-allow-ips="*": Render gibi bir proxy arkasında X-Forwarded-Proto'ya
# güven; yoksa request.base_url "http://" döner ve davet linkleri yanlış üretilir.
# "*" burada güvenli: konteynere yalnızca platformun proxy'si ulaşır.
CMD exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips="*"
