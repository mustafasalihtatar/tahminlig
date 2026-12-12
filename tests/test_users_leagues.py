import re

from sqlalchemy import func, select

from app.models import League, Membership, User
from tests.conftest import create_league, csrf_from, login, register


def count(session_factory, model):
    with session_factory() as db:
        return db.scalar(select(func.count()).select_from(model))


def league_code(session_factory):
    with session_factory() as db:
        return db.scalar(select(League.invite_code))


# --- Kayıt ve giriş ----------------------------------------------------------


def test_register_creates_user_and_logs_in(client, session_factory):
    response = register(client)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    with session_factory() as db:
        user = db.scalar(select(User))
        assert user.username == "ali"
        assert "sifre1234" not in user.password_hash  # şifre düz metin saklanmaz
    assert "ali" in client.get("/").text  # oturum açık: Liglerim sayfası


def test_register_rejects_invalid_username(client, session_factory):
    response = register(client, username="a b")
    assert response.status_code == 400
    assert count(session_factory, User) == 0


def test_register_rejects_duplicate_username(client_factory, session_factory):
    assert register(client_factory()).status_code == 303
    response = register(client_factory(), password="baska-sifre-99")
    assert response.status_code == 400
    assert "alınmış" in response.text
    assert count(session_factory, User) == 1


def test_login_success(client_factory):
    register(client_factory())
    other = client_factory()  # çerezsiz yeni tarayıcı
    response = login(other)
    assert response.status_code == 303
    assert "Liglerim" in other.get("/").text


def test_login_wrong_password(client_factory):
    register(client_factory())
    other = client_factory()
    response = login(other, password="yanlis-sifre")
    assert response.status_code == 400
    assert "yanlış" in response.text
    assert other.get("/leagues/new").status_code == 303  # hâlâ giriş yapılmamış


def test_login_required_pages_redirect_to_login(client):
    response = client.get("/leagues/new")
    assert response.status_code == 303
    assert response.headers["location"].startswith("/login")


def test_logout(client):
    register(client)
    token = csrf_from(client, "/")
    client.post("/logout", data={"csrf_token": token})
    assert client.get("/leagues/new").status_code == 303


# --- Ligler ------------------------------------------------------------------


def test_create_league_makes_owner_a_member(client, session_factory):
    register(client)
    response = create_league(client)
    assert response.status_code == 303
    assert response.headers["location"].startswith("/leagues/")
    with session_factory() as db:
        league = db.scalar(select(League))
        assert len(league.invite_code) == 8
        assert db.scalar(select(func.count()).select_from(Membership)) == 1
    page = client.get(response.headers["location"])
    assert page.status_code == 200
    assert "Kampüs Ligi" in page.text
    assert league.invite_code in page.text  # davet kodu
    assert f"/join/{league.invite_code}" in page.text  # davet linki


def test_join_with_code(client_factory, session_factory):
    owner = client_factory()
    register(owner, "ali")
    create_league(owner)
    code = league_code(session_factory)

    friend = client_factory()
    register(friend, "veli")
    token = csrf_from(friend, "/join")
    response = friend.post("/join", data={"code": code.lower(), "csrf_token": token})  # küçük harf de olur
    assert response.status_code == 303
    assert count(session_factory, Membership) == 2
    assert friend.get(response.headers["location"]).status_code == 200


def test_cannot_join_same_league_twice(client_factory, session_factory):
    owner = client_factory()
    register(owner, "ali")
    create_league(owner)
    code = league_code(session_factory)

    # kurucu zaten üye
    token = csrf_from(owner, "/join")
    response = owner.post("/join", data={"code": code, "csrf_token": token})
    assert response.status_code == 400
    assert "Zaten" in response.text

    friend = client_factory()
    register(friend, "veli")
    token = csrf_from(friend, "/join")
    assert friend.post("/join", data={"code": code, "csrf_token": token}).status_code == 303
    assert friend.post("/join", data={"code": code, "csrf_token": token}).status_code == 400
    assert count(session_factory, Membership) == 2


def test_join_with_unknown_code(client):
    register(client)
    token = csrf_from(client, "/join")
    response = client.post("/join", data={"code": "YOKYOKYO", "csrf_token": token})
    assert response.status_code == 404


def test_join_link_flow_for_new_user(client_factory, session_factory):
    owner = client_factory()
    register(owner, "ali")
    create_league(owner)
    code = league_code(session_factory)

    newcomer = client_factory()
    page = newcomer.get(f"/join/{code}")  # giriş yok: davet bannerlı giriş sayfası
    assert page.status_code == 200
    assert "seni" in page.text and "Kampüs Ligi" in page.text
    assert count(session_factory, Membership) == 1  # GET hiçbir şeyi değiştirmez

    # Kayıt formu gönderilince ikinci bir onay olmadan lige katılır.
    response = register_with_next(newcomer, f"/join/{code}")
    assert response.status_code == 303
    assert response.headers["location"].startswith("/leagues/")
    assert count(session_factory, Membership) == 2
    assert newcomer.get(response.headers["location"]).status_code == 200


def test_join_link_login_joins_directly(client_factory, session_factory):
    owner = client_factory()
    register(owner, "ali")
    create_league(owner)
    code = league_code(session_factory)
    register(client_factory(), "veli")  # hesabı olan ama üye olmayan biri

    friend = client_factory()
    page = friend.get(f"/join/{code}")
    assert "Giriş yap ve lige katıl" in page.text
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    response = friend.post(
        "/login",
        data={"username": "veli", "password": "sifre1234", "csrf_token": token, "next": f"/join/{code}"},
    )
    assert response.status_code == 303
    assert response.headers["location"].startswith("/leagues/")
    assert count(session_factory, Membership) == 2

    # Zaten üyeyken tekrar davet linkiyle giriş yapmak ikinci üyelik açmaz.
    again = client_factory()
    token = csrf_from(again, f"/login?next=/join/{code}")
    again.post(
        "/login",
        data={"username": "veli", "password": "sifre1234", "csrf_token": token, "next": f"/join/{code}"},
    )
    assert count(session_factory, Membership) == 2


def test_login_page_with_join_next_does_not_join(client_factory, session_factory):
    owner = client_factory()
    register(owner, "ali")
    create_league(owner)
    code = league_code(session_factory)
    # Giriş yapmış biri /login?next=/join/... açsa bile GET isteği üyelik eklemez.
    friend = client_factory()
    register(friend, "veli")
    friend.get(f"/login?next=/join/{code}")
    friend.get(f"/register?next=/join/{code}")
    assert count(session_factory, Membership) == 1


def register_with_next(client, next_path):
    token = csrf_from(client, "/register")
    return client.post(
        "/register",
        data={"username": "yeni", "password": "sifre1234", "csrf_token": token, "next": next_path},
    )


def test_open_redirect_is_blocked(client_factory):
    register(client_factory())
    other = client_factory()
    token = csrf_from(other, "/login")
    response = other.post(
        "/login",
        data={"username": "ali", "password": "sifre1234", "csrf_token": token, "next": "//evil.example"},
    )
    assert response.headers["location"] == "/"


def test_non_member_cannot_see_league(client_factory, session_factory):
    owner = client_factory()
    register(owner, "ali")
    create_league(owner)
    with session_factory() as db:
        league_id = db.scalar(select(League.id))

    stranger = client_factory()
    register(stranger, "yabanci")
    assert stranger.get(f"/leagues/{league_id}").status_code == 404
    assert owner.get(f"/leagues/{league_id}").status_code == 200

    anonymous = client_factory()
    assert anonymous.get(f"/leagues/{league_id}").status_code == 303


# --- CSRF --------------------------------------------------------------------


def test_post_without_csrf_token_is_rejected(client, session_factory):
    client.get("/register")  # oturum ve token oluşsun
    response = client.post("/register", data={"username": "ali", "password": "sifre1234"})
    assert response.status_code == 403
    assert count(session_factory, User) == 0


def test_post_with_wrong_csrf_token_is_rejected(client, session_factory):
    client.get("/register")
    response = client.post(
        "/register", data={"username": "ali", "password": "sifre1234", "csrf_token": "sahte"}
    )
    assert response.status_code == 403
    assert count(session_factory, User) == 0


def test_logged_in_post_without_csrf_token_is_rejected(client, session_factory):
    register(client)
    response = client.post("/leagues/new", data={"name": "Sızma Ligi"})
    assert response.status_code == 403
    assert count(session_factory, League) == 0
