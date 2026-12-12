"""Puanlama kuralı. Saf fonksiyon: veritabanına, saate ya da başka bir şeye bakmaz."""

EXACT = 3  # tam skor
GOAL_DIFF = 2  # doğru gol farkı (beraberlikte farklı skor da buraya girer: 1-1 / 2-2)
RESULT = 1  # doğru sonuç (1 / X / 2)


def _sign(n: int) -> int:
    return (n > 0) - (n < 0)


def points(pred_home: int, pred_away: int, real_home: int, real_away: int) -> int:
    if pred_home == real_home and pred_away == real_away:
        return EXACT
    if pred_home - pred_away == real_home - real_away:
        return GOAL_DIFF
    if _sign(pred_home - pred_away) == _sign(real_home - real_away):
        return RESULT
    return 0
