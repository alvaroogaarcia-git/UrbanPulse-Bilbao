"""Geocoding: OpenRouteService when a key is configured, offline gazetteer otherwise."""
import logging

from . import gazetteer
from .config import get_settings
from .routing import ors_client

log = logging.getLogger("places")


def search(query: str, limit: int = 5) -> list[dict]:
    if get_settings().ors_api_key:
        try:
            results = ors_client.geocode(query, limit)
            if results:
                return results
        except ors_client.OrsError as exc:
            log.warning("ORS geocoding failed, using gazetteer: %s", exc)
    return gazetteer.search(query, limit)
