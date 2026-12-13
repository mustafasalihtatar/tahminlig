from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app import clock, standings
from app.models import League, Match, Membership, Prediction, User
from app.seed import SAMPLE_COUNT, seed
from tests.conftest import create_league, csrf_from, register

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)  # Cumartesi 15:00 İstanbul


@pytest.fixture
def now(monkeypatch):
    """Uygulamanın "şimdi"sini sabitler. Testte zamanı ilerletmek için: now.set(yeni_zaman)."""

    class Clock:
        value = NOW

        def set(self, value):
            self.value = value

    c = Clock()
    monkeypatch.setattr(clock, "now", lambda: c.value)
    return c


def add_match(session_factory, kickoff, status="NS", home_goals=None, away_goals=None, api_id=None) -> int:
    with session_factory() as db:
        api_id = api_id or (db.scalar(select(func.count()).select_from(Match)) + 1)
        match = Match(
            api_id=api_id, competition="SL", home_team="Galatasaray", away_team="Fenerbahçe",
            kickoff_utc=kickoff, status=status, home_goals=home_goals, away_goals=away_goals,
        )
        db.add(match)
        db.commit()
        return match.id


def add_prediction(session_factory, username, match_id, home, away):
    with session_factory() as db:
        user_id = db.scalar(select(User.id).where(User.username == username))
        db.add(Prediction(user_id=user_id, match_id=match_id, home_goals=home, away_goals=away))
        db.commit()


def predict(client, match_id, home, away):
    token = csrf_from(client, "/matches")
    return client.post(
        f"/matches/{match_id}/predict",
        data={"home_goals": str(home), "away_goals": str(away), "csrf_token": token},
    )


def saved(session_factory):
    with session_factory() as db:
        return [(p.home_goals, p.away_goals) for p in db.scalars(select(Prediction))]


# --- Kilit -------------------------------------------------------------------


def test_prediction_accepted_one_minute_before_kickoff(client, session_factory, now):
    register(client)
    match_id = add_match(session_factory, NOW + timedelta(minutes=1))
    response = predict(client, match_id, 2, 1)
    assert response.status_code == 303
    assert saved(session_factory) == [(2, 1)]

    # Güncelleme de kabul (aynı satır güncellenir, yeni satır açılmaz).
    assert predict(client, match_id, 0, 0).status_code == 303
    assert saved(session_factory) == [(0, 0)]


def test_prediction_rejected_after_kickoff(client, session_factory, now):
    register(client)
    match_id = add_match(session_factory, NOW + timedelta(minutes=1))
    assert predict(client, match_id, 2, 1).status_code == 303

    now.set(NOW + timedelta(minutes=1))  # tam başlama anı
    assert predict(client, match_id, 3, 3).status_code == 403
    now.set(NOW + timedelta(minutes=30))
    assert predict(client, match_id, 3, 3).status_code == 403
    assert saved(session_factory) == [(2, 1)]  # eski tahmin değişmedi


@pytest.mark.parametrize("status", ["LIVE", "FT", "PST", "CANC"])
def test_prediction_rejected_when_status_is_not_ns(client, session_factory, now, status):
    register(client)
    match_id = add_match(session_factory, NOW + timedelta(days=1), status=status)
    assert predict(client, match_id, 1, 0).status_code == 403
    assert saved(session_factory) == []


@pytest.mark.parametrize("home, away", [("-1", "0"), ("a", "1"), ("", "2"), ("21", "0"), ("²", "1"), ("1", "١")])
def test_prediction_rejects_bad_scores(client, session_factory, now, home, away):
    register(client)
    match_id = add_match(session_factory, NOW + timedelta(hours=2))
    assert predict(client, match_id, home, away).status_code == 400
    assert saved(session_factory) == []


def test_prediction_requires_login(client, session_factory, now):
    match_id = add_match(session_factory, NOW + timedelta(hours=2))
    response = client.post(f"/matches/{match_id}/predict", data={"home_goals": "1", "away_goals": "0"})
    assert response.status_code in (303, 403)
    assert saved(session_factory) == []


# --- Görünürlük ----------------------------------------------------------------


def make_league(client_factory, session_factory, *usernames):
    """İlk kullanıcı ligi kurar, diğerleri koda katılır. Tarayıcıları döner."""
    clients = {}
    for name in usernames:
        clients[name] = client_factory()
        register(clients[name], name)
    create_league(clients[usernames[0]])
    with session_factory() as db:
        league = db.scalar(select(League))
        for name in usernames[1:]:
            user_id = db.scalar(select(User.id).where(User.username == name))
            db.add(Membership(user_id=user_id, league_id=league.id))
        db.commit()
        return clients, league.id


def test_others_prediction_hidden_until_kickoff(client_factory, session_factory, now):
    clients, league_id = make_league(client_factory, session_factory, "ali", "veli")
    match_id = add_match(session_factory, NOW + timedelta(hours=1))
    assert predict(clients["veli"], match_id, 4, 3).status_code == 303

    page = clients["ali"].get(f"/leagues/{league_id}").text
    assert "4 – 3" not in page  # maç başlamadı: veli'nin tahmini görünmez

    now.set(NOW + timedelta(hours=1, minutes=5))  # maç başladı (durum hâlâ NS olsa bile)
    page = clients["ali"].get(f"/leagues/{league_id}").text
    assert "4 – 3" in page


def test_recent_matches_never_include_future_predictions(client_factory, session_factory, now):
    clients, _ = make_league(client_factory, session_factory, "ali")
    future = add_match(session_factory, NOW + timedelta(hours=1))
    add_prediction(session_factory, "ali", future, 1, 0)
    with session_factory() as db:
        week = clock.week_bounds(NOW)
        assert standings.recent_matches(db, [1], NOW, *week) == []


def test_matches_page_shows_my_prediction_and_points(client, session_factory, now):
    register(client)
    finished = add_match(session_factory, NOW - timedelta(hours=3), status="FT", home_goals=2, away_goals=2)
    upcoming = add_match(session_factory, NOW + timedelta(hours=2, minutes=14))
    add_prediction(session_factory, "ali", finished, 1, 1)
    add_prediction(session_factory, "ali", upcoming, 3, 0)
    page = client.get("/matches").text
    assert "+2 · gol farkı" in page  # 1-1 tahmini, 2-2 bitti
    assert ">2 sa 14 dk</span> sonra kilit" in page
    assert 'value="3"' in page  # kayıtlı tahmin formda


def test_matches_page_has_stepper_buttons_and_script(client, session_factory, now):
    register(client)
    add_match(session_factory, NOW + timedelta(hours=2))
    page = client.get("/matches").text
    assert 'aria-label="Galatasaray golünü artır"' in page
    assert 'aria-label="Fenerbahçe golünü azalt"' in page
    assert '<script src="/static/app.js"' in page
    assert client.get("/static/app.js").status_code == 200


# --- Toplu kaydetme ------------------------------------------------------------


def predict_many(client, fields, token=None):
    token = token or csrf_from(client, "/matches")
    return client.post("/matches/predict", data={**fields, "csrf_token": token})


def test_bulk_save_saves_many_matches_at_once(client, session_factory, now):
    register(client)
    a = add_match(session_factory, NOW + timedelta(hours=1))
    b = add_match(session_factory, NOW + timedelta(hours=2))
    c = add_match(session_factory, NOW + timedelta(hours=3))
    response = predict_many(client, {f"home_{a}": "2", f"away_{a}": "1", f"home_{b}": "0", f"away_{b}": "0",
                                     f"home_{c}": "3", f"away_{c}": "3"})
    assert response.status_code == 303 and response.headers["location"] == "/matches"
    assert sorted(saved(session_factory)) == [(0, 0), (2, 1), (3, 3)]

    # Tekrar gönderince aynı satırlar güncellenir, yenisi açılmaz.
    predict_many(client, {f"home_{a}": "5", f"away_{a}": "4"})
    assert sorted(saved(session_factory)) == [(0, 0), (3, 3), (5, 4)]


def test_bulk_save_summary_is_shown_once(client, session_factory, now):
    register(client)
    a = add_match(session_factory, NOW + timedelta(hours=1))
    b = add_match(session_factory, NOW + timedelta(hours=2))
    started = add_match(session_factory, NOW - timedelta(minutes=5))
    predict_many(client, {f"home_{a}": "1", f"away_{a}": "0", f"home_{b}": "2",
                          f"home_{started}": "1", f"away_{started}": "1"})
    page = client.get("/matches").text
    assert "1 tahmin kaydedildi" in page
    assert "1 maç başladığı için kaydedilmedi" in page
    assert "1 maçta skor eksik veya hatalı" in page
    assert "tahmin kaydedildi" not in client.get("/matches").text  # ikinci açılışta yok


def test_bulk_save_skips_locked_matches(client, session_factory, now):
    register(client)
    open_match = add_match(session_factory, NOW + timedelta(minutes=10))
    started = add_match(session_factory, NOW - timedelta(minutes=1))
    live = add_match(session_factory, NOW + timedelta(hours=1), status="LIVE")
    fields = {f"home_{m}": "1" for m in (open_match, started, live)}
    fields.update({f"away_{m}": "0" for m in (open_match, started, live)})
    token = csrf_from(client, "/matches")
    assert predict_many(client, fields, token).status_code == 303
    assert saved(session_factory) == [(1, 0)]  # yalnızca açık maç

    # Saati kilide doğru ilerlet: o maç da kilitlenir, kayıtlı tahmin değişmez.
    now.set(NOW + timedelta(minutes=10))
    predict_many(client, {f"home_{open_match}": "9", f"away_{open_match}": "9"}, token)
    assert saved(session_factory) == [(1, 0)]


def test_bulk_save_skips_half_filled_and_saves_the_rest(client, session_factory, now):
    register(client)
    good = add_match(session_factory, NOW + timedelta(hours=1))
    half = add_match(session_factory, NOW + timedelta(hours=2))
    bad = add_match(session_factory, NOW + timedelta(hours=3))
    predict_many(client, {f"home_{good}": "2", f"away_{good}": "2", f"home_{half}": "1", f"away_{half}": "",
                          f"home_{bad}": "21", f"away_{bad}": "1"})
    assert saved(session_factory) == [(2, 2)]


def test_bulk_save_empty_boxes_keep_existing_prediction(client, session_factory, now):
    register(client)
    m = add_match(session_factory, NOW + timedelta(hours=1))
    add_prediction(session_factory, "ali", m, 3, 1)
    assert predict_many(client, {f"home_{m}": "", f"away_{m}": ""}).status_code == 303
    assert saved(session_factory) == [(3, 1)]


def test_bulk_save_requires_csrf(client, session_factory, now):
    register(client)
    m = add_match(session_factory, NOW + timedelta(hours=1))
    response = client.post("/matches/predict", data={f"home_{m}": "1", f"away_{m}": "1"})
    assert response.status_code == 403
    response = client.post("/matches/predict", data={f"home_{m}": "1", f"away_{m}": "1", "csrf_token": "yanlis"})
    assert response.status_code == 403
    assert saved(session_factory) == []


def test_bulk_save_requires_login(client, session_factory, now):
    m = add_match(session_factory, NOW + timedelta(hours=1))
    response = client.post("/matches/predict", data={f"home_{m}": "1", f"away_{m}": "1"})
    assert response.status_code in (303, 403)
    assert saved(session_factory) == []


def test_matches_page_uses_one_form_with_save_bar(client, session_factory, now):
    register(client)
    m = add_match(session_factory, NOW + timedelta(hours=1))
    page = client.get("/matches").text
    assert page.count("<form") == 2  # toplu form + alt menüdeki çıkış formu
    assert f'name="home_{m}"' in page and f'name="away_{m}"' in page
    assert "Tümünü kaydet" in page


# --- Sıralama ------------------------------------------------------------------


def test_standings_order_and_tie_breaks(client_factory, session_factory, now):
    make_league(client_factory, session_factory, "ali", "veli", "ayse", "zeki", "can")
    m1 = add_match(session_factory, NOW - timedelta(days=1), status="FT", home_goals=2, away_goals=1)
    m2 = add_match(session_factory, NOW - timedelta(hours=5), status="FT", home_goals=1, away_goals=0)
    live = add_match(session_factory, NOW - timedelta(minutes=30), status="LIVE", home_goals=1, away_goals=0)

    # ayse: 3 + 1 = 4, veli: 2 + 2 = 4 -> eşit puan, ayse'nin tam skoru fazla
    add_prediction(session_factory, "ayse", m1, 2, 1)  # 3 (tam skor)
    add_prediction(session_factory, "ayse", m2, 3, 0)  # 1
    add_prediction(session_factory, "veli", m1, 3, 2)  # 2
    add_prediction(session_factory, "veli", m2, 2, 1)  # 2
    # ali ve zeki: ikisi de 1 puan, 0 tam skor -> kullanıcı adına göre
    add_prediction(session_factory, "zeki", m1, 3, 0)  # 1
    add_prediction(session_factory, "ali", m1, 4, 0)  # 1
    # can: biten maçlarda 0, canlı maçta "tam skor" ama canlı maç sayılmaz
    add_prediction(session_factory, "can", m1, 0, 2)  # 0
    add_prediction(session_factory, "can", live, 1, 0)

    with session_factory() as db:
        users = list(db.scalars(select(User)))
        rows = standings.table(db, users)
    assert [(r.rank, r.user.username, r.points, r.exact) for r in rows] == [
        (1, "ayse", 4, 1),
        (2, "veli", 4, 0),
        (3, "ali", 1, 0),
        (3, "zeki", 1, 0),  # puan ve TS eşit: aynı sıra
        (5, "can", 0, 0),
    ]


def test_standings_page_and_my_leagues_card(client_factory, session_factory, now):
    clients, league_id = make_league(client_factory, session_factory, "ali", "veli")
    m1 = add_match(session_factory, NOW - timedelta(hours=5), status="FT", home_goals=1, away_goals=0)
    add_prediction(session_factory, "veli", m1, 1, 0)
    add_prediction(session_factory, "ali", m1, 0, 1)

    page = clients["ali"].get(f"/leagues/{league_id}?tab=general").text
    table = page[page.index("<tbody>"):page.index("</tbody>")]
    assert table.index("veli") < table.index("ali")  # veli önde
    assert "+3 · tam skor" in page  # son maçlarda veli'nin puanı

    home = clients["ali"].get("/").text
    assert "Sıran" in home and "2." in home  # ali ikinci
    assert "Bu hafta" in home


def test_week_boundary_in_standings(client_factory, session_factory, now):
    make_league(client_factory, session_factory, "ali")
    sunday = datetime(2026, 12, 13, 23, 30, tzinfo=clock.ISTANBUL)
    monday = datetime(2026, 12, 14, 0, 30, tzinfo=clock.ISTANBUL)
    m_sun = add_match(session_factory, sunday, status="FT", home_goals=1, away_goals=0)
    m_mon = add_match(session_factory, monday, status="FT", home_goals=2, away_goals=2)
    add_prediction(session_factory, "ali", m_sun, 1, 0)  # 3 puan
    add_prediction(session_factory, "ali", m_mon, 0, 0)  # 2 puan

    with session_factory() as db:
        users = list(db.scalars(select(User)))
        this_week = standings.table(db, users, *clock.week_bounds(sunday + timedelta(minutes=10)))
        next_week = standings.table(db, users, *clock.week_bounds(monday + timedelta(hours=10)))
        overall = standings.table(db, users)
    assert this_week[0].points == 3  # Pazar 23:30 maçı o haftada
    assert next_week[0].points == 2  # Pazartesi 00:30 maçı yeni haftada
    assert overall[0].points == 5


# --- Örnek veri ----------------------------------------------------------------


def test_seed_is_idempotent_and_keeps_existing_data(session_factory):
    other = add_match(session_factory, NOW, api_id=1)
    with session_factory() as db:
        assert seed(db, NOW) == SAMPLE_COUNT
        assert seed(db, NOW) == 0  # ikinci çalıştırma bir şey eklemez
        assert db.scalar(select(func.count()).select_from(Match)) == SAMPLE_COUNT + 1
        assert db.get(Match, other).home_team == "Galatasaray"
        statuses = {m.status for m in db.scalars(select(Match))}
        assert {"FT", "NS"} <= statuses


# --- 8. aşama: tahmin sayısı, kilitli maçta tahminler, eşit sıra ---------------


def test_prediction_count_includes_unfinished_matches(client_factory, session_factory, now):
    make_league(client_factory, session_factory, "ali")
    done = add_match(session_factory, NOW - timedelta(hours=5), status="FT", home_goals=1, away_goals=0)
    future = add_match(session_factory, NOW + timedelta(hours=5))
    next_week = add_match(session_factory, NOW + timedelta(days=5))  # Cumartesi'den sonra: yeni hafta
    for m in (done, future, next_week):
        add_prediction(session_factory, "ali", m, 1, 0)
    with session_factory() as db:
        users = list(db.scalars(select(User)))
        overall = standings.table(db, users)[0]
        week = standings.table(db, users, *clock.week_bounds(NOW))[0]
    assert (overall.predicted, overall.settled, overall.points) == (3, 1, 3)  # puan sadece FT'den
    assert (week.predicted, week.settled) == (2, 1)  # bu hafta: next_week sayılmaz


def test_standings_page_shows_both_counts(client_factory, session_factory, now):
    clients, league_id = make_league(client_factory, session_factory, "ali")
    done = add_match(session_factory, NOW - timedelta(hours=5), status="FT", home_goals=1, away_goals=0)
    future = add_match(session_factory, NOW + timedelta(hours=5))
    add_prediction(session_factory, "ali", done, 1, 0)
    add_prediction(session_factory, "ali", future, 1, 0)
    assert "2 tahmin · 1 sonuçlandı" in clients["ali"].get(f"/leagues/{league_id}").text


def test_equal_points_and_exact_share_rank(client_factory, session_factory, now):
    make_league(client_factory, session_factory, "ali", "veli", "ayse", "can")
    m = add_match(session_factory, NOW - timedelta(hours=5), status="FT", home_goals=1, away_goals=0)
    add_prediction(session_factory, "ayse", m, 1, 0)  # 3
    add_prediction(session_factory, "ali", m, 2, 0)  # 2
    add_prediction(session_factory, "veli", m, 3, 0)  # 2
    with session_factory() as db:
        rows = standings.table(db, list(db.scalars(select(User))))
    assert [(r.user.username, r.rank) for r in rows] == [("ayse", 1), ("ali", 2), ("veli", 2), ("can", 4)]


def test_empty_podium_box_when_no_finished_match(client_factory, session_factory, now):
    clients, league_id = make_league(client_factory, session_factory, "ali", "veli", "can")
    page = clients["ali"].get(f"/leagues/{league_id}").text
    assert "Henüz biten maç yok" in page and "podium-step" not in page
    m = add_match(session_factory, NOW - timedelta(hours=5), status="FT", home_goals=1, away_goals=0)
    add_prediction(session_factory, "ali", m, 1, 0)
    page = clients["ali"].get(f"/leagues/{league_id}").text
    assert "Henüz biten maç yok" not in page and "podium-step" in page


def two_leagues(client_factory, session_factory):
    """ali+veli aynı ligde; yabanci başka bir ligde (ali ile ortak ligi yok)."""
    clients, _ = make_league(client_factory, session_factory, "ali", "veli")
    clients["yabanci"] = client_factory()
    register(clients["yabanci"], "yabanci")
    create_league(clients["yabanci"], "Başka Lig")
    return clients


def test_locked_match_shows_league_mates_but_not_strangers(client_factory, session_factory, now):
    clients = two_leagues(client_factory, session_factory)
    m = add_match(session_factory, NOW - timedelta(minutes=10), status="LIVE", home_goals=0, away_goals=0)
    add_prediction(session_factory, "ali", m, 1, 0)
    add_prediction(session_factory, "veli", m, 4, 3)
    add_prediction(session_factory, "yabanci", m, 7, 6)

    page = clients["ali"].get("/matches").text
    assert "4 – 3" in page and "veli" in page  # lig arkadaşı
    assert "7 – 6" not in page  # ortak ligi yok
    assert page.index("SEN") < page.index("veli")  # kendi satırım en üstte

    page = clients["yabanci"].get("/matches").text
    assert "7 – 6" in page and "4 – 3" not in page


def test_no_predictions_visible_before_kickoff(client_factory, session_factory, now):
    clients = two_leagues(client_factory, session_factory)
    m = add_match(session_factory, NOW + timedelta(hours=1))
    add_prediction(session_factory, "veli", m, 4, 3)
    assert "4 – 3" not in clients["ali"].get("/matches").text
    # Ertelenmiş maç kilitli görünür ama başlamadı: tahminler gizli kalır.
    pst = add_match(session_factory, NOW + timedelta(hours=2), status="PST")
    add_prediction(session_factory, "veli", pst, 5, 5)
    assert "5 – 5" not in clients["ali"].get("/matches").text
    with session_factory() as db:
        ali = db.scalar(select(User).where(User.username == "ali"))
        matches = list(db.scalars(select(Match)))
        assert all(v == [] for v in standings.shared_predictions(db, ali, matches, NOW).values())


@pytest.mark.parametrize("status", ["PST", "CANC"])
def test_no_predictions_for_postponed_or_cancelled_even_after_kickoff_time(
    client_factory, session_factory, now, status
):
    clients = two_leagues(client_factory, session_factory)
    m = add_match(session_factory, NOW - timedelta(hours=1), status=status)
    add_prediction(session_factory, "veli", m, 6, 6)
    assert "6 – 6" not in clients["ali"].get("/matches").text
    with session_factory() as db:
        ali = db.scalar(select(User).where(User.username == "ali"))
        matches = list(db.scalars(select(Match)))
        assert standings.shared_predictions(db, ali, matches, NOW) == {}
    # Maç NS'ye dönüp saati geçmediyse yine gizli; başlayınca (LIVE) görünür.
    with session_factory() as db:
        db.get(Match, m).status = "LIVE"
        db.commit()
    assert "6 – 6" in clients["ali"].get("/matches").text


def test_prediction_list_shows_five_and_collapses_rest(client_factory, session_factory, now):
    names = [f"oyuncu{i}" for i in range(8)]
    clients, _ = make_league(client_factory, session_factory, *names)
    m = add_match(session_factory, NOW - timedelta(hours=3), status="FT", home_goals=2, away_goals=1)
    for i, name in enumerate(names):
        add_prediction(session_factory, name, m, i, 0)
    page = clients["oyuncu7"].get("/matches").text
    assert "+3 kişi daha" in page and "<details" in page
    assert page.index("SEN") < page.index("oyuncu0")  # ben (oyuncu7) en üstte
    assert page.count('class="member-name"') == 8


def test_league_page_shows_all_week_matches_and_only_members(client_factory, session_factory, now):
    clients = two_leagues(client_factory, session_factory)
    with session_factory() as db:
        league_id = db.scalar(select(League.id).where(League.name == "Kampüs Ligi"))
    old = [add_match(session_factory, NOW - timedelta(hours=h), status="FT", home_goals=1, away_goals=0)
           for h in (1, 2, 3, 4, 5, 6, 7)]  # bu hafta (Pazartesi'den beri) 7 maç
    last_week = add_match(session_factory, NOW - timedelta(days=8), status="FT", home_goals=1, away_goals=0)
    add_prediction(session_factory, "veli", old[0], 4, 3)
    add_prediction(session_factory, "yabanci", old[0], 7, 6)
    add_prediction(session_factory, "veli", last_week, 8, 8)
    page = clients["ali"].get(f"/leagues/{league_id}").text
    assert page.count('class="card recent"') == 7  # son 5 değil, haftanın hepsi; geçen hafta yok
    assert "4 – 3" in page and "7 – 6" not in page and "8 – 8" not in page
