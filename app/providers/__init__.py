"""Veri sağlayıcıları: maç verisini dış bir API'den çeken modüller.

Her sağlayıcı modülü aynı "arayüzü" sunar, böylece app.sync hangisiyle konuştuğunu bilmez:

    KEY_ENV                        anahtarın ortam değişkeni adı (hata mesajları için)
    api_key() -> str               anahtar (config'ten), yoksa ""
    make_client(key, transport)    httpx.Client (transport: testlerde MockTransport)
    batches(days) -> list          tarih listesini isteklere böler; her eleman = bir HTTP isteği
    fetch(client, batch) -> list[MatchData]
                                   bir isteği atar; yalnızca bizim organizasyonlarımızın maçlarını,
                                   bizim biçimimize çevrilmiş olarak döner

Hangisinin kullanılacağını DATA_PROVIDER ortam değişkeni seçer (varsayılan api_football).
"""

from dataclasses import dataclass
from datetime import datetime
from types import ModuleType

from app import config


class ProviderError(Exception):
    """API bir hata mesajı döndü (ör. geçersiz anahtar, plan kısıtı)."""


@dataclass
class MatchData:
    """Sağlayıcıdan bağımsız tek maç. app.sync bunu Match satırına yazar."""

    api_id: int  # kaynaklar çakışmasın diye her sağlayıcı kendi aralığını kullanır
    competition: str
    home_team: str
    away_team: str
    home_logo: str | None
    away_logo: str | None
    kickoff_utc: datetime
    status: str
    minute: int | None
    home_goals: int | None
    away_goals: int | None


def safe_logo(url) -> str | None:
    """Yalnızca https adreslerini kabul eder."""
    return url if isinstance(url, str) and url.startswith("https://") else None


def get(name: str | None = None) -> ModuleType:
    """Adı verilen (verilmezse DATA_PROVIDER'daki) sağlayıcı modülü."""
    from app.providers import api_football, football_data

    providers = {"api_football": api_football, "football_data": football_data}
    name = name or config.DATA_PROVIDER
    if name not in providers:
        raise ValueError(f"Bilinmeyen DATA_PROVIDER {name!r}; seçenekler: {', '.join(providers)}")
    return providers[name]
