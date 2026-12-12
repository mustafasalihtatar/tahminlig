"""FastAPI bağımlılıkları: giriş yapmış kullanıcı ve CSRF kontrolü."""

import hmac

from fastapi import Depends, Form, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.security import new_csrf_token


class NotLoggedIn(Exception):
    """Giriş gerektiren sayfaya girişsiz gelindi; main.py bunu /login'e yönlendirir."""


def optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    user_id = request.session.get("user_id")
    return db.get(User, user_id) if user_id else None


def current_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise NotLoggedIn()
    return user


def get_csrf_token(request: Request) -> str:
    """Oturumdaki CSRF token'ını döner; yoksa üretip oturuma yazar."""
    token = request.session.get("csrf_token")
    if not token:
        token = new_csrf_token()
        request.session["csrf_token"] = token
    return token


def verify_csrf(request: Request, csrf_token: str = Form("")) -> None:
    """Her POST'ta çalışır: formdaki gizli token oturumdakiyle aynı olmalı."""
    expected = request.session.get("csrf_token", "")
    if not expected or not hmac.compare_digest(csrf_token.encode(), expected.encode()):
        raise HTTPException(status_code=403, detail="Güvenlik doğrulaması başarısız. Sayfayı yenileyip tekrar dene.")
