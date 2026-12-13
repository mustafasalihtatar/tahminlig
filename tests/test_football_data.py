"""football_data sağlayıcısının testleri. Ağa çıkılmaz: MockTransport örnek yanıtı tests/fixtures'tan verir."""

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from app import config, providers
from app.models import Match
from app.providers import ProviderError, api_football, football_data
from app.providers.football_data import ID_OFFSET, STATUS_MAP
from app.sync import sync

NOW = datetime(2026, 12, 12, 16, 0, tzinfo=timezone.utc)
SAMPLE = json.loads((Path(__file__).parent / "fixtures" / "football_data_response.json").read_text(encoding="utf-8"))


class FakeFootballData:
    def __init__(self):
        self.data = copy.deepcopy(SAMPLE)
        self.requests: list[httpx.Request] = []
        self.status_code = 200

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status_code, json=self.data, headers={"x-requests-available-minute": "9"})

    def client(self) -> httpx.Client:
        return football_data.make_client("test-anahtari", transport=httpx.MockTransport(self.handler))

    def match(self, fd_id: int) -> dict:
        return next(m for m in self.data["matches"] if m["id"] == fd_id)


@pytest.fixture
def api():
    return FakeFootballData()


def run_sync(session_factory, api, mode="recent"):
    with session_factory() as db, api.client() as client:
        return sync(db, client, mode, NOW, provider=football_data)


def stored(session_factory) -> dict[int, Match]:
    """football-data numarasına göre (ofset çıkarılmış) kayıtlı maçlar."""
    with session_factory() as db:
        return {m.api_id - ID_OFFSET: m for m in db.scalars(select(Match)) if m.api_id >= ID_OFFSET}


# --- Seçim ve durum eşlemesi ------------------------------------------------------


def test_data_provider_selects_module(monkeypatch):
    monkeypatch.setattr(config, "DATA_PROVIDER", "api_football")
    assert providers.get() is api_football
    monkeypatch.setattr(config, "DATA_PROVIDER", "football_data")
    assert providers.get() is football_data
    with pytest.raises(ValueError):
        providers.get("baska")


@pytest.mark.parametrize("api_status, ours", [
    ("SCHEDULED", "NS"), ("TIMED", "NS"),
    ("IN_PLAY", "LIVE"), ("PAUSED", "LIVE"),
    ("FINISHED", "FT"),
    ("POSTPONED", "PST"), ("SUSPENDED", "PST"),
    ("CANCELLED", "CANC"),
])
def test_status_mapping(api_status, ours):
    assert STATUS_MAP[api_status] == ours


# --- İstek ------------------------------------------------------------------------


@pytest.mark.parametrize("mode, date_to", [("recent", "2026-12-13"), ("full", "2026-12-20")])
def test_whole_range_is_one_request(session_factory, api, mode, date_to):
    result = run_sync(session_factory, api, mode)

    assert result.requests == 1 and len(api.requests) == 1
    request = api.requests[0]
    assert request.url.path == "/v4/matches"
    # dateTo dışlayıcı: son gün (bugün ya da +7) + 1
    assert dict(request.url.params) == {"dateFrom": "2026-12-11", "dateTo": date_to}
    assert request.headers["X-Auth-Token"] == "test-anahtari"


def test_http_error_raises_with_message(session_factory, api):
    api.status_code = 429
    api.data = {"message": "You reached your request limit.", "errorCode": 429}
    with pytest.raises(ProviderError, match="429"):
        run_sync(session_factory, api)


# --- Eşleme ve upsert ------------------------------------------------------------------


def test_sync_maps_fields(session_factory, api):
    result = run_sync(session_factory, api)
    assert (result.added, result.updated) == (6, 0)  # DED süzüldü, takımları belli olmayan CL maçı atlandı
    m = stored(session_factory)
    assert set(m) == {1002, 2002, 2003, 2004, 2005, 2006}

    ars = m[1002]
    assert (ars.competition, ars.home_team, ars.away_team, ars.status) == ("PL", "Arsenal", "Chelsea", "NS")
    assert ars.kickoff_utc == datetime(2026, 12, 12, 17, 30, tzinfo=timezone.utc)
    assert ars.home_logo == "https://crests.football-data.org/57.png"
    assert (ars.home_goals, ars.away_goals, ars.minute) == (None, None, None)

    assert (m[2002].competition, m[2002].status, m[2002].minute, m[2002].home_goals, m[2002].away_goals) == ("LL", "LIVE", 55, 1, 0)
    assert (m[2003].competition, m[2003].status, m[2003].home_goals, m[2003].away_goals) == ("UCL", "FT", 1, 1)  # uzatma sayılmaz
    assert (m[2004].competition, m[2004].status, m[2004].home_logo, m[2004].away_logo) == ("SA", "PST", None, None)  # null, http
    assert (m[2005].competition, m[2005].status) == ("BL", "CANC")
    assert (m[2006].competition, m[2006].status, m[2006].minute, m[2006].home_goals) == ("L1", "LIVE", None, 0)  # dakika yok


def test_sync_updates_existing_match(session_factory, api):
    run_sync(session_factory, api)
    first_id = stored(session_factory)[2002].id

    live = api.match(2002)
    live["status"] = "FINISHED"
    live.pop("minute")
    live["score"]["fullTime"] = {"home": 2, "away": 1}
    result = run_sync(session_factory, api)

    assert (result.added, result.updated) == (0, 6)
    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Match)) == 6  # kopya oluşmadı
    m = stored(session_factory)[2002]
    assert m.id == first_id
    assert (m.status, m.minute, m.home_goals, m.away_goals) == ("FT", None, 2, 1)


def test_unknown_status_is_skipped(session_factory, api):
    api.match(1002)["status"] = "AWARDED"
    assert run_sync(session_factory, api).added == 5
    assert 1002 not in stored(session_factory)


def test_ids_do_not_clash_with_api_football(session_factory, api):
    """API-Football'daki 1002 numaralı maç ile football-data'daki 1002 ayrı satırlar."""
    with session_factory() as db:
        db.add(Match(api_id=1002, competition="SL", home_team="Galatasaray", away_team="Fenerbahçe",
                     kickoff_utc=NOW, status="NS"))
        db.commit()

    run_sync(session_factory, api)
    with session_factory() as db:
        gs = db.scalar(select(Match).where(Match.api_id == 1002))
        ars = db.scalar(select(Match).where(Match.api_id == ID_OFFSET + 1002))
    assert gs.home_team == "Galatasaray"  # üzerine yazılmadı
    assert ars.home_team == "Arsenal"
