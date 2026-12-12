"""Örnek maçlar ekler: python -m app.seed
Örnek maçları (ve onlara yapılan tahminleri) siler: python -m app.seed --clear

Bazı maçlar bitmiş (skorlu), bazıları canlı, çoğu önümüzdeki günlerde.
Saatler çalıştırıldığı ana göre ayarlanır. Mevcut veriye dokunmaz: her örnek
maçın sabit bir api_id'si var, o api_id zaten varsa maç atlanır.
"""

import sys
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import clock
from app.db import SessionLocal, create_tables
from app.models import FINISHED, LIVE, NOT_STARTED, Match, Prediction

SEED_API_ID_START = 900_001  # gerçek API numaralarıyla çakışmasın diye yüksek

# (organizasyon, ev, deplasman, şimdiden kaç saat sonra, durum, skor)
SAMPLES = [
    ("SL", "Beşiktaş", "Trabzonspor", -50, FINISHED, (2, 2)),
    ("PL", "Arsenal", "Chelsea", -47, FINISHED, (2, 1)),
    ("LL", "Barcelona", "Valencia", -28, FINISHED, (3, 0)),
    ("SA", "Inter", "Napoli", -26, FINISHED, (1, 1)),
    ("BL", "Bayern", "Dortmund", -24, FINISHED, (4, 2)),
    ("L1", "PSG", "Marseille", -22, FINISHED, (0, 1)),
    ("SL", "Samsunspor", "Göztepe", -1, LIVE, (1, 0)),
    ("SL", "Galatasaray", "Fenerbahçe", 3, NOT_STARTED, None),
    ("PL", "Liverpool", "Man City", 4, NOT_STARTED, None),
    ("PL", "Newcastle", "Aston Villa", 6, NOT_STARTED, None),
    ("LL", "Real Madrid", "Sevilla", 7, NOT_STARTED, None),
    ("SA", "Juventus", "Milan", 26, NOT_STARTED, None),
    ("BL", "Leipzig", "Leverkusen", 28, NOT_STARTED, None),
    ("SL", "Başakşehir", "Kasımpaşa", 30, NOT_STARTED, None),
    ("UCL", "Real Madrid", "Bayern", 74, NOT_STARTED, None),
    ("UCL", "Arsenal", "Inter", 76, NOT_STARTED, None),
    ("L1", "Lyon", "Monaco", 100, NOT_STARTED, None),
    ("PL", "Tottenham", "Man United", 122, NOT_STARTED, None),
]
SAMPLE_COUNT = len(SAMPLES)


def seed(db: Session, now: datetime) -> int:
    """Eksik örnek maçları ekler, eklenen sayısını döner."""
    base = now.replace(minute=0, second=0, microsecond=0)
    existing = set(db.scalars(select(Match.api_id)))
    added = 0
    for i, (comp, home, away, hours, status, score) in enumerate(SAMPLES):
        api_id = SEED_API_ID_START + i
        if api_id in existing:
            continue
        db.add(Match(
            api_id=api_id, competition=comp, home_team=home, away_team=away,
            kickoff_utc=base + timedelta(hours=hours), status=status,
            home_goals=score[0] if score else None, away_goals=score[1] if score else None,
        ))
        added += 1
    db.commit()
    return added


def clear(db: Session) -> int:
    """Örnek maçları siler, silinen sayısını döner. Gerçek (API'den gelen) maçlara dokunmaz."""
    is_sample = Match.api_id.between(SEED_API_ID_START, SEED_API_ID_START + SAMPLE_COUNT - 1)
    # Önce tahminler: maça bağlı tahmin varken maç silinemez (yabancı anahtar).
    db.execute(delete(Prediction).where(Prediction.match_id.in_(select(Match.id).where(is_sample))))
    deleted = db.execute(delete(Match).where(is_sample)).rowcount
    db.commit()
    return deleted


if __name__ == "__main__":
    create_tables()
    with SessionLocal() as db:
        if sys.argv[1:] == ["--clear"]:
            print(f"{clear(db)} örnek maç silindi.")
        else:
            print(f"{seed(db, clock.now())} örnek maç eklendi.")
