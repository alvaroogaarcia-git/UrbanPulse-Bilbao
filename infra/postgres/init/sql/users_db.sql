-- users_db — owned by users_svc (User Core Service, Node.js)
-- Executed by the superuser; SET ROLE makes users_svc the owner of every object.
SET ROLE users_svc;

CREATE TYPE travel_mode AS ENUM ('walking', 'cycling', 'ebike');

CREATE TABLE app_user (
    id               uuid         PRIMARY KEY DEFAULT gen_random_uuid(),
    email            varchar(255) NOT NULL,
    password_hash    varchar(100),          -- NULL for accounts created by social sign-in
    display_name     varchar(80)  NOT NULL,
    default_mode     travel_mode  NOT NULL DEFAULT 'walking',
    consent_history  boolean      NOT NULL DEFAULT false,
    created_at       timestamptz  NOT NULL DEFAULT now(),
    updated_at       timestamptz  NOT NULL DEFAULT now(),
    CONSTRAINT email_lowercase CHECK (email = lower(email))
);
CREATE UNIQUE INDEX app_user_email_uk ON app_user (email);

-- Social sign-in identities (Google, GitHub, Claude). One user can link several providers.
CREATE TABLE user_identity (
    provider      varchar(20)  NOT NULL CHECK (provider IN ('google','github','claude')),
    subject       varchar(255) NOT NULL,          -- provider's stable user id ("sub"); opaque
    user_id       uuid         NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    email         varchar(254),
    created_at    timestamptz  NOT NULL DEFAULT now(),
    last_login_at timestamptz,
    PRIMARY KEY (provider, subject),
    UNIQUE (user_id, provider)
);
CREATE INDEX ix_user_identity_user ON user_identity(user_id);

CREATE TABLE saved_route (
    id               uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          uuid          NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    name             varchar(100)  NOT NULL,
    mode             travel_mode   NOT NULL,
    origin_label     varchar(200),
    origin_lat       double precision NOT NULL,
    origin_lon       double precision NOT NULL,
    dest_label       varchar(200),
    dest_lat         double precision NOT NULL,
    dest_lon         double precision NOT NULL,
    distance_m       integer       NOT NULL CHECK (distance_m >= 0),
    duration_s       integer       NOT NULL CHECK (duration_s >= 0),
    ascent_m         integer       NOT NULL DEFAULT 0,
    exposure_index   numeric(6,3),
    co2_saved_g      integer       NOT NULL DEFAULT 0,
    path_geojson     jsonb         NOT NULL,
    source_plan_id   uuid,          -- logical reference to mobility_db.route_plan
    created_at       timestamptz   NOT NULL DEFAULT now()
);
CREATE INDEX saved_route_user_created_idx ON saved_route (user_id, created_at DESC);

CREATE TABLE trip (
    id               uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          uuid          NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    saved_route_id   uuid          REFERENCES saved_route(id) ON DELETE SET NULL,
    source_plan_id   uuid,          -- logical reference to mobility_db.route_plan
    alt_index        smallint,
    mode             travel_mode   NOT NULL,
    distance_m       integer       NOT NULL CHECK (distance_m >= 0),
    exposure_index   numeric(6,3),
    co2_saved_g      integer       NOT NULL DEFAULT 0,
    travelled_at     timestamptz   NOT NULL DEFAULT now(),
    created_at       timestamptz   NOT NULL DEFAULT now(),
    CONSTRAINT trip_origin CHECK (saved_route_id IS NOT NULL OR source_plan_id IS NOT NULL)
);
CREATE INDEX trip_user_travelled_idx ON trip (user_id, travelled_at DESC);

RESET ROLE;
