"""Sıralama: puanlar veritabanında saklanmaz, her istekte tahminlerden hesaplanır."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import CANCELLED, FINISHED, LIVE, POSTPONED, Match, Membership, Prediction, User
from app.scoring import EXACT, points


@dataclass
class Row:
    user: User
    points: int = 0
    exact: int = 0  # tam skor sayısı (eşitlikte ilk ölçüt)
    settled: int = 0  # puanlanan (bitmiş maça yapılmış) tahmin sayısı
    predicted: int = 0  # toplam tahmin sayısı (bitmemiş maçlar dahil)
    rank: int = 0


EMPTY = (0, 0, 0, 0)


def totals(
    db: Session, user_ids: list[int], start: datetime | None = None, end: datetime | None = None
) -> dict[int, tuple[int, int, int, int]]:
    """Her kullanıcı için (puan, tam skor, sonuçlanan tahmin, toplam tahmin).

    Puanı yalnızca FT maçlar getirir; toplam tahmin sayısı bitmemiş maçları da sayar.
    start/end verilirse sadece başlama saati [start, end) aralığındaki maçlar.
    """
    stmt = (
        select(Prediction, Match)
        .join(Match, Prediction.match_id == Match.id)
        .where(Prediction.user_id.in_(user_ids))
    )
    if start is not None:
        stmt = stmt.where(Match.kickoff_utc >= start, Match.kickoff_utc < end)

    result: dict[int, tuple[int, int, int, int]] = {}
    for pred, match in db.execute(stmt):
        total, exact, settled, predicted = result.get(pred.user_id, EMPTY)
        predicted += 1
        if match.status == FINISHED and match.home_goals is not None and match.away_goals is not None:
            p = points(pred.home_goals, pred.away_goals, match.home_goals, match.away_goals)
            total, exact, settled = total + p, exact + (p == EXACT), settled + 1
        result[pred.user_id] = (total, exact, settled, predicted)
    return result


def rank(users: list[User], user_totals: dict[int, tuple[int, int, int, int]]) -> list[Row]:
    """Sıralar: önce puan, eşitse tam skor sayısı, o da eşitse kullanıcı adı (sadece görünüm sırası).

    Puanı ve tam skoru eşit olanlar aynı sıra numarasını alır (1, 1, 3).
    """
    rows = [Row(u, *user_totals.get(u.id, EMPTY)) for u in users]
    rows.sort(key=lambda r: (-r.points, -r.exact, r.user.username))
    for i, row in enumerate(rows, start=1):
        prev = rows[i - 2] if i > 1 else None
        same = prev is not None and (prev.points, prev.exact) == (row.points, row.exact)
        row.rank = prev.rank if same else i
    return rows


def table(db: Session, users: list[User], start: datetime | None = None, end: datetime | None = None) -> list[Row]:
    return rank(users, totals(db, [u.id for u in users], start, end))


def _started(now: datetime):
    """SQL koşulu: maç başladı (Match.has_started ile aynı kural; ertelenen/iptal edilen hariç)."""
    return (
        or_(Match.status.in_((LIVE, FINISHED)), Match.kickoff_utc <= now),
        Match.status.not_in((POSTPONED, CANCELLED)),
    )


def recent_matches(db: Session, user_ids: list[int], now: datetime, start: datetime, end: datetime):
    """[start, end) aralığında başlamış maçlar (yeniden eskiye) ve bu kullanıcıların tahminleri.

    Döner: [(maç, {user_id: tahmin})]. Başlamamış maçın tahmini asla eklenmez.
    """
    stmt = (
        select(Match)
        .where(*_started(now), Match.kickoff_utc >= start, Match.kickoff_utc < end)
        .order_by(Match.kickoff_utc.desc(), Match.id.desc())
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


def shared_predictions(db: Session, viewer: User, matches: list[Match], now: datetime):
    """Başlamış maçlar için, görüntüleyenle en az bir ligi paylaşanların tahminleri.

    Döner: {maç id: [(kullanıcı, tahmin), ...]}; görüntüleyen (varsa) en üstte, gerisi kullanıcı adına göre.
    Gizlilik kuralı burada: başlamamış maç için hiçbir tahmin döndürülmez.
    """
    started = [m for m in matches if m.has_started(now)]
    if not started:
        return {}
    my_leagues = select(Membership.league_id).where(Membership.user_id == viewer.id)
    mates = select(Membership.user_id).where(Membership.league_id.in_(my_leagues))
    stmt = (
        select(Prediction, User)
        .join(User, Prediction.user_id == User.id)
        .where(Prediction.match_id.in_([m.id for m in started]), Prediction.user_id.in_(mates))
    )
    result: dict[int, list[tuple[User, Prediction]]] = {m.id: [] for m in started}
    for pred, user in db.execute(stmt):
        result[pred.match_id].append((user, pred))
    for entries in result.values():
        entries.sort(key=lambda e: (e[0].id != viewer.id, e[0].username))
    return result
