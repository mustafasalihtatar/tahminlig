"""API-Football (api-sports.io) sağlayıcısı.

Her tarih için bir istek atılır (/fixtures?date=...). Ücretsiz planda günde 100 istek var.
Anahtar yalnızca istek başlığında gider; hiçbir yere yazdırılmaz.
"""

import logging
from datetime import date, datetime

import httpx

from app import config
from app.models import CANCELLED, FINISHED, LIVE, NOT_STARTED, POSTPONED
from app.providers import MatchData, ProviderError, safe_logo

BASE_URL = "https://v3.football.api-sports.io"
TIMEOUT = 10  # saniye
KEY_ENV = "FOOTBALL_API_KEY"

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


def api_key() -> str:
    return config.FOOTBALL_API_KEY


def make_client(api_key: str, transport: httpx.BaseTransport | None = None) -> httpx.Client:
    # transport: testlerde ağa çıkmamak için httpx.MockTransport verilir.
    return httpx.Client(
        base_url=BASE_URL, headers={"x-apisports-key": api_key}, timeout=TIMEOUT, transport=transport
    )


def batches(days: list[date]) -> list[date]:
    """Her gün ayrı bir istek."""
    return list(days)


def fixtures_on(client: httpx.Client, day: date) -> list[dict]:
    """O günün (UTC) bütün maçları, API'nin ham biçiminde."""
    response = client.get("/fixtures", params={"date": day.isoformat()})
    log.info("API-Football %s: kalan günlük kota %s", day, response.headers.get("x-ratelimit-requests-remaining", "?"))
    response.raise_for_status()
    data = response.json()
    # API, hatada da 200 döner; hata "errors" alanında gelir.
    if data.get("errors"):
        raise ProviderError(str(data["errors"]))
    return data.get("response", [])


def score_of(item: dict) -> tuple[int | None, int | None]:
    """90 dakika skoru (uzatma ve penaltı hariç). O yoksa (ör. canlı maç) anlık skor."""
    fulltime = item["score"]["fulltime"]
    if fulltime["home"] is not None and fulltime["away"] is not None:
        return fulltime["home"], fulltime["away"]
    return item["goals"]["home"], item["goals"]["away"]


def to_match(item: dict) -> MatchData | None:
    """Ham maçı bizim biçimimize çevirir. Bizim ligimiz değilse ya da durum bilinmiyorsa None."""
    fixture, teams = item["fixture"], item["teams"]
    competition = LEAGUES.get(item["league"]["id"])
    if competition is None:
        return None
    status = STATUS_MAP.get(fixture["status"]["short"])
    if status is None:
        log.warning("Bilinmeyen maç durumu %r (maç %s), atlandı", fixture["status"]["short"], fixture["id"])
        return None
    home_goals, away_goals = score_of(item)
    return MatchData(
        api_id=fixture["id"],
        competition=competition,
        home_team=teams["home"]["name"],
        away_team=teams["away"]["name"],
        home_logo=safe_logo(teams["home"].get("logo")),
        away_logo=safe_logo(teams["away"].get("logo")),
        kickoff_utc=datetime.fromisoformat(fixture["date"]),
        status=status,
        minute=fixture["status"].get("elapsed") if status == LIVE else None,
        home_goals=home_goals,
        away_goals=away_goals,
    )


def fetch(client: httpx.Client, day: date) -> list[MatchData]:
    return [m for m in map(to_match, fixtures_on(client, day)) if m is not None]
