"""CO2 savings and multi-criteria scoring of route alternatives (pure)."""
from dataclasses import dataclass

# (duration, exposure, ascent) weights per priority — lower score is better
WEIGHTS: dict[str, tuple[float, float, float]] = {
    "fastest": (0.8, 0.1, 0.1),
    "cleanest": (0.2, 0.7, 0.1),
    "balanced": (0.4, 0.4, 0.2),
}
ASCENT_SMOOTHING_M = 10.0


@dataclass(frozen=True)
class Candidate:
    duration_s: float
    exposure_index: float | None
    ascent_m: float


def co2_saved_g(distance_m: float, mode: str, car_ef_g_per_km: float, ebike_ef_g_per_km: float = 0.0) -> int:
    """CO2 avoided versus driving the same distance by car."""
    km = distance_m / 1000.0
    mode_ef = ebike_ef_g_per_km if mode == "ebike" else 0.0
    return max(0, round(km * (car_ef_g_per_km - mode_ef)))


def _ratio_to_min(values: list[float]) -> list[float]:
    positive = [v for v in values if v > 0]
    if not positive:
        return [1.0 for _ in values]
    m = min(positive)
    return [v / m if v > 0 else 1.0 for v in values]


def score_alternatives(candidates: list[Candidate], priority: str) -> tuple[list[float], int]:
    """Return (scores, index of the recommended alternative)."""
    if not candidates:
        return [], -1
    w_t, w_e, w_h = WEIGHTS.get(priority, WEIGHTS["balanced"])
    durations = _ratio_to_min([c.duration_s for c in candidates])
    if all(c.exposure_index is not None for c in candidates):
        exposures = _ratio_to_min([c.exposure_index for c in candidates])  # type: ignore[misc]
    else:
        exposures = [1.0] * len(candidates)  # no AQ data → neutral
    ascents = _ratio_to_min([c.ascent_m + ASCENT_SMOOTHING_M for c in candidates])
    scores = [round(w_t * d + w_e * e + w_h * h, 4) for d, e, h in zip(durations, exposures, ascents)]
    best = min(range(len(scores)), key=lambda i: (scores[i], i))
    return scores, best
