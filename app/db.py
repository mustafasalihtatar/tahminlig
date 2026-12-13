from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app import config


class Base(DeclarativeBase):
    """Tüm modellerin ortak atası."""


def make_engine(url: str) -> Engine:
    # pool_pre_ping: havuzdaki bağlantıyı kullanmadan önce "SELECT 1" ile dener. Neon ücretsiz
    # planda boştayken bağlantıyı kapatır; uyandıktan sonra kopuk bağlantı hata vermesin diye.
    kwargs = {"pool_pre_ping": True}
    is_sqlite = url.startswith("sqlite")
    if is_sqlite:
        # FastAPI isteği farklı iş parçacıklarında çalıştırabilir.
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(url, **kwargs)
    if is_sqlite:
        # SQLite yabancı anahtar kontrolünü varsayılan olarak kapalı tutar; açıyoruz.
        @event.listens_for(engine, "connect")
        def _foreign_keys_on(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


engine = make_engine(config.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


def get_db():
    """Her istek için bir oturum açar, istek bitince kapatır."""
    with SessionLocal() as db:
        yield db


def create_tables() -> None:
    from app import models  # noqa: F401  (modellerin Base'e kaydolması için)

    Base.metadata.create_all(engine)

