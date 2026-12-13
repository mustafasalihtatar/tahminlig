"""Uygulama içi yedek: GitHub Actions çekmeyi geciktirir ya da atlarsa, sayfa açılınca "recent" çekmeyi başlatır.

Koşullar (hepsi gerekli):
  - son başarılı çekmenin üzerinden 20 dakikadan fazla geçmiş,
  - son tetiklemenin üzerinden 20 dakikadan fazla geçmiş (çekme hata verse de sık denenmesin),
  - başlama saatinin üzerinden 110 dakikadan fazla geçtiği halde hâlâ FT olmayan bir maç var.
Çekme arka planda çalışır (BackgroundTasks), sayfa beklemez. İki çekme aynı anda çalışmaz.
"""

import logging
import threading
from datetime import datetime, timedelta

import httpx
from fastapi import BackgroundTasks
from sqlalchemy import Engine, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import providers
from app.models import CANCELLED, FINISHED, POSTPONED, Match, SyncState
from app.providers import ProviderError
from app.sync import sync

log = logging.getLogger(__name__)

INTERVAL = timedelta(minutes=20)  # son çekmeden ve son tetiklemeden sonra beklenecek süre
OVERDUE = timedelta(minutes=110)  # maç başlangıcından sonra, bitmiş olması beklenen süre
LOOKBACK = timedelta(days=1)  # "recent" dünden başlar; daha eski maçı çekme getirmez, bakmaya değmez

# Tek süreçte aynı anda tek çekme. (Birden fazla süreç çalışırsa kilit onları kapsamaz; Render'da tek süreç var.)
_running = threading.Lock()


def has_overdue_match(db: Session, now: datetime) -> bool:
    """Başlamasının üzerinden 110 dakikadan fazla geçmiş, FT olmayan (ertelenen/iptal hariç) maç var mı?"""
    stmt = (
        select(Match.id)
        .where(
            Match.kickoff_utc < now - OVERDUE,
            Match.kickoff_utc >= (now - LOOKBACK).replace(hour=0, minute=0, second=0, microsecond=0),
            Match.status.not_in((FINISHED, POSTPONED, CANCELLED)),
        )
        .limit(1)
    )
    return db.scalar(stmt) is not None


def claim_trigger(db: Session, now: datetime) -> bool:
    """Tetikleme hakkını alır: son tetikleme 20 dakikadan eskiyse zamanı yazar, True döner.

    Tek bir UPDATE ile yapılır; iki istek aynı anda gelirse yalnızca biri satırı değiştirebilir.
    """
    if db.get(SyncState, 1) is None:
        try:
            db.add(SyncState(id=1))
            db.commit()
        except IntegrityError:  # aynı anda başka istek oluşturdu
            db.rollback()
    result = db.execute(
        update(SyncState)
        .where(
            SyncState.id == 1,
            or_(SyncState.last_trigger_utc.is_(None), SyncState.last_trigger_utc <= now - INTERVAL),
        )
        .values(last_trigger_utc=now)
    )
    db.commit()
    return result.rowcount == 1


def fetch_recent(engine: Engine) -> None:
    """Arka plan işi: kendi veritabanı oturumuyla "recent" çekme yapar. Hata sayfayı etkilemez."""
    if not _running.acquire(blocking=False):
        log.info("Yedek çekme atlandı: başka bir çekme sürüyor")
        return
    try:
        provider = providers.get()
        if not provider.api_key():
            log.warning("Yedek çekme atlandı: %s tanımlı değil", provider.KEY_ENV)
            return
        with Session(engine) as db, provider.make_client(provider.api_key()) as client:
            result = sync(db, client, "recent", provider=provider)
        log.info("Yedek çekme bitti: %d istek, %d yeni, %d güncellendi", result.requests, result.added, result.updated)
    except (httpx.HTTPError, ProviderError) as exc:
        log.error("Yedek çekme başarısız: %s", exc)
    except Exception:
        log.exception("Yedek çekme beklenmedik şekilde başarısız oldu")
    finally:
        _running.release()


def maybe_refresh(db: Session, background: BackgroundTasks, now: datetime) -> bool:
    """Koşullar sağlanıyorsa çekmeyi arka plana ekler. Eklendiyse True döner."""
    state = db.get(SyncState, 1)
    last_success = state.last_success_utc if state else None
    if last_success is not None and now - last_success <= INTERVAL:
        return False
    if not has_overdue_match(db, now):
        return False
    if not claim_trigger(db, now):
        return False
    background.add_task(fetch_recent, db.get_bind())
    return True
