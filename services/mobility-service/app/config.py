from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    database_url: str = "postgresql+psycopg://mobility_svc:mobility_dev_pw@localhost:5432/mobility_db"
    internal_api_key: str = "dev-internal-key-change-me"

    # --- Ingestion ---
    ingestion_enabled: bool = True
    gbfs_discovery_url: str = "https://bilbao.publicbikesystem.net/customer/gbfs/v3.0/gbfs.json"
    gbfs_interval_s: int = 60
    gbfs_mock_if_empty: bool = True

    aq_mode: Literal["auto", "live", "mock"] = "auto"
    euskadi_aq_base_url: str = "https://api.euskadi.eus/air-quality"
    euskadi_aq_measurements_path: str = "/measurements/hourly/stations/{stationId}/from/{from}/to/{to}"
    euskadi_aq_stations_url: str = "https://api.euskadi.eus/air-quality/stations"
    aq_lookback_hours: int = 24
    # Open Data Euskadi sometimes stops publishing for a day or two: a station with nothing in
    # the last aq_lookback_hours is asked again for this longer window (its latest real data).
    aq_catchup_hours: int = 120
    aq_max_age_hours: int = 3  # spread allowed between a station's value and the network's newest hour
    aq_stale_limit_hours: int = 96  # beyond this the network is considered silent (no exposure data)

    http_timeout_s: float = 10.0

    # --- Web of Data: points of interest from Wikidata ---
    wikidata_enabled: bool = True
    wikidata_sparql_url: str = "https://query.wikidata.org/sparql"
    wikidata_city_qid: str = "Q8692"  # Bilbao
    poi_refresh_hours: int = 24

    # --- Routing ---
    ors_api_key: str = ""
    ors_base_url: str = "https://api.openrouteservice.org"
    ors_fallback_on_error: bool = True
    # Keyless street routing (OSRM on the FOSSGIS servers run by the OSM community)
    osrm_enabled: bool = True
    osrm_base_url: str = "https://routing.openstreetmap.de"
    plan_ttl_hours: int = 24
    sample_step_m: float = 50.0

    # Service area (Greater Bilbao) — WGS84
    area_min_lon: float = -3.05
    area_min_lat: float = 43.20
    area_max_lon: float = -2.85
    area_max_lat: float = 43.33

    # --- CO2 (g CO2 / km). Car: EEA reference average. ---
    car_ef_g_per_km: float = 120.0
    ebike_ef_g_per_km: float = 0.0  # configurable; 0 = tailpipe-equivalent comparison

    # --- Exposure reference values (µg/m³) — WHO 2021 24-h guidelines ---
    who_no2_ugm3: float = 25.0
    who_pm10_ugm3: float = 45.0

    # --- Linked Data: public address used to mint dereferenceable IRIs ---
    public_base_url: str = "http://localhost:5173"

    # --- Real-time events (SSE) ---
    sse_heartbeat_s: float = 10.0  # below the gateway's proxy timeout (15 s)
    demo_tools_enabled: bool = False  # POST /events/demo-spike (dev only)

    # --- Semantic search (multilingual sentence embeddings, run locally) ---
    semantic_enabled: bool = True
    semantic_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    semantic_cache_dir: str = "/opt/models"

    # --- Optional assistant (OpenAI, or Google Gemini through its OpenAI-compatible API) ---
    llm_provider: str = "auto"  # auto | openai | gemini — auto: OpenAI if its key is set, else Gemini
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-lite-latest"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_timeout_s: float = 60.0  # per LLM call (thinking models can be slow)

    def llm(self) -> tuple[str, str, str, str | None] | None:
        """(provider, api_key, model, base_url) of the configured LLM, or None if there is none."""
        p = (self.llm_provider or "auto").lower()
        if p in ("auto", "openai") and self.openai_api_key:
            return ("openai", self.openai_api_key, self.openai_model, None)
        if p in ("auto", "gemini") and self.gemini_api_key:
            return ("gemini", self.gemini_api_key, self.gemini_model, self.gemini_base_url)
        return None

    @property
    def service_area(self) -> tuple[float, float, float, float]:
        return (self.area_min_lon, self.area_min_lat, self.area_max_lon, self.area_max_lat)


@lru_cache
def get_settings() -> Settings:
    return Settings()
