import pytest

from app.scoring import points


@pytest.mark.parametrize(
    "tahmin, gercek, beklenen",
    [
        ((2, 1), (2, 1), 3),  # tam skor, ev sahibi kazanır
        ((0, 0), (0, 0), 3),  # tam skor, golsüz beraberlik
        ((1, 3), (1, 3), 3),  # tam skor, deplasman kazanır
        ((1, 1), (2, 2), 2),  # beraberlik, farklı skor: gol farkı (0) doğru
        ((3, 3), (0, 0), 2),  # aynı durum, ters yönde
        ((2, 0), (3, 1), 2),  # gol farkı +2 doğru
        ((0, 1), (1, 2), 2),  # gol farkı -1 doğru
        ((1, 0), (3, 0), 1),  # sadece sonuç (1) doğru
        ((0, 2), (1, 2), 1),  # sadece sonuç (2) doğru
        ((4, 1), (1, 0), 1),  # sonuç doğru, fark yanlış
        ((1, 0), (0, 1), 0),  # ters sonuç
        ((1, 1), (2, 1), 0),  # beraberlik dedi, ev sahibi kazandı
        ((2, 1), (1, 1), 0),  # ev sahibi dedi, beraberlik oldu
        ((0, 0), (0, 3), 0),  # beraberlik dedi, deplasman kazandı
    ],
)
def test_points(tahmin, gercek, beklenen):
    assert points(*tahmin, *gercek) == beklenen
