-- mobility_db — owned by mobility_svc (Mobility & Analytics Service, FastAPI)
-- PostGIS is created by the superuser before this script runs.
SET ROLE mobility_svc;

CREATE TYPE travel_mode AS ENUM ('walking', 'cycling', 'ebike');
CREATE TYPE route_priority AS ENUM ('fastest', 'cleanest', 'balanced');
CREATE TYPE pollutant AS ENUM ('NO2', 'PM10', 'PM2_5', 'O3');

-- ---------- Bilbaobizi (GBFS v3.0) ----------
CREATE TABLE bike_station (
    station_id   varchar(64)  PRIMARY KEY,
    name         varchar(200) NOT NULL,
    geom         geometry(Point, 4326) NOT NULL,
    capacity     integer,
    source       varchar(10)  NOT NULL DEFAULT 'gbfs',   -- gbfs | mock
    updated_at   timestamptz  NOT NULL DEFAULT now()
);
CREATE INDEX bike_station_geom_gix ON bike_station USING GIST (geom);

CREATE TABLE bike_station_status (
    station_id        varchar(64) NOT NULL REFERENCES bike_station(station_id) ON DELETE CASCADE,
    reported_at       timestamptz NOT NULL,
    bikes_available   integer     NOT NULL,
    ebikes_available  integer     NOT NULL DEFAULT 0,
    docks_available   integer     NOT NULL DEFAULT 0,
    is_renting        boolean     NOT NULL DEFAULT true,
    PRIMARY KEY (station_id, reported_at)
);
CREATE INDEX bike_status_latest_idx ON bike_station_status (station_id, reported_at DESC);

-- ---------- Air quality (Open Data Euskadi) ----------
CREATE TABLE aq_station (
    station_id    varchar(64)  PRIMARY KEY,
    name          varchar(200) NOT NULL,
    municipality  varchar(100),
    geom          geometry(Point, 4326) NOT NULL,
    station_type  varchar(50),
    source        varchar(10)  NOT NULL DEFAULT 'euskadi',  -- euskadi | mock
    active        boolean      NOT NULL DEFAULT true
);
CREATE INDEX aq_station_geom_gix ON aq_station USING GIST (geom);

CREATE TABLE aq_measurement (
    station_id   varchar(64) NOT NULL REFERENCES aq_station(station_id) ON DELETE CASCADE,
    measured_at  timestamptz NOT NULL,
    pollutant    pollutant   NOT NULL,
    value_ugm3   numeric(7,2) NOT NULL CHECK (value_ugm3 >= 0),
    validated    boolean     NOT NULL DEFAULT false,
    PRIMARY KEY (station_id, measured_at, pollutant)
);
CREATE INDEX aq_measurement_latest_idx ON aq_measurement (station_id, pollutant, measured_at DESC);

-- ---------- Route plans (24 h TTL) ----------
CREATE TABLE route_plan (
    plan_id            uuid           PRIMARY KEY DEFAULT gen_random_uuid(),
    origin             geometry(Point, 4326) NOT NULL,
    origin_label       varchar(200),
    destination        geometry(Point, 4326) NOT NULL,
    destination_label  varchar(200),
    mode               travel_mode    NOT NULL,
    priority           route_priority NOT NULL,
    routing_source     varchar(10)    NOT NULL,   -- ors | fallback
    aq_reference_hour  timestamptz,
    created_at         timestamptz    NOT NULL DEFAULT now(),
    expires_at         timestamptz    NOT NULL DEFAULT now() + interval '24 hours'
);
CREATE INDEX route_plan_expires_idx ON route_plan (expires_at);

CREATE TABLE route_alternative (
    plan_id         uuid      NOT NULL REFERENCES route_plan(plan_id) ON DELETE CASCADE,
    alt_index       smallint  NOT NULL CHECK (alt_index BETWEEN 0 AND 2),
    geom            geometry(LineString, 4326) NOT NULL,
    distance_m      integer   NOT NULL,
    duration_s      integer   NOT NULL,
    ascent_m        integer   NOT NULL DEFAULT 0,
    descent_m       integer   NOT NULL DEFAULT 0,
    no2_avg_ugm3    numeric(7,2),
    pm10_avg_ugm3   numeric(7,2),
    exposure_index  numeric(6,3),
    co2_saved_g     integer   NOT NULL DEFAULT 0,
    score           numeric(8,4) NOT NULL,
    recommended     boolean   NOT NULL DEFAULT false,
    PRIMARY KEY (plan_id, alt_index)
);
CREATE INDEX route_alternative_geom_gix ON route_alternative USING GIST (geom);

-- ---------- Points of interest (Wikidata, Web of Data) ----------
CREATE TABLE IF NOT EXISTS poi (
    poi_id         varchar(64)  PRIMARY KEY,           -- Wikidata QID (e.g. Q...) or demo:<slug>
    name           varchar(300) NOT NULL,
    description    text,
    category       varchar(20)  NOT NULL,              -- museum|monument|culture|religious|bridge|park|square|sport|attraction
    geom           geometry(Point, 4326) NOT NULL,
    image_url      text,
    wikipedia_url  text,
    source         varchar(10)  NOT NULL DEFAULT 'wikidata',   -- wikidata | demo
    updated_at     timestamptz  NOT NULL DEFAULT now(),
    names          jsonb,                              -- {"es": …, "eu": …, "en": …}
    descriptions   jsonb,
    wikipedia_urls jsonb,
    embedding      real[],                             -- L2-normalised sentence embedding (semantic search)
    embedding_model varchar(120),
    embedding_text_hash char(64)
);
CREATE INDEX IF NOT EXISTS poi_geom_gix ON poi USING GIST (geom);

-- ---------- Ingestion log ----------
CREATE TABLE ingestion_run (
    id           bigserial   PRIMARY KEY,
    source       varchar(20) NOT NULL,          -- gbfs | euskadi_aq
    started_at   timestamptz NOT NULL DEFAULT now(),
    finished_at  timestamptz,
    status       varchar(10) NOT NULL DEFAULT 'running',  -- running | ok | fallback | error
    records      integer     NOT NULL DEFAULT 0,
    error        text
);
CREATE INDEX ingestion_run_source_idx ON ingestion_run (source, started_at DESC);

RESET ROLE;
