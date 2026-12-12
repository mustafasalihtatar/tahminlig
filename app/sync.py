"""Fikstür ve sonuçları API-Football'dan çekip veritabanına yazar.

Komut satırı:  python -m app.sync full | recent
  full:   dünden 7 gün sonrasına kadar (9 istek)
  recent: dün ve bugün (2 istek)

Her tarih için bir istek atılır, gelen maçlar bizim liglerimize göre süzülür ve
api_id'ye göre eklenir ya da güncellenir (upsert).
"""

import logging
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock, config, football_api
from app.models import CANCELLED, FINISHED, LIVE, NOT_STARTED, POSTPONED, ApiUsage, Match

log = logging.getLogger(__name__)

# API'deki lig numarası -> bizim organizasyon kodumuz
LEAGUES = {39: "PL", 140: "LL", 135: "SA", 78: "BL", 61: "L1", 203: "SL", 2: "UCL"}

# API'deki kısa durum -> bizim durumumuz
STATUS_MAP = {
    **dict.fromkeys(["NS", "TBD"], NOT_STARTED),
    **dict.fromkeys(["1H", "HT", "2H", "ET", "BT", "P", "LIVE", "INT"], LIVE),
    **dict.fromkeys(["FT", "AET", "PEN"], FINISHED),
    "PST": POSTPONED,
    **dict.fromkeys(["CANC", "ABD", "AWD", "WO"], CANCELLED),
}

# Ücretsiz planda günde 100 istek var; elle denemelere pay bırakmak için 80'de duruyoruz.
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


def safe_logo(url) -> str | None:
    """Yalnızca https adreslerini kabul eder."""
    return url if isinstance(url, str) and url.startswith("https://") else None


def score_of(item: dict) -> tuple[int | None, int | None]:
    """90 dakika skoru (uzatma ve penaltı hariç). O yoksa (ör. canlı maç) anlık skor."""
    fulltime = item["score"]["fulltime"]
    if fulltime["home"] is not None and fulltime["away"] is not None:
        return fulltime["home"], fulltime["away"]
    return item["goals"]["home"], item["goals"]["away"]


def upsert(db: Session, item: dict) -> str | None:
    """Tek bir maçı ekler ya da günceller. "added", "updated" ya da atlandıysa None döner."""
    fixture, teams = item["fixture"], item["teams"]
    status = STATUS_MAP.get(fixture["status"]["short"])
    if status is None:
        log.warning("Bilinmeyen maç durumu %r (maç %s), atlandı", fixture["status"]["short"], fixture["id"])
        return None

    match = db.scalar(select(Match).where(Match.api_id == fixture["id"]))
    result = "updated"
    if match is None:
        match = Match(api_id=fixture["id"], competition=LEAGUES[item["league"]["id"]])
        db.add(match)
        result = "added"

    match.home_team = teams["home"]["name"]
    match.away_team = teams["away"]["name"]
    match.home_logo = safe_logo(teams["home"].get("logo"))
    match.away_logo = safe_logo(teams["away"].get("logo"))
    match.kickoff_utc = datetime.fromisoformat(fixture["date"])
    match.status = status
    match.minute = fixture["status"].get("elapsed") if status == LIVE else None
    match.home_goals, match.away_goals = score_of(item)
    return result


def sync(db: Session, client: httpx.Client, mode: str, now: datetime | None = None) -> SyncResult:
    now = now or clock.now()
    today = now.date()  # API günleri UTC'ye göre; kota da UTC gece yarısı sıfırlanır
    result = SyncResult()
    for day in dates_for(mode, today):
        if not take_request(db, today):
            log.warning("Günlük %d istek sınırına ulaşıldı, çekme durduruldu (%s ve sonrası atlandı)", DAILY_LIMIT, day)
            result.stopped = True
            break
        result.requests += 1
        for item in football_api.fixtures_on(client, day):
            if item["league"]["id"] not in LEAGUES:
                continue
            outcome = upsert(db, item)
            if outcome == "added":
                result.added += 1
            elif outcome == "updated":
                result.updated += 1
        db.commit()
    return result


def main(argv: list[str]) -> int:
    from app.db import SessionLocal, create_tables

    if len(argv) != 1 or argv[0] not in MODES:
        print("Kullanım: python -m app.sync full|recent")
        return 2
    if not config.FOOTBALL_API_KEY:
        print("FOOTBALL_API_KEY ortam değişkeni tanımlı değil.")
        return 1
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    create_tables()
    with SessionLocal() as db, football_api.make_client(config.FOOTBALL_API_KEY) as client:
        try:
            result = sync(db, client, argv[0])
        except (httpx.HTTPError, football_api.FootballAPIError) as exc:
            log.error("Senkronizasyon başarısız: %s", exc)
            return 1
    print(f"{result.requests} istek · {result.added} yeni · {result.updated} güncellendi"
          + (" · kota sınırı yüzünden yarıda kaldı" if result.stopped else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
