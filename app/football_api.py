"""API-Football (api-sports.io) istemcisi.

Anahtar yalnızca istek başlığında gider; hiçbir yere yazdırılmaz.
"""

import logging
from datetime import date

import httpx

BASE_URL = "https://v3.football.api-sports.io"
TIMEOUT = 10  # saniye

log = logging.getLogger(__name__)


class FootballAPIError(Exception):
    """API bir hata mesajı döndü (ör. geçersiz anahtar, plan kısıtı)."""


def make_client(api_key: str, transport: httpx.BaseTransport | None = None) -> httpx.Client:
    # transport: testlerde ağa çıkmamak için httpx.MockTransport verilir.
    return httpx.Client(
        base_url=BASE_URL, headers={"x-apisports-key": api_key}, timeout=TIMEOUT, transport=transport
    )


def fixtures_on(client: httpx.Client, day: date) -> list[dict]:
    """O günün (UTC) bütün maçları. Lig süzmesini çağıran yapar."""
    response = client.get("/fixtures", params={"date": day.isoformat()})
    log.info("API-Football %s: kalan günlük kota %s", day, response.headers.get("x-ratelimit-requests-remaining", "?"))
    response.raise_for_status()
    data = response.json()
    # API, hatada da 200 döner; hata "errors" alanında gelir.
    if data.get("errors"):
        raise FootballAPIError(str(data["errors"]))
    return data.get("response", [])
