"""Fikstür ve sonuçları seçili veri sağlayıcısından çekip veritabanına yazar.

Komut satırı:  python -m app.sync full | recent
  full:   dünden 7 gün sonrasına kadar
  recent: dün ve bugün

Sağlayıcıyı DATA_PROVIDER seçer (bkz. app/providers). api_football her gün için bir istek
atar (full 9, recent 2); football_data bütün aralığı tek istekte çeker. Gelen maçlar
api_id'ye göre eklenir ya da güncellenir (upsert).
"""

import logging
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from types import ModuleType

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock, providers
from app.models import ApiUsage, Match, SyncState
from app.providers import MatchData, ProviderError

log = logging.getLogger(__name__)

# API-Football ücretsiz planda günde 100 istek var; elle denemelere pay bırakmak için 80'de duruyoruz.
DAILY_LIMIT = 80

MODES = {"full": range(-1, 8), "recent": range(-1, 1)}  # bugüne göre gün farkları


@dataclass
class SyncResult:
    requests: int = 0
    added: int = 0
    updated: int = 0
    stopped: bool = False  # kota yüzünden yarıda kaldı mı


def dates_for(mode: str, today: date) -> list[date]:
    return [today + timedelta(days=d) for d in MODES[mode]]


def take_request(db: Session, today: date) -> bool:
    """Günlük sayaçtan bir istek düşer. Sınır aşılacaksa False döner ve sayaca dokunmaz."""
    usage = db.get(ApiUsage, today)
    if usage is None:
        usage = ApiUsage(day=today, requests=0)
        db.add(usage)
    if usage.requests + 1 > DAILY_LIMIT:
        return False
    usage.requests += 1
    db.commit()  # istek başarısız olsa da sayılır: API de onu sayar
    return True


def mark_success(db: Session, now: datetime) -> None:
    """Son başarılı çekme zamanını yazar (uygulama içi yedek çekme buna bakar)."""
    state = db.get(SyncState, 1)
    if state is None:
        state = SyncState(id=1)
        db.add(state)
    state.last_success_utc = now
    db.commit()


def upsert(db: Session, data: MatchData) -> str:
    """Tek bir maçı ekler ya da günceller. "added" ya da "updated" döner."""
    match = db.scalar(select(Match).where(Match.api_id == data.api_id))
    result = "updated"
    if match is None:
        match = Match(api_id=data.api_id)
        db.add(match)
        result = "added"
    for field, value in vars(data).items():
        setattr(match, field, value)
    return result


def sync(
    db: Session, client: httpx.Client, mode: str, now: datetime | None = None, provider: ModuleType | None = None
) -> SyncResult:
    provider = provider or providers.get()
    now = now or clock.now()
    today = now.date()  # API günleri UTC'ye göre; kota da UTC gece yarısı sıfırlanır
    result = SyncResult()
    for batch in provider.batches(dates_for(mode, today)):
        if not take_request(db, today):
            log.warning("Günlük %d istek sınırına ulaşıldı, çekme durduruldu (%s ve sonrası atlandı)", DAILY_LIMIT, batch)
            result.stopped = True
            break
        result.requests += 1
        for data in provider.fetch(client, batch):
            if upsert(db, data) == "added":
                result.added += 1
            else:
                result.updated += 1
        db.commit()
    if not result.stopped:
        mark_success(db, now)
    return result


def main(argv: list[str]) -> int:
    from app.db import SessionLocal, create_tables

    if len(argv) != 1 or argv[0] not in MODES:
        print("Kullanım: python -m app.sync full|recent")
        return 2
    provider = providers.get()
    if not provider.api_key():
        print(f"{provider.KEY_ENV} ortam değişkeni tanımlı değil.")
        return 1
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    create_tables()
    with SessionLocal() as db, provider.make_client(provider.api_key()) as client:
        try:
            result = sync(db, client, argv[0], provider=provider)
        except (httpx.HTTPError, ProviderError) as exc:
            log.error("Senkronizasyon başarısız: %s", exc)
            return 1
    print(f"{result.requests} istek · {result.added} yeni · {result.updated} güncellendi"
          + (" · kota sınırı yüzünden yarıda kaldı" if result.stopped else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
