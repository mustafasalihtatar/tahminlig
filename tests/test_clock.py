from datetime import datetime, timezone

from app import clock


def utc(*args) -> datetime:
    return datetime(*args, tzinfo=timezone.utc)


def ist(*args) -> datetime:
    return datetime(*args, tzinfo=clock.ISTANBUL)


def test_week_is_monday_to_monday_in_istanbul():
    start, end = clock.week_bounds(ist(2026, 12, 10, 15, 0))  # Perşembe
    assert start == ist(2026, 12, 7, 0, 0)  # Pazartesi 00:00 İstanbul
    assert end == ist(2026, 12, 14, 0, 0)
    assert start == utc(2026, 12, 6, 21, 0)  # UTC'de bir önceki gün 21:00


def test_week_boundary_sunday_night_and_monday_morning():
    start, end = clock.week_bounds(ist(2026, 12, 13, 12, 0))  # Pazar
    sunday_late = ist(2026, 12, 13, 23, 30)
    monday_early = ist(2026, 12, 14, 0, 30)
    assert start <= sunday_late < end  # Pazar 23:30 bu haftada
    assert not start <= monday_early < end  # Pazartesi 00:30 yeni haftada
    assert clock.week_bounds(monday_early)[0] == ist(2026, 12, 14, 0, 0)


def test_remaining():
    now = utc(2026, 12, 12, 10, 0)
    assert clock.remaining(utc(2026, 12, 12, 12, 14), now) == "2 sa 14 dk"
    assert clock.remaining(utc(2026, 12, 12, 10, 9), now) == "9 dk"
    assert clock.remaining(utc(2026, 12, 14, 13, 0), now) == "2 gün 3 sa"
