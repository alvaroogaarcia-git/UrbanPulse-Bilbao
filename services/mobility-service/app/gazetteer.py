"""Offline place lookup used when OpenRouteService geocoding is unavailable.
Approximate coordinates of well-known Bilbao places (demo fallback)."""
import unicodedata

PLACES: list[tuple[str, float, float]] = [
    ("Plaza Moyúa", 43.2630, -2.9349),
    ("San Mamés", 43.2642, -2.9493),
    ("Museo Guggenheim", 43.2687, -2.9340),
    ("Estación de Abando", 43.2610, -2.9262),
    ("Teatro Arriaga", 43.2591, -2.9247),
    ("Casco Viejo", 43.2575, -2.9235),
    ("Universidad de Deusto", 43.2711, -2.9388),
    ("Plaza Indautxu", 43.2612, -2.9411),
    ("Azkuna Zentroa", 43.2593, -2.9392),
    ("Parque de Doña Casilda", 43.2652, -2.9425),
    ("Hospital de Basurto", 43.2617, -2.9548),
    ("Santutxu", 43.2543, -2.9137),
    ("Zorrotzaurre", 43.2730, -2.9530),
    ("Bilbao Intermodal", 43.2590, -2.9500),
    ("Mercado de la Ribera", 43.2562, -2.9230),
]


def _fold(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().strip()


def search(query: str, limit: int = 5) -> list[dict]:
    q = _fold(query)
    if not q:
        return []
    starts = [p for p in PLACES if _fold(p[0]).startswith(q)]
    contains = [p for p in PLACES if q in _fold(p[0]) and p not in starts]
    words = [p for p in PLACES if p not in starts and p not in contains and all(w in _fold(p[0]) for w in q.split())]
    return [{"label": f"{n}, Bilbao", "lat": lat, "lon": lon} for n, lat, lon in (starts + contains + words)[:limit]]
