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
# Maç verisinin kaynağı (bkz. app/providers): api_football (varsayılan) ya da football_data.
DATA_PROVIDER = os.environ.get("DATA_PROVIDER", "api_football")
if DATA_PROVIDER not in ("api_football", "football_data"):
    raise RuntimeError(f"DATA_PROVIDER api_football ya da football_data olmalı, {DATA_PROVIDER!r} verildi.")
# Sağlayıcı anahtarları ve /admin/sync'i koruyan token. Boşsa ilgili özellik çalışmaz.
FOOTBALL_API_KEY = os.environ.get("FOOTBALL_API_KEY", "")
FOOTBALL_DATA_KEY = os.environ.get("FOOTBALL_DATA_KEY", "")
SYNC_TOKEN = os.environ.get("SYNC_TOKEN", "")

if ENV == "production":
    # Üretimde "unutulmuş" ayar sessizce yerel varsayılana düşmesin: açılmayı reddet.
    eksik = [ad for ad in ("SECRET_KEY", "SYNC_TOKEN", "DATABASE_URL") if not os.environ.get(ad)]
    if eksik:
        raise RuntimeError(f"ENV=production iken şu ortam değişkenleri verilmeli: {', '.join(eksik)}")
    if SECRET_KEY == DEV_SECRET_KEY:
        raise RuntimeError("ENV=production iken SECRET_KEY yerel geliştirme değeri olamaz.")
