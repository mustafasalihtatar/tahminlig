"""Ayarlar: hepsi ortam değişkenlerinden okunur."""

import os

# Yerelde kullanılan, herkesin bildiği bir değer. Üretimde ASLA kullanılmamalı.
DEV_SECRET_KEY = "yerel-gelistirme-anahtari-uretimde-kullanma"



def normalize_database_url(url: str) -> str:
    """SQLAlchemy'ye PostgreSQL için psycopg 3 sürücüsünü kullanmasını söyler.

    Neon/Render "postgresql://..." verir; SQLAlchemy bunu varsayılan olarak psycopg2 sanır.
    Adresin sonundaki ?sslmode=require olduğu gibi kalır.
    """
    for eski in ("postgresql://", "postgres://"):
        if url.startswith(eski):
            return "postgresql+psycopg://" + url[len(eski):]
    return url


DATABASE_URL = normalize_database_url(os.environ.get("DATABASE_URL", "sqlite:///./tahminlig.db"))
ENV = os.environ.get("ENV", "development")  # development | production
SECRET_KEY = os.environ.get("SECRET_KEY", DEV_SECRET_KEY)
# API-Football anahtarı ve /admin/sync'i koruyan token. Boşsa ilgili özellik çalışmaz.
FOOTBALL_API_KEY = os.environ.get("FOOTBALL_API_KEY", "")
SYNC_TOKEN = os.environ.get("SYNC_TOKEN", "")

if ENV == "production":
    # Üretimde "unutulmuş" ayar sessizce yerel varsayılana düşmesin: açılmayı reddet.
    eksik = [ad for ad in ("SECRET_KEY", "SYNC_TOKEN", "DATABASE_URL") if not os.environ.get(ad)]
    if eksik:
        raise RuntimeError(f"ENV=production iken şu ortam değişkenleri verilmeli: {', '.join(eksik)}")
    if SECRET_KEY == DEV_SECRET_KEY:
        raise RuntimeError("ENV=production iken SECRET_KEY yerel geliştirme değeri olamaz.")
