from __future__ import annotations

import httpx

from app.config import settings


async def geocode_address(address: str) -> dict:
    provider = settings.GEOCODING_PROVIDER.strip().lower()
    url = settings.GEOCODING_API_URL.strip()
    if provider != "nominatim" or not url:
        raise RuntimeError(
            "Address geocoding is unavailable: configure GEOCODING_PROVIDER=nominatim "
            "and GEOCODING_API_URL."
        )

    headers = {"Accept": "application/json", "User-Agent": "OptiFreight-AI/1.0"}
    params: dict[str, str] = {"q": address, "format": "jsonv2", "limit": "1"}
    if settings.GEOCODING_API_KEY:
        params["key"] = settings.GEOCODING_API_KEY

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url, params=params, headers=headers)
            response.raise_for_status()
            body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise RuntimeError("Address geocoding is temporarily unavailable.") from exc

    if not isinstance(body, list) or not body:
        raise RuntimeError("The address could not be resolved. Enter a complete street, city, state and PIN/postal code.")
    first = body[0]
    try:
        lat = float(first["lat"])
        lng = float(first["lon"])
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError("The geocoding provider returned an invalid coordinate.") from exc
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise RuntimeError("The geocoding provider returned an invalid coordinate.")
    return {
        "name": str(first.get("display_name") or address),
        "lat": lat,
        "lng": lng,
    }
