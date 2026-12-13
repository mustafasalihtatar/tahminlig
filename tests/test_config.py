import os
import subprocess
import sys

import pytest

from app.config import normalize_database_url


@pytest.mark.parametrize(
    "girdi, beklenen",
    [
        ("postgresql://u:p@host/db?sslmode=require", "postgresql+psycopg://u:p@host/db?sslmode=require"),
        ("postgres://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("postgresql+psycopg://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("sqlite:///./tahminlig.db", "sqlite:///./tahminlig.db"),
    ],
)
def test_normalize_database_url(girdi, beklenen):
    assert normalize_database_url(girdi) == beklenen


def _config_ac(**env):
    """config'i ayrı bir süreçte içe aktarır (modül açılışta kontrol yapıyor)."""
    temiz = {k: v for k, v in os.environ.items() if k not in ("ENV", "SECRET_KEY", "SYNC_TOKEN", "DATABASE_URL")}
    return subprocess.run(
        [sys.executable, "-c", "import app.config"], env={**temiz, **env}, capture_output=True, text=True
    )


def test_production_eksik_ayarla_acilmaz():
    sonuc = _config_ac(ENV="production", SECRET_KEY="x")
    assert sonuc.returncode != 0
    assert "SYNC_TOKEN" in sonuc.stderr and "DATABASE_URL" in sonuc.stderr


def test_production_tam_ayarla_acilir():
    sonuc = _config_ac(ENV="production", SECRET_KEY="x", SYNC_TOKEN="y", DATABASE_URL="sqlite:///./x.db")
    assert sonuc.returncode == 0, sonuc.stderr
