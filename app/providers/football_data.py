"""football-data.org (v4) sağlayıcısı. API-Football askıdayken geçici ikinci kaynak.

Bütün tarih aralığı tek istekte çekilir (/matches?dateFrom=...&dateTo=...). Ücretsiz
planda dakikada 10 istek sınırı var; bir çekme yalnızca 1 istek attığı için sınıra uyar.
Süper Lig bu kaynakta yok. Anahtar yalnızca X-Auth-Token başlığında gider.
"""

import logging
from datetime import date, datetime, timedelta

import httpx

from app import config
from app.models import CANCELLED, FINISHED, LIVE, NOT_STARTED, POSTPONED
from app.providers import MatchData, ProviderError, safe_logo

BASE_URL = "https://api.football-data.org/v4"
TIMEOUT = 10  # saniye
KEY_ENV = "FOOTBALL_DATA_KEY"

# Bu kaynağın maç numaraları API-Football'unkilerle çakışmasın diye üstüne eklenir:
# football-data 558805 -> api_id 1_000_558_805.
ID_OFFSET = 1_000_000_000

log = logging.getLogger(__name__)

# API'deki organizasyon kodu -> bizim kodumuz
COMPETITIONS = {"PL": "PL", "PD": "LL", "SA": "SA", "BL1": "BL", "FL1": "L1", "CL": "UCL"}

STATUS_MAP = {
    **dict.fromkeys(["SCHEDULED", "TIMED"], NOT_STARTED),
    **dict.fromkeys(["IN_PLAY", "PAUSED"], LIVE),
    "FINISHED": FINISHED,
    **dict.fromkeys(["POSTPONED", "SUSPENDED"], POSTPONED),
    "CANCELLED": CANCELLED,
}


def api_key() -> str:
    return config.FOOTBALL_DATA_KEY


def make_client(api_key: str, transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(base_url=BASE_URL, headers={"X-Auth-Token": api_key}, timeout=TIMEOUT, transport=transport)


def batches(days: list[date]) -> list[tuple[date, date]]:
    """Bütün aralık tek istek: (ilk gün, son gün)."""
    return [(min(days), max(days))]


def matches_between(client: httpx.Client, first: date, last: date) -> list[dict]:
    """İki tarih (dahil) arasındaki bütün maçlar, API'nin ham biçiminde."""
    # dateTo dışlayıcıdır: dateTo=14 verilince 14'ündeki maçlar gelmez. Bu yüzden +1 gün.
    params = {"dateFrom": first.isoformat(), "dateTo": (last + timedelta(days=1)).isoformat()}
    response = client.get("/matches", params=params)
    log.info("football-data %s..%s: bu dakika kalan istek %s",
             first, last, response.headers.get("x-requests-available-minute", "?"))
    if response.status_code >= 400:
        # Hata gövdesi: {"message": "...", "errorCode": 400}. 429 = dakikalık sınır aşıldı.
        try:
            message = response.json().get("message", "")
        except ValueError:
            message = ""
        raise ProviderError(f"HTTP {response.status_code}: {message}")
    return response.json().get("matches", [])


def score_of(item: dict) -> tuple[int | None, int | None]:
    """Skor score.fullTime'dan. Uzatmaya giden maçta fullTime uzatmayı da içerir; o zaman
    API'nin verdiği regularTime (90 dakika) alınır, API-Football tarafıyla aynı kural."""
    score = item["score"]
    goals = score.get("regularTime") or score["fullTime"]
    return goals["home"], goals["away"]


def to_match(item: dict) -> MatchData | None:
    """Ham maçı bizim biçimimize çevirir. Bizim organizasyonumuz değilse, durum bilinmiyorsa
    ya da takımlar henüz belli değilse (ör. eleme turu kuraya bağlı) None."""
    competition = COMPETITIONS.get(item["competition"]["code"])
    if competition is None:
        return None
    status = STATUS_MAP.get(item["status"])
    if status is None:
        log.warning("Bilinmeyen maç durumu %r (maç %s), atlandı", item["status"], item["id"])
        return None
    home, away = item["homeTeam"], item["awayTeam"]
    if not home.get("name") or not away.get("name"):
        return None
    home_goals, away_goals = score_of(item)
    minute = item.get("minute")
    return MatchData(
        api_id=ID_OFFSET + item["id"],
        competition=competition,
        home_team=home.get("shortName") or home["name"],  # "Lazio", "SS Lazio" yerine
        away_team=away.get("shortName") or away["name"],
        home_logo=safe_logo(home.get("crest")),
        away_logo=safe_logo(away.get("crest")),
        kickoff_utc=datetime.fromisoformat(item["utcDate"]),
        status=status,
        minute=minute if status == LIVE and isinstance(minute, int) else None,
        home_goals=home_goals,
        away_goals=away_goals,
    )


def fetch(client: httpx.Client, batch: tuple[date, date]) -> list[MatchData]:
    return [m for m in map(to_match, matches_between(client, *batch)) if m is not None]
