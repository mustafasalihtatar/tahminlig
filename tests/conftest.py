import os
import re
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient

from app import config
from app.db import Base, get_db, make_engine
from app.main import app
from sqlalchemy.orm import sessionmaker


def _postgres_test_url() -> str | None:
    """DATABASE_URL PostgreSQL'e işaret ediyorsa testler orada çalışır (CI'daki ikinci iş).

    Testler tabloları siler; yanlışlıkla gerçek (ör. Neon) veritabanını silmesin diye
    yalnızca bu bilgisayardaki bir veritabanına izin verilir.
    """
    url = config.normalize_database_url(os.environ.get("DATABASE_URL", ""))
    if not url.startswith("postgresql"):
        return None
    if urlparse(url).hostname not in ("localhost", "127.0.0.1"):
        pytest.exit("Testler yalnızca localhost'taki PostgreSQL'de çalışır (tablolar silinir).", returncode=2)
    return url


@pytest.fixture(autouse=True)
def no_background_fetch(monkeypatch):
    """Sayfa testleri yedek çekmeyle ağa çıkmasın; bunu test eden testler kendi sahtesini koyar."""
    monkeypatch.setattr("app.refresh.fetch_recent", lambda engine: None)


@pytest.fixture
def session_factory(tmp_path):
    """Her test için temiz bir veritabanı: PostgreSQL verilmişse orada, yoksa geçici SQLite dosyasında."""
    pg_url = _postgres_test_url()
    engine = make_engine(pg_url or f"sqlite:///{tmp_path / 'test.db'}")
    if pg_url:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False)
    if pg_url:
        Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client_factory(session_factory):
    """Birden fazla kullanıcı gerektiren testler için: her çağrı ayrı çerezli yeni tarayıcı."""

    def override_get_db():
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    yield lambda: TestClient(app, follow_redirects=False)
    app.dependency_overrides.clear()


@pytest.fixture
def client(client_factory):
    return client_factory()


def csrf_from(client: TestClient, path: str) -> str:
    """Sayfadaki gizli CSRF alanını okur (tarayıcının yaptığı gibi)."""
    html = client.get(path).text
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def register(client: TestClient, username="ali", password="sifre1234"):
    token = csrf_from(client, "/register")
    return client.post("/register", data={"username": username, "password": password, "csrf_token": token})


def login(client: TestClient, username="ali", password="sifre1234"):
    token = csrf_from(client, "/login")
    return client.post("/login", data={"username": username, "password": password, "csrf_token": token})


def create_league(client: TestClient, name="Kampüs Ligi"):
    token = csrf_from(client, "/leagues/new")
    return client.post("/leagues/new", data={"name": name, "csrf_token": token})
