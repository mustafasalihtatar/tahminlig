"""Zamanlanmış işin (GitHub Actions) çağırdığı, token ile korunan uç nokta."""

import hmac
import logging
from collections.abc import Iterator

import httpx
from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app import config, providers
from app.db import get_db
from app.providers import ProviderError
from app.sync import MODES, sync

router = APIRouter()
log = logging.getLogger(__name__)


def get_football_client() -> Iterator[httpx.Client]:
    """Testlerde bu bağımlılık sahte (MockTransport) bir istemciyle değiştirilir."""
    provider = providers.get()
    with provider.make_client(provider.api_key()) as client:
        yield client


def token_ok(authorization: str) -> bool:
    """"Authorization: Bearer <SYNC_TOKEN>" doğru mu? Token tanımlı değilse uç nokta kapalıdır."""
    prefix = "Bearer "
    if not config.SYNC_TOKEN or not authorization.startswith(prefix):
        return False
    # compare_digest: karşılaştırma süresi, kaçıncı karakterde yanlış olduğunu belli etmez.
    return hmac.compare_digest(authorization[len(prefix):].encode(), config.SYNC_TOKEN.encode())


def error(status_code: int, detail: str, **headers) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status_code, headers=headers)


@router.post("/admin/sync")
def admin_sync(
    mode: str = "recent",
    authorization: str = Header(""),
    db: Session = Depends(get_db),
    client: httpx.Client = Depends(get_football_client),
):
    if not token_ok(authorization):
        return error(401, "Yetkisiz.", **{"WWW-Authenticate": "Bearer"})
    if mode not in MODES:
        return error(400, "mode full ya da recent olmalı.")
    provider = providers.get()
    if not provider.api_key():
        return error(503, f"{provider.KEY_ENV} tanımlı değil.")
    try:
        result = sync(db, client, mode, provider=provider)
    except (httpx.HTTPError, ProviderError) as exc:
        log.error("Senkronizasyon başarısız: %s", exc)
        return error(502, "Dış API'den veri alınamadı.")
    return {"mode": mode, **vars(result)}
