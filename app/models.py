import secrets
from datetime import date, datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, TypeDecorator, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

# Karıştırılan karakterler (0/O, 1/I) çıkarıldı.
INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
INVITE_CODE_LENGTH = 8


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_invite_code() -> str:
    return "".join(secrets.choice(INVITE_ALPHABET) for _ in range(INVITE_CODE_LENGTH))


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(20), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class League(Base):
    __tablename__ = "leagues"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(30))
    invite_code: Mapped[str] = mapped_column(String(INVITE_CODE_LENGTH), unique=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    owner: Mapped[User] = relationship()
    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="league", order_by="Membership.joined_at, Membership.id"
    )


class Membership(Base):
    __tablename__ = "memberships"
    # Bir kullanıcı aynı lige iki kez üye olamaz (veritabanı düzeyinde garanti).
    __table_args__ = (UniqueConstraint("user_id", "league_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    league_id: Mapped[int] = mapped_column(ForeignKey("leagues.id"))
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship()
    league: Mapped[League] = relationship(back_populates="memberships")


# --- Maçlar ve tahminler -------------------------------------------------------

# Organizasyonlar, sayfada görünme sırasıyla.
COMPETITIONS = {
    "SL": "Süper Lig",
    "PL": "Premier League",
    "LL": "La Liga",
    "SA": "Serie A",
    "BL": "Bundesliga",
    "L1": "Ligue 1",
    "UCL": "Şampiyonlar Ligi",
}

# Maç durumları
NOT_STARTED, LIVE, FINISHED, POSTPONED, CANCELLED = "NS", "LIVE", "FT", "PST", "CANC"
STATUSES = (NOT_STARTED, LIVE, FINISHED, POSTPONED, CANCELLED)


class UTCDateTime(TypeDecorator):
    """SQLite saat dilimi bilgisini saklamaz. Yazarken UTC'ye çevirir, okurken UTC olarak işaretler.

    Böylece kodda her zaman saat dilimli (aware) tarihlerle çalışırız.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Saat dilimi olmayan tarih kaydedilemez.")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=timezone.utc) if value is not None else None


class Match(Base):
    __tablename__ = "matches"

    id: Mapped[int] = mapped_column(primary_key=True)
    api_id: Mapped[int] = mapped_column(unique=True)  # dış kaynaktaki maç numarası
    competition: Mapped[str] = mapped_column(String(5))
    home_team: Mapped[str] = mapped_column(String(50))
    away_team: Mapped[str] = mapped_column(String(50))
    kickoff_utc: Mapped[datetime] = mapped_column(UTCDateTime)
    status: Mapped[str] = mapped_column(String(5), default=NOT_STARTED)
    home_goals: Mapped[int | None]
    away_goals: Mapped[int | None]
    minute: Mapped[int | None]  # canlı maçta oynanan dakika, değilse boş
    home_logo: Mapped[str | None] = mapped_column(String(255))  # logo adresi, yoksa boş
    away_logo: Mapped[str | None] = mapped_column(String(255))

    def is_locked(self, now: datetime) -> bool:
        """Tahmin kaydedilemez/değiştirilemez mi? Maç başladıysa ya da durumu NS değilse evet."""
        return self.status != NOT_STARTED or now >= self.kickoff_utc

    def has_started(self, now: datetime) -> bool:
        """Başkalarının tahminleri bundan sonra görünür.

        Ertelenen (PST) ve iptal edilen (CANC) maç başlamış sayılmaz: saati geçse de tahminler
        gizli kalır (maç NS'ye dönüp tahminler yeniden değiştirilebilir olabilir).
        """
        if self.status in (POSTPONED, CANCELLED):
            return False
        return self.status in (LIVE, FINISHED) or now >= self.kickoff_utc

    @property
    def competition_name(self) -> str:
        return COMPETITIONS.get(self.competition, self.competition)


class Prediction(Base):
    __tablename__ = "predictions"
    # Tahmin kullanıcıya bağlıdır (lige değil): her maça bir tahmin, bütün liglerinde sayılır.
    __table_args__ = (UniqueConstraint("user_id", "match_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"))
    home_goals: Mapped[int]
    away_goals: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship()
    match: Mapped[Match] = relationship()


class ApiUsage(Base):
    """Dış API'ye o gün (UTC) kaç istek atıldığı. Kota aşılmasın diye tutulur."""

    __tablename__ = "api_usage"

    day: Mapped[date] = mapped_column(primary_key=True)
    requests: Mapped[int] = mapped_column(default=0)


class SyncState(Base):
    """Veri çekmenin durumu (tek satır, id=1): uygulama içi yedek çekme bunu okuyup karar verir."""

    __tablename__ = "sync_state"

    id: Mapped[int] = mapped_column(primary_key=True)
    last_success_utc: Mapped[datetime | None] = mapped_column(UTCDateTime)  # son başarılı çekme
    last_trigger_utc: Mapped[datetime | None] = mapped_column(UTCDateTime)  # yedeğin son tetiklenmesi
