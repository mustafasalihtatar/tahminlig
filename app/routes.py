import re
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app import clock, refresh, standings
from app.db import get_db
from app.deps import current_user, optional_user, verify_csrf
from app.models import COMPETITIONS, FINISHED, League, Match, Membership, Prediction, User, new_invite_code
from app.security import hash_password, new_csrf_token, verify_password
from app.templating import render

router = APIRouter()

USERNAME_RE = re.compile(r"[A-Za-z0-9_]{3,20}")
PASSWORD_MIN, PASSWORD_MAX = 8, 128
LEAGUE_NAME_MAX = 30
MAX_GOALS = 20
JOIN_PATH_RE = re.compile(r"/join/([A-Za-z0-9]+)")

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


def invite_league(db: Session, next: str) -> League | None:
    """Giriş/kayıt davet linkinden geldiyse (next=/join/KOD) o lig."""
    m = JOIN_PATH_RE.fullmatch(next)
    return league_by_code(db, m.group(1)) if m else None


def after_login(db: Session, user: User, next: str) -> RedirectResponse:
    """Giriş/kayıt sonrası yönlendirme. Davet linkiyle gelindiyse lige hemen katılır."""
    league = invite_league(db, next)
    if league is not None:
        join_league(db, user, league)  # zaten üyeyse bir şey yapmaz
        return redirect(f"/leagues/{league.id}")
    return redirect(safe_next(next))


# --- Ana sayfa ---------------------------------------------------------------


@router.api_route("/", methods=["GET", "HEAD"])  # UptimeRobot HEAD atar
def home(request: Request, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    if user is None:
        return render(request, "home.html")
    leagues = leagues_of(db, user)
    # Tahminler lige bağlı olmadığı için puanları bir kez hesaplayıp her lige dağıtıyoruz.
    users = {m.user_id: m.user for league in leagues for m in league.memberships}
    overall = standings.totals(db, list(users))
    week = standings.totals(db, list(users), *clock.week_bounds(clock.now()))
    cards = []
    for league in leagues:
        members = [m.user for m in league.memberships]
        my_row = next(r for r in standings.rank(members, overall) if r.user.id == user.id)
        cards.append((league, my_row.rank, week.get(user.id, standings.EMPTY)[0]))
    return render(request, "leagues.html", user=user, cards=cards, nav="leagues")


# --- Kayıt / giriş / çıkış ---------------------------------------------------


@router.get("/register")
def register_form(
    request: Request, next: str = "", user: User | None = Depends(optional_user), db: Session = Depends(get_db)
):
    if user:
        return redirect("/")
    return render(request, "register.html", next=next, league=invite_league(db, next))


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
        return render(
            request, "register.html", status_code=400, error=error, username=username, next=next,
            league=invite_league(db, next),
        )
    log_in(request, user)
    return after_login(db, user, next)


@router.get("/login")
def login_form(
    request: Request, next: str = "", user: User | None = Depends(optional_user), db: Session = Depends(get_db)
):
    if user:
        return redirect("/")
    return render(request, "login.html", next=next, league=invite_league(db, next))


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
            league=invite_league(db, next),
        )
    log_in(request, user)
    return after_login(db, user, next)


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
    background: BackgroundTasks,
    league_id: int,
    tab: str = "week",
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

    now = clock.now()
    refresh.maybe_refresh(db, background, now)  # biten maç sonucu gecikmişse arka planda çek
    week_start, week_end = clock.week_bounds(now)
    tab = "general" if tab == "general" else "week"
    members = [m.user for m in league.memberships]
    if tab == "week":
        rows = standings.table(db, members, week_start, week_end)
    else:
        rows = standings.table(db, members)
    week_text = clock.range_text(
        clock.to_istanbul(week_start).date(), clock.to_istanbul(week_end - timedelta(days=1)).date()
    )
    return render(
        request, "league_detail.html", user=user, league=league, nav="standings",
        tab=tab, rows=rows, week_text=week_text, members=members,
        has_settled=any(r.settled for r in rows),
        recent=standings.recent_matches(db, [u.id for u in members], now, week_start, week_end),
        invite_link=f"{request.base_url}join/{league.invite_code}",
    )


@router.get("/standings")
def standings_shortcut(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Alt menüdeki "Sıralama": ilk ligin sıralaması (lig yoksa Liglerim)."""
    leagues = leagues_of(db, user)
    return redirect(f"/leagues/{leagues[0].id}" if leagues else "/")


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


# --- Maçlar ve tahminler -------------------------------------------------------


@router.get("/matches")
def matches_page(
    request: Request, background: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    now = clock.now()
    refresh.maybe_refresh(db, background, now)  # biten maç sonucu gecikmişse arka planda çek
    # Bugünün başından (İstanbul) önümüzdeki 7 güne kadar.
    matches = list(db.scalars(
        select(Match)
        .where(Match.kickoff_utc >= clock.start_of_day(now), Match.kickoff_utc < now + timedelta(days=7))
        .order_by(Match.kickoff_utc, Match.id)
    ))
    my_preds = {
        p.match_id: p
        for p in db.scalars(
            select(Prediction).where(Prediction.user_id == user.id, Prediction.match_id.in_([m.id for m in matches]))
        )
    }

    # Güne, sonra organizasyona göre grupla: [(gün, [(organizasyon adı, [maçlar])])]
    today = clock.to_istanbul(now).date()
    by_day: dict = {}
    for m in matches:
        day = clock.to_istanbul(m.kickoff_utc).date()
        by_day.setdefault(day, {}).setdefault(m.competition, []).append(m)
    order = list(COMPETITIONS)
    days = [
        {
            "date": day,
            "label": clock.day_label(day, today),
            "short": "Bugün" if day == today else clock.DAYS_SHORT[day.weekday()],
            "text": clock.date_text(day),
            "groups": [
                (COMPETITIONS.get(c, c), comps[c])
                for c in sorted(comps, key=lambda c: order.index(c) if c in order else len(order))
            ],
        }
        for day, comps in by_day.items()
    ]
    shared = standings.shared_predictions(db, user, matches, now)
    summary = summary_messages(request.session.pop("save_summary", None))
    has_open = any(not m.is_locked(now) for m in matches)
    next_lock = next((m for m in matches if not m.is_locked(now)), None)
    next_lock_day = clock.day_label(clock.to_istanbul(next_lock.kickoff_utc).date(), today) if next_lock else ""
    week_points = standings.totals(db, [user.id], *clock.week_bounds(now)).get(user.id, standings.EMPTY)[0]
    return render(
        request, "matches.html", user=user, nav="matches", days=days, preds=my_preds,
        now=now, next_lock=next_lock, next_lock_day=next_lock_day, week_points=week_points, FINISHED=FINISHED,
        summary=summary, has_open=has_open, shared=shared,
    )


def summary_messages(summary: dict | None) -> list[tuple[str, str]]:
    """Toplu kaydetmeden sonra bir kereliğine gösterilen özet: [(tür, metin)]."""
    if not summary:
        return []
    messages = []
    if summary["saved"]:
        messages.append(("ok", f"{summary['saved']} tahmin kaydedildi"))
    elif not summary["locked"] and not summary["invalid"]:
        messages.append(("ok", "Kaydedilecek yeni bir değişiklik yoktu"))
    if summary["locked"]:
        messages.append(("warn", f"{summary['locked']} maç başladığı için kaydedilmedi"))
    if summary["invalid"]:
        messages.append(("warn", f"{summary['invalid']} maçta skor eksik veya hatalı"))
    return messages


def parse_goals(value: str) -> int | None:
    value = value.strip()
    # isascii(): "²" gibi Unicode rakamlarda isdigit() True döner ama int() hata verir.
    if not (value.isascii() and value.isdigit()) or int(value) > MAX_GOALS:
        return None
    return int(value)


@router.post("/matches/{match_id}/predict", dependencies=[Depends(verify_csrf)])
def predict(
    match_id: int,
    home_goals: str = Form(""),
    away_goals: str = Form(""),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(status_code=404, detail="Maç bulunamadı.")
    now = clock.now()
    # Kilit kontrolü sunucuda: sayfadaki form gizlense de istek elle gönderilebilir.
    if match.is_locked(now):
        raise HTTPException(status_code=403, detail="Bu maç başladı; tahmin kilitlendi.")
    home, away = parse_goals(home_goals), parse_goals(away_goals)
    if home is None or away is None:
        raise HTTPException(status_code=400, detail=f"Skor 0 ile {MAX_GOALS} arasında bir tam sayı olmalı.")

    pred = db.scalar(select(Prediction).where(Prediction.user_id == user.id, Prediction.match_id == match.id))
    if pred is None:
        pred = Prediction(user_id=user.id, match_id=match.id, created_at=now)
        db.add(pred)
    pred.home_goals, pred.away_goals, pred.updated_at = home, away, now
    try:
        db.commit()
    except IntegrityError:  # aynı anda iki istek: ikincisi benzersizlik kuralına takılır
        db.rollback()
        raise HTTPException(status_code=409, detail="Tahmin aynı anda iki kez gönderildi. Tekrar dene.")
    return redirect(f"/matches#mac-{match.id}")


@router.post("/matches/predict", dependencies=[Depends(verify_csrf)])
async def predict_many(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Fikstürdeki tüm kutuları tek istekte kaydeder (alan adları home_<maç id>, away_<maç id>).

    Her maç ayrı değerlendirilir; hatalı ya da kilitli maçlar diğerlerinin kaydını engellemez.
    """
    form = await request.form()
    ids = {int(k.split("_", 1)[1]) for k in form if re.fullmatch(r"(home|away)_[0-9]{1,9}", k)}
    now = clock.now()
    matches = {m.id: m for m in db.scalars(select(Match).where(Match.id.in_(ids)))} if ids else {}
    existing = {
        p.match_id: p
        for p in db.scalars(select(Prediction).where(Prediction.user_id == user.id, Prediction.match_id.in_(ids)))
    } if ids else {}

    saved = locked = invalid = 0
    for match_id in sorted(ids & matches.keys()):
        match = matches[match_id]
        raw_home = str(form.get(f"home_{match_id}", "")).strip()
        raw_away = str(form.get(f"away_{match_id}", "")).strip()
        if not raw_home and not raw_away:
            continue  # ikisi de boş: maça dokunma, var olan tahmin silinmez
        if match.is_locked(now):
            locked += 1
            continue
        home, away = parse_goals(raw_home), parse_goals(raw_away)
        if home is None or away is None:  # biri boş ya da geçersiz
            invalid += 1
            continue
        pred = existing.get(match_id)
        if pred is None:
            db.add(Prediction(user_id=user.id, match_id=match_id, home_goals=home, away_goals=away, created_at=now))
        elif (pred.home_goals, pred.away_goals) != (home, away):
            pred.home_goals, pred.away_goals, pred.updated_at = home, away, now
        else:
            continue  # değişmemiş
        saved += 1
    try:
        db.commit()
    except IntegrityError:  # aynı anda iki toplu istek
        db.rollback()
        raise HTTPException(status_code=409, detail="Tahminler aynı anda iki kez gönderildi. Tekrar dene.")
    request.session["save_summary"] = {"saved": saved, "locked": locked, "invalid": invalid}
    return redirect("/matches")
