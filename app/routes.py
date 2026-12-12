import re

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.deps import current_user, optional_user, verify_csrf
from app.models import League, Membership, User, new_invite_code
from app.security import hash_password, new_csrf_token, verify_password
from app.templating import render

router = APIRouter()

USERNAME_RE = re.compile(r"[A-Za-z0-9_]{3,20}")
PASSWORD_MIN, PASSWORD_MAX = 8, 128
LEAGUE_NAME_MAX = 30

# Kullanıcı adı yokken de scrypt'i çalıştırmak için (süreden kullanıcı adı sızmasın).
_DUMMY_HASH = hash_password("kullanici-yok")


def redirect(url: str) -> RedirectResponse:
    # 303: POST'tan sonra tarayıcı hedefi GET ile açar.
    return RedirectResponse(url, status_code=303)


def safe_next(target: str) -> str:
    """Giriş sonrası dönülecek adres; yalnızca bu sitenin içindeki yollar kabul edilir."""
    if target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return "/"


def log_in(request: Request, user: User) -> None:
    # Oturumu sıfırla: eski CSRF token'ı ve eski oturum verisi taşınmasın.
    request.session.clear()
    request.session["user_id"] = user.id
    request.session["csrf_token"] = new_csrf_token()


def leagues_of(db: Session, user: User) -> list[League]:
    stmt = (
        select(League)
        .join(Membership)
        .where(Membership.user_id == user.id)
        .options(selectinload(League.memberships).selectinload(Membership.user), selectinload(League.owner))
        .order_by(Membership.joined_at, Membership.id)
    )
    return list(db.scalars(stmt))


def is_member(db: Session, user: User, league: League) -> bool:
    stmt = select(Membership.id).where(Membership.user_id == user.id, Membership.league_id == league.id)
    return db.scalar(stmt) is not None


def join_league(db: Session, user: User, league: League) -> bool:
    """Üyelik ekler. Zaten üyeyse False döner."""
    if is_member(db, user, league):
        return False
    db.add(Membership(user_id=user.id, league_id=league.id))
    try:
        db.commit()
    except IntegrityError:  # aynı anda iki istek gelirse benzersizlik kuralı devreye girer
        db.rollback()
        return False
    return True


def league_by_code(db: Session, code: str) -> League | None:
    return db.scalar(select(League).where(League.invite_code == code.strip().upper()))


# --- Ana sayfa ---------------------------------------------------------------


@router.get("/")
def home(request: Request, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    if user is None:
        return render(request, "home.html")
    return render(request, "leagues.html", user=user, leagues=leagues_of(db, user))


# --- Kayıt / giriş / çıkış ---------------------------------------------------


@router.get("/register")
def register_form(request: Request, next: str = "", user: User | None = Depends(optional_user)):
    if user:
        return redirect("/")
    return render(request, "register.html", next=next)


@router.post("/register", dependencies=[Depends(verify_csrf)])
def register(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    next: str = Form(""),
    db: Session = Depends(get_db),
):
    username = username.strip().lower()
    error = None
    if not USERNAME_RE.fullmatch(username):
        error = "Kullanıcı adı 3-20 karakter olmalı; yalnızca harf, rakam ve alt çizgi içerebilir."
    elif not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        error = f"Şifre {PASSWORD_MIN}-{PASSWORD_MAX} karakter olmalı."
    elif db.scalar(select(User.id).where(User.username == username)):
        error = "Bu kullanıcı adı alınmış."

    user = None
    if error is None:
        user = User(username=username, password_hash=hash_password(password))
        db.add(user)
        try:
            db.commit()
        except IntegrityError:  # aynı anda aynı ad alındıysa
            db.rollback()
            error = "Bu kullanıcı adı alınmış."

    if error:
        return render(request, "register.html", status_code=400, error=error, username=username, next=next)
    log_in(request, user)
    return redirect(safe_next(next))


@router.get("/login")
def login_form(request: Request, next: str = "", user: User | None = Depends(optional_user)):
    if user:
        return redirect("/")
    return render(request, "login.html", next=next)


@router.post("/login", dependencies=[Depends(verify_csrf)])
def login(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    next: str = Form(""),
    db: Session = Depends(get_db),
):
    username = username.strip().lower()
    user = db.scalar(select(User).where(User.username == username))
    password_ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not password_ok:
        return render(
            request, "login.html", status_code=400,
            error="Kullanıcı adı ya da şifre yanlış.", username=username, next=next,
        )
    log_in(request, user)
    return redirect(safe_next(next))


@router.post("/logout", dependencies=[Depends(verify_csrf)])
def logout(request: Request):
    request.session.clear()
    return redirect("/")


# --- Ligler -------------------------------------------------------------------


@router.get("/leagues/new")
def new_league_form(request: Request, user: User = Depends(current_user)):
    return render(request, "league_new.html", user=user)


@router.post("/leagues/new", dependencies=[Depends(verify_csrf)])
def new_league(
    request: Request,
    name: str = Form(""),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    name = name.strip()
    if not 1 <= len(name) <= LEAGUE_NAME_MAX:
        return render(
            request, "league_new.html", user=user, status_code=400, name=name,
            error=f"Lig adı 1-{LEAGUE_NAME_MAX} karakter olmalı.",
        )
    code = new_invite_code()
    while league_by_code(db, code):
        code = new_invite_code()
    league = League(name=name, invite_code=code, owner_id=user.id)
    db.add(league)
    db.flush()  # league.id oluşsun
    db.add(Membership(user_id=user.id, league_id=league.id))  # kurucu da üyedir
    db.commit()
    return redirect(f"/leagues/{league.id}")


@router.get("/leagues/{league_id}")
def league_detail(
    request: Request,
    league_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    league = db.scalar(
        select(League)
        .where(League.id == league_id)
        .options(selectinload(League.memberships).selectinload(Membership.user), selectinload(League.owner))
    )
    # Üye olmayana "yok" deriz (404): lig var mı yok mu bilgisini de vermeyelim.
    if league is None or user.id not in {m.user_id for m in league.memberships}:
        raise HTTPException(status_code=404, detail="Lig bulunamadı.")
    invite_link = f"{request.base_url}join/{league.invite_code}"
    return render(request, "league_detail.html", user=user, league=league, invite_link=invite_link)


# --- Katılma ------------------------------------------------------------------


@router.get("/join")
def join_form(request: Request, user: User = Depends(current_user)):
    return render(request, "join.html", user=user)


@router.post("/join", dependencies=[Depends(verify_csrf)])
def join_with_code(
    request: Request,
    code: str = Form(""),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    league = league_by_code(db, code)
    if league is None:
        return render(request, "join.html", user=user, status_code=404, code=code, error="Bu kodla bir lig bulunamadı.")
    if not join_league(db, user, league):
        return render(request, "join.html", user=user, status_code=400, code=code, error="Zaten bu ligin üyesisin.")
    return redirect(f"/leagues/{league.id}")


@router.get("/join/{code}")
def join_link(
    request: Request,
    code: str,
    user: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    league = league_by_code(db, code)
    if league is None:
        raise HTTPException(status_code=404, detail="Davet linki geçersiz.")
    if user is None:  # davetle gelen yeni kişi: önce giriş / kayıt
        return render(request, "login.html", league=league, next=f"/join/{league.invite_code}")
    if is_member(db, user, league):
        return redirect(f"/leagues/{league.id}")
    return render(request, "join_confirm.html", user=user, league=league)


@router.post("/join/{code}", dependencies=[Depends(verify_csrf)])
def join_by_link(
    code: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    league = league_by_code(db, code)
    if league is None:
        raise HTTPException(status_code=404, detail="Davet linki geçersiz.")
    join_league(db, user, league)
    return redirect(f"/leagues/{league.id}")
