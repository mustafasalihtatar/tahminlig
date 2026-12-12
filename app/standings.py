"""Sıralama: puanlar veritabanında saklanmaz, her istekte tahminlerden hesaplanır."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import CANCELLED, FINISHED, LIVE, POSTPONED, Match, Prediction, User
from app.scoring import EXACT, points


@dataclass
class Row:
    user: User
    points: int = 0
    exact: int = 0  # tam skor sayısı (eşitlikte ilk ölçüt)
    predicted: int = 0  # puanlanan (bitmiş maça yapılmış) tahmin sayısı
    rank: int = 0


def totals(
    db: Session, user_ids: list[int], start: datetime | None = None, end: datetime | None = None
) -> dict[int, tuple[int, int, int]]:
    """Her kullanıcı için (puan, tam skor, tahmin sayısı). Sadece FT maçlar sayılır.

    start/end verilirse sadece başlama saati [start, end) aralığındaki maçlar.
    """
    stmt = (
        select(Prediction, Match)
        .join(Match, Prediction.match_id == Match.id)
        .where(Prediction.user_id.in_(user_ids), Match.status == FINISHED)
    )
    if start is not None:
        stmt = stmt.where(Match.kickoff_utc >= start, Match.kickoff_utc < end)

    result: dict[int, tuple[int, int, int]] = {}
    for pred, match in db.execute(stmt):
        if match.home_goals is None or match.away_goals is None:
            continue
        p = points(pred.home_goals, pred.away_goals, match.home_goals, match.away_goals)
        total, exact, count = result.get(pred.user_id, (0, 0, 0))
        result[pred.user_id] = (total + p, exact + (p == EXACT), count + 1)
    return result


def rank(users: list[User], user_totals: dict[int, tuple[int, int, int]]) -> list[Row]:
    """Sıralar: önce puan, eşitse tam skor sayısı, o da eşitse kullanıcı adı."""
    rows = [Row(u, *user_totals.get(u.id, (0, 0, 0))) for u in users]
    rows.sort(key=lambda r: (-r.points, -r.exact, r.user.username))
    for i, row in enumerate(rows, start=1):
        row.rank = i
    return rows


def table(db: Session, users: list[User], start: datetime | None = None, end: datetime | None = None) -> list[Row]:
    return rank(users, totals(db, [u.id for u in users], start, end))


def recent_matches(db: Session, user_ids: list[int], now: datetime, limit: int = 5):
    """Başlamış son maçlar ve bu kullanıcıların o maçlardaki tahminleri.

    Döner: [(maç, {user_id: tahmin})]. Başlamamış maçın tahmini asla eklenmez.
    """
    stmt = (
        select(Match)
        .where(or_(Match.status.in_((LIVE, FINISHED)), Match.kickoff_utc <= now))
        .where(Match.status.not_in((POSTPONED, CANCELLED)))
        .order_by(Match.kickoff_utc.desc(), Match.id.desc())
        .limit(limit)
    )
    matches = [m for m in db.scalars(stmt) if m.has_started(now)]
    preds = db.scalars(
        select(Prediction).where(
            Prediction.match_id.in_([m.id for m in matches]), Prediction.user_id.in_(user_ids)
        )
    )
    by_match: dict[int, dict[int, Prediction]] = {m.id: {} for m in matches}
    for p in preds:
        by_match[p.match_id][p.user_id] = p
    return [(m, by_match[m.id]) for m in matches]
