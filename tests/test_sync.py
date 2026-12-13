"""Veri çekme testleri (api_football sağlayıcısı ve ortak upsert/kota). Ağa çıkılmaz: httpx.MockTransport sahte yanıtları tests/fixtures'tan verir."""

import copy
import json
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from app import clock, config
from app.admin import get_football_client
from app.main import app
from app.models import ApiUsage, Match, Prediction, User
from app.providers import ProviderError, api_football
from app.providers.api_football import STATUS_MAP
from app.seed import SAMPLE_COUNT, clear, seed
from app.sync import DAILY_LIMIT, dates_for, sync
from tests.conftest import register

NOW = datetime(2026, 12, 12, 16, 0, tzinfo=timezone.utc)  # Cumartesi 19:00 İstanbul
SAMPLE = json.loads((Path(__file__).parent / "fixtures" / "fixtures_response.json").read_text(encoding="utf-8"))


class FakeAPI:
    """Sahte API-Football: 12 Aralık için örnek yanıtı, diğer günler için boş liste döner."""

    def __init__(self):
        self.data = copy.deepcopy(SAMPLE)
        self.requested_dates = []
        self.keys = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        day = request.url.params["date"]
        self.requested_dates.append(day)
        self.keys.append(request.headers.get("x-apisports-key"))
        body = self.data if day == "2026-12-12" else {**self.data, "response": [], "results": 0}
        return httpx.Response(200, json=body, headers={"x-ratelimit-requests-remaining": "42"})

    def client(self) -> httpx.Client:
        return api_football.make_client("test-anahtari", transport=httpx.MockTransport(self.handler))

    def fixture(self, api_id: int) -> dict:
        return next(f for f in self.data["response"] if f["fixture"]["id"] == api_id)


@pytest.fixture
def api():
    return FakeAPI()


def run_sync(session_factory, api, mode="recent", now=NOW):
    with session_factory() as db, api.client() as client:
        return sync(db, client, mode, now, provider=api_football)


def matches_by_api_id(session_factory) -> dict[int, Match]:
    with session_factory() as db:
        return {m.api_id: m for m in db.scalars(select(Match))}


def usage(session_factory, day=NOW.date()) -> int:
    with session_factory() as db:
        row = db.get(ApiUsage, day)
        return row.requests if row else 0


# --- Tarihler ve durum eşlemesi ------------------------------------------------


def test_dates_for_modes():
    today = date(2026, 12, 12)
    full = dates_for("full", today)
    assert len(full) == 9 and full[0] == date(2026, 12, 11) and full[-1] == date(2026, 12, 19)
    assert dates_for("recent", today) == [date(2026, 12, 11), date(2026, 12, 12)]


@pytest.mark.parametrize("api_status, ours", [
    ("NS", "NS"), ("TBD", "NS"),
    ("1H", "LIVE"), ("HT", "LIVE"), ("2H", "LIVE"), ("ET", "LIVE"), ("BT", "LIVE"), ("P", "LIVE"),
    ("LIVE", "LIVE"), ("INT", "LIVE"),
    ("FT", "FT"), ("AET", "FT"), ("PEN", "FT"),
    ("PST", "PST"),
    ("CANC", "CANC"), ("ABD", "CANC"), ("AWD", "CANC"), ("WO", "CANC"),
])
def test_status_mapping(api_status, ours):
    assert STATUS_MAP[api_status] == ours


# --- Çekme ve upsert -------------------------------------------------------------


def test_sync_adds_matches_of_our_leagues_only(session_factory, api):
    result = run_sync(session_factory, api, "recent")

    assert api.requested_dates == ["2026-12-11", "2026-12-12"]
    assert set(api.keys) == {"test-anahtari"}  # anahtar başlıkta gidiyor
    assert (result.requests, result.added, result.updated, result.stopped) == (2, 5, 0, False)
    matches = matches_by_api_id(session_factory)
    assert set(matches) == {1001, 1002, 1003, 1004, 1005}  # 1006 (Yunanistan ligi) süzüldü


def test_sync_maps_fields(session_factory, api):
    run_sync(session_factory, api)
    m = matches_by_api_id(session_factory)

    gs = m[1001]
    assert (gs.competition, gs.home_team, gs.away_team, gs.status) == ("SL", "Galatasaray", "Fenerbahçe", "NS")
    assert gs.kickoff_utc == datetime(2026, 12, 12, 17, 0, tzinfo=timezone.utc)
    assert gs.home_logo == "https://media.api-sports.io/football/teams/645.png"
    assert (gs.home_goals, gs.away_goals, gs.minute) == (None, None, None)

    live = m[1002]
    assert (live.status, live.minute, live.home_goals, live.away_goals) == ("LIVE", 67, 1, 0)  # fulltime boş -> goals

    aet = m[1003]
    assert (aet.competition, aet.status, aet.home_goals, aet.away_goals) == ("UCL", "FT", 1, 1)  # uzatma sayılmaz

    assert (m[1004].status, m[1004].home_logo, m[1004].away_logo) == ("PST", None, None)  # boş logo
    assert (m[1005].status, m[1005].minute) == ("CANC", None)


def test_sync_updates_existing_match(session_factory, api):
    run_sync(session_factory, api)
    first_id = matches_by_api_id(session_factory)[1002].id

    f = api.fixture(1002)
    f["fixture"]["status"] = {"long": "Match Finished", "short": "FT", "elapsed": 90, "extra": None}
    f["fixture"]["date"] = "2026-12-12T15:30:00+00:00"
    f["teams"]["home"]["name"] = "Man City"
    f["goals"] = {"home": 2, "away": 1}
    f["score"]["fulltime"] = {"home": 2, "away": 1}
    result = run_sync(session_factory, api)

    assert (result.added, result.updated) == (0, 5)
    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Match)) == 5  # kopya oluşmadı
    m = matches_by_api_id(session_factory)[1002]
    assert m.id == first_id
    assert (m.home_team, m.status, m.minute, m.home_goals, m.away_goals) == ("Man City", "FT", None, 2, 1)
    assert m.kickoff_utc == datetime(2026, 12, 12, 15, 30, tzinfo=timezone.utc)


def test_unknown_status_is_skipped(session_factory, api):
    api.fixture(1001)["fixture"]["status"]["short"] = "SUSP"
    result = run_sync(session_factory, api)
    assert result.added == 4
    assert 1001 not in matches_by_api_id(session_factory)


def test_api_error_message_raises(session_factory, api):
    api.data["errors"] = {"token": "Error/Missing application key"}
    with pytest.raises(ProviderError):
        run_sync(session_factory, api)


# --- Günlük kota ----------------------------------------------------------------


def test_request_counter_is_kept_per_day(session_factory, api):
    run_sync(session_factory, api, "recent")
    run_sync(session_factory, api, "full")
    assert usage(session_factory) == 11
    assert usage(session_factory, date(2026, 12, 13)) == 0


def test_quota_stops_sync(session_factory, api):
    with session_factory() as db:
        db.add(ApiUsage(day=NOW.date(), requests=DAILY_LIMIT - 1))
        db.commit()

    result = run_sync(session_factory, api, "full")
    assert (result.requests, result.stopped) == (1, True)
    assert usage(session_factory) == DAILY_LIMIT

    result = run_sync(session_factory, api, "recent")
    assert (result.requests, result.stopped) == (0, True)
    assert api.requested_dates == ["2026-12-11"]  # sınırdan sonra hiç istek atılmadı


# --- /admin/sync ----------------------------------------------------------------


@pytest.fixture
def admin_client(client, api, monkeypatch):
    monkeypatch.setattr(config, "SYNC_TOKEN", "dogru-token")
    monkeypatch.setattr(config, "DATA_PROVIDER", "api_football")
    monkeypatch.setattr(config, "FOOTBALL_API_KEY", "test-anahtari")
    monkeypatch.setattr(clock, "now", lambda: NOW)

    def fake_client():
        with api.client() as c:
            yield c

    app.dependency_overrides[get_football_client] = fake_client
    return client  # conftest, test bitince dependency_overrides'ı temizler


@pytest.mark.parametrize("headers", [
    {},
    {"Authorization": "Bearer yanlis-token"},
    {"Authorization": "dogru-token"},  # "Bearer " öneki yok
    {"Authorization": "Basic dogru-token"},
])
def test_admin_sync_rejects_missing_or_wrong_token(admin_client, api, headers):
    response = admin_client.post("/admin/sync?mode=recent", headers=headers)
    assert response.status_code == 401
    assert api.requested_dates == []  # API'ye hiç gidilmedi


def test_admin_sync_is_closed_when_token_not_configured(admin_client, api, monkeypatch):
    monkeypatch.setattr(config, "SYNC_TOKEN", "")
    response = admin_client.post("/admin/sync", headers={"Authorization": "Bearer "})
    assert response.status_code == 401


def test_admin_sync_with_correct_token(admin_client, session_factory):
    response = admin_client.post("/admin/sync?mode=recent", headers={"Authorization": "Bearer dogru-token"})
    assert response.status_code == 200
    assert response.json() == {"mode": "recent", "requests": 2, "added": 5, "updated": 0, "stopped": False}
    assert len(matches_by_api_id(session_factory)) == 5


def test_admin_sync_rejects_bad_mode(admin_client):
    response = admin_client.post("/admin/sync?mode=hepsi", headers={"Authorization": "Bearer dogru-token"})
    assert response.status_code == 400


def test_admin_sync_reports_api_failure(admin_client, api):
    api.data["errors"] = {"requests": "You have reached the request limit for the day"}
    response = admin_client.post("/admin/sync", headers={"Authorization": "Bearer dogru-token"})
    assert response.status_code == 502


# --- Sayfa: logo ve dakika ---------------------------------------------------------


def test_matches_page_shows_logo_and_live_minute(admin_client, session_factory):
    admin_client.post("/admin/sync", headers={"Authorization": "Bearer dogru-token"})
    register(admin_client)
    html = admin_client.get("/matches").text
    assert '<img class="crest crest-img" src="https://media.api-sports.io/football/teams/50.png" alt="" loading="lazy"' in html
    assert "67&#39;" in html or "67'" in html
    assert '<span class="crest' in html  # logosu olmayan Barcelona kısaltmayla


# --- Örnek veriyi silme -------------------------------------------------------------


def test_seed_clear_removes_only_sample_matches(client, session_factory, api):
    run_sync(session_factory, api)  # 5 gerçek maç
    register(client)
    with session_factory() as db:
        seed(db, NOW)
        user_id = db.scalar(select(User.id))
        sample = db.scalar(select(Match).where(Match.api_id >= 900_001))
        db.add(Prediction(user_id=user_id, match_id=sample.id, home_goals=1, away_goals=0))
        db.commit()

        assert clear(db) == SAMPLE_COUNT
        assert {m.api_id for m in db.scalars(select(Match))} == {1001, 1002, 1003, 1004, 1005}
        assert db.scalar(select(func.count()).select_from(Prediction)) == 0
