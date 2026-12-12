"""Zaman: "şimdi" tek yerden gelir, saatler İstanbul'a göre gösterilir.

Veritabanında her zaman UTC saklanır; İstanbul saatine sadece ekranda ve
"bu hafta" sınırını bulurken çevrilir.
"""

from datetime import date, datetime, timedelta, timezone

# Türkiye 2016'dan beri yaz saati uygulamıyor, yıl boyu UTC+3.
# zoneinfo("Europe/Istanbul") Windows'ta ek bir paket (tzdata) ister;
# yeni kütüphane eklememek için sabit +3 saat farkı kullanıyoruz.
ISTANBUL = timezone(timedelta(hours=3), "Europe/Istanbul")

DAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
DAYS_SHORT = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
          "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def now() -> datetime:
    """Şu anki zaman (UTC). Testler bu fonksiyonu değiştirerek zamanı kontrol eder."""
    return datetime.now(timezone.utc)


def to_istanbul(moment: datetime) -> datetime:
    return moment.astimezone(ISTANBUL)


def start_of_day(moment: datetime) -> datetime:
    """İstanbul'a göre o günün 00:00'ı (UTC olarak)."""
    local = to_istanbul(moment).replace(hour=0, minute=0, second=0, microsecond=0)
    return local.astimezone(timezone.utc)


def week_bounds(moment: datetime) -> tuple[datetime, datetime]:
    """İçinde bulunulan haftanın [Pazartesi 00:00, sonraki Pazartesi 00:00) aralığı, UTC olarak.

    Hafta İstanbul saatine göre hesaplanır: Pazar 23:30 maçı o haftaya,
    Pazartesi 00:30 maçı yeni haftaya sayılır.
    """
    local = to_istanbul(moment)
    monday = (local - timedelta(days=local.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return monday.astimezone(timezone.utc), (monday + timedelta(days=7)).astimezone(timezone.utc)


def day_label(day: date, today: date) -> str:
    if day == today:
        return "Bugün"
    if day == today + timedelta(days=1):
        return "Yarın"
    return DAYS[day.weekday()]


def date_text(day: date) -> str:
    return f"{day.day} {MONTHS[day.month - 1]}"


def range_text(start: date, end: date) -> str:
    """Kısa tarih aralığı: '7–13 Ara' ya da '29 Ara–4 Oca'."""
    if start.month == end.month:
        return f"{start.day}–{end.day} {MONTHS[end.month - 1][:3]}"
    return f"{start.day} {MONTHS[start.month - 1][:3]}–{end.day} {MONTHS[end.month - 1][:3]}"


def remaining(until: datetime, current: datetime) -> str:
    """Kalan süre, kısa: '2 gün 3 sa', '2 sa 14 dk', '9 dk'."""
    minutes = max(0, int((until - current).total_seconds() // 60))
    days, rest = divmod(minutes, 24 * 60)
    hours, mins = divmod(rest, 60)
    if days:
        return f"{days} gün {hours} sa"
    if hours:
        return f"{hours} sa {mins} dk"
    return f"{mins} dk"
