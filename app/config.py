"""Ayarlar: hepsi ortam değişkenlerinden okunur."""

import os

# Yerelde kullanılan, herkesin bildiği bir değer. Üretimde ASLA kullanılmamalı.
DEV_SECRET_KEY = "yerel-gelistirme-anahtari-uretimde-kullanma"

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./tahminlig.db")
ENV = os.environ.get("ENV", "development")  # development | production
SECRET_KEY = os.environ.get("SECRET_KEY", DEV_SECRET_KEY)

if ENV == "production" and SECRET_KEY == DEV_SECRET_KEY:
    raise RuntimeError("ENV=production iken SECRET_KEY ortam değişkeni verilmeli.")
