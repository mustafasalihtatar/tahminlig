"""Uygulama içi yedek çekme: ne zaman tetiklenir, ne zaman tetiklenmez. Ağ yok, sağlayıcı sahte."""

import threading
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app import clock, providers, refresh
from app.models import Match, SyncState
from app.providers import MatchData
from app.refresh import fetch_recent as real_fetch_recent  # conftest'teki sahte onun yerine geçmeden önce alınır
from tests.conftest import create_league, register

NOW = datetime(2026, 12, 13, 15, 0, tzinfo=timezone.utc)


@pytest.fixture
def now(monkeypatch):
    class Clock:
        value = NOW

    c = Clock()
    monkeypatch.setattr(clock, "now", lambda: c.value)
    return c


@pytest.fixture
def calls(monkeypatch):
    """Arka plan çekmesinin kaç kez çağrıldığını sayar (gerçekte bir şey çekmez)."""
    log = []
    monkeypatch.setattr(refresh, "fetch_recent", lambda engine: log.append(engine))
    return log


def add_match(session_factory, kickoff, status="NS", api_id=1):
    with session_factory() as db:
        db.add(Match(api_id=api_id, competition="SL", home_team="A", away_team="B", kickoff_utc=kickoff, status=status))
        db.commit()


def set_state(session_factory, last_success=None, last_trigger=None):
    with session_factory() as db:
        db.merge(SyncState(id=1, last_success_utc=last_success, last_trigger_utc=last_trigger))
        db.commit()


def state(session_factory):
    with session_factory() as db:
        return db.get(SyncState, 1)


def logged_in(client_factory):
    client = client_factory()
    register(client, "ali")
    create_league(client)
    return client


def test_triggers_when_overdue_match_and_last_sync_is_old(client_factory, session_factory, now, calls):
    client = logged_in(client_factory)
    add_match(session_factory, NOW - timedelta(minutes=111))  # 110 dakikayı geçti, hâlâ NS
    set_state(session_factory, last_success=NOW - timedelta(minutes=21))
    assert client.get("/matches").status_code == 200
    assert len(calls) == 1
    assert state(session_factory).last_trigger_utc == NOW


def test_triggers_on_league_page_too(client_factory, session_factory, now, calls):
    client = logged_in(client_factory)
    add_match(session_factory, NOW - timedelta(minutes=150), status="LIVE")
    assert client.get("/leagues/1").status_code == 200  # hiç çekme yapılmamış: eski sayılır
    assert len(calls) == 1


def test_does_not_trigger_before_20_minutes_since_last_sync(client_factory, session_factory, now, calls):
    client = logged_in(client_factory)
    add_match(session_factory, NOW - timedelta(minutes=150))
    set_state(session_factory, last_success=NOW - timedelta(minutes=19))
    client.get("/matches")
    client.get("/leagues/1")
    assert calls == []


def test_does_not_trigger_without_overdue_match(client_factory, session_factory, now, calls):
    client = logged_in(client_factory)
    add_match(session_factory, NOW - timedelta(minutes=109), api_id=1)  # henüz erken
    add_match(session_factory, NOW - timedelta(hours=3), status="FT", api_id=2)  # bitmiş
    add_match(session_factory, NOW - timedelta(hours=3), status="PST", api_id=3)  # ertelenmiş
    add_match(session_factory, NOW - timedelta(hours=3), status="CANC", api_id=4)  # iptal
    add_match(session_factory, NOW + timedelta(hours=1), api_id=5)  # gelecek
    add_match(session_factory, NOW - timedelta(days=3), api_id=6)  # "recent" kapsamının dışı
    set_state(session_factory, last_success=NOW - timedelta(hours=2))
    client.get("/matches")
    assert calls == []


def test_trigger_at_most_once_per_20_minutes(client_factory, session_factory, now, calls):
    client = logged_in(client_factory)
    add_match(session_factory, NOW - timedelta(minutes=150))
    client.get("/matches")
    client.get("/matches")  # çekme başarısız olmuş/sürüyor olsa bile hemen tekrar tetiklenmez
    assert len(calls) == 1
    now.value = NOW + timedelta(minutes=21)
    client.get("/matches")
    assert len(calls) == 2


def test_fetch_recent_runs_sync_and_records_success(session_factory, monkeypatch):
    seen = []
    data = MatchData(
        api_id=9, competition="SL", home_team="A", away_team="B", home_logo=None, away_logo=None,
        kickoff_utc=NOW - timedelta(hours=3), status="FT", minute=None, home_goals=2, away_goals=1,
    )
    fake = SimpleNamespace(
        KEY_ENV="X", api_key=lambda: "sahte", make_client=lambda key: nullcontext("istemci"),
        batches=lambda days: ["gün"], fetch=lambda client, batch: seen.append(client) or [data],
    )
    monkeypatch.setattr(providers, "get", lambda name=None: fake)
    with session_factory() as db:
        engine = db.get_bind()
    real_fetch_recent(engine)
    assert seen == ["istemci"]
    assert state(session_factory).last_success_utc is not None
    with session_factory() as db:
        assert db.scalar(select(Match.status).where(Match.api_id == 9)) == "FT"


def test_fetch_recent_does_not_run_twice_at_once(session_factory, monkeypatch):
    seen = []
    fake = SimpleNamespace(
        KEY_ENV="X", api_key=lambda: "sahte", make_client=lambda key: nullcontext(None),
        batches=lambda days: ["gün"], fetch=lambda client, batch: seen.append(1) or [],
    )
    monkeypatch.setattr(providers, "get", lambda name=None: fake)
    with session_factory() as db:
        engine = db.get_bind()
    assert refresh._running.acquire(blocking=False)  # bir çekme sürüyormuş gibi
    try:
        t = threading.Thread(target=real_fetch_recent, args=(engine,))
        t.start()
        t.join()
    finally:
        refresh._running.release()
    assert seen == []
    real_fetch_recent(engine)  # kilit bırakılınca çalışır
    assert seen == [1]
