# UrbanPulse Bilbao — Slide content (v2)

Text ready to paste into the deck. Each slide lists **Title**, **Body** and **Visual**.
Slide order follows the assignment sections; the new *API Endpoints* slide is placed
right after the architecture (section 3) because it describes the APIs of that architecture.

---

## Slide 1 — Project title and description  *(Section 1)*

**Title:** UrbanPulse Bilbao

**Subtitle:** Health-aware sustainable mobility for Bilbao, built on open data

**Problem.** In Bilbao, bike-share availability, air-quality readings and route
planning live in separate places. A commuter who wants to walk or cycle has no
easy way to compare routes by how much traffic pollution (NO₂ / PM10) they will
breathe or how much CO₂ they avoid compared to driving.

**Intended users.** Daily commuters and residents who walk, cycle or use
Bilbaobizi e-bikes; visitors exploring the city on foot or by bike.
*(Municipal planners are a future B2G audience; see slide 8.)*

**Main purpose.** Combine live Bilbaobizi data and hourly air-quality data from
Open Data Euskadi into one map, propose route alternatives ranked by exposure,
effort and CO₂ saved, and let registered users track their trips and cumulative
CO₂ savings.

**Visual:** Keep the bike-station photo on the right. **Delete the
"UPLOAD-READY PLACEHOLDER" box** and make sure the purpose text is not covered.

---

## Slide 2 — Main objectives and functionality  *(Section 2)*

**Measurable objectives**
- **O1 · Live open data:** integrate 2 public sources with automatic refresh:
  bike availability every ≤ 60 s, air quality every hour.
- **O2 · Healthy routing:** for any origin and destination in Bilbao, return
  2–3 alternatives with exposure index, elevation gain and CO₂ saved in under
  3 s (p95, excluding upstream outages).
- **O3 · Documented APIs:** 100 % of public endpoints described in OpenAPI 3.0
  and browsable in Swagger UI.
- **O4 · Reproducible:** the whole stack starts with one command
  (`docker compose up`); CI runs automated tests for every service.

**Core functionality (working prototype, 15 Dec)**
1. **Live map:** Bilbaobizi stations (bikes / e-bikes / free docks) and
   air-quality stations (latest NO₂ / PM10, colour-coded level).
2. **Healthy route planner:** mode (walk / bike / e-bike) + priority
   (fastest / cleanest / balanced) → up to 3 scored alternatives drawn on the map.
3. **Accounts:** register, log in (JWT), edit profile, delete account.
4. **Saved routes & trip log:** save an alternative and log trips; a dashboard
   shows cumulative CO₂ saved, distance and average exposure.
5. **API Gateway + OpenAPI docs** for every service.

**Optional / advanced (only if time permits)**
- **AI mobility assistant:** OpenAI function calling over our own API
  ("find me a clean bike route from Moyúa to San Mamés").
- Air-quality history charts per station.
- Web-push alerts when NO₂ near a saved route exceeds a threshold.
- Semantic POI search (vector DB / RAG). *Future evolution.*

**Visual:** keep the two-column layout and add the objectives as a thin band on top.

---

## Slide 3 — Solution architecture  *(Section 3)*

**Body (left column)**
- **Style:** microservices behind a single **API Gateway**, each service with its
  own database (*database-per-service*).
- **Main entry point:** the **API Gateway** (Node.js + Express +
  http-proxy-middleware) on port 8080. It is the only public component. It
  validates JWTs, applies rate limiting and CORS, routes by path prefix, and
  **orchestrates** `GET /api/dashboard` by calling both services in parallel.
- **User Core Service** (Node.js + Express, TypeScript): registration and login
  (bcrypt + JWT), profile, saved routes, trips, CO₂ statistics. Owns `users_db`.
- **Mobility & Analytics Service** (Python + FastAPI): ingests GBFS and air
  quality on a schedule, plans routes through OpenRouteService and scores them.
  Owns `mobility_db` (PostGIS).
- **Communication:** REST/JSON over HTTPS (client → gateway) and HTTP inside a
  private Docker network. One internal service-to-service call: the User
  service gets authoritative route metrics from the Mobility service
  (`/internal/...`, protected by `X-Internal-Key`), so clients cannot fake their
  CO₂ figures.
- **External:** Bilbaobizi GBFS, Open Data Euskadi, OpenRouteService,
  OpenStreetMap tiles (loaded by the browser), OpenAI (optional).

**Visual:** `docs/diagrams/01-architecture.png` (replaces the old diagram).

---

## Slide 4 — API endpoints  *(NEW · Section 3, APIs)*

**Title:** Main API endpoints (via Gateway `/api`)

| Method | Gateway route | Target service | Auth | Purpose |
|---|---|---|---|---|
| POST | `/api/auth/register` | User (Node) | — | Create account, returns JWT |
| POST | `/api/auth/login` | User (Node) | — | Credentials → JWT (1 h) |
| GET | `/api/auth/oauth/{provider}/start` | User ← Google / GitHub / Claude | — | Social sign-in (OAuth 2.0 + OIDC, PKCE) → same JWT |
| GET · PATCH · DELETE | `/api/users/me` | User (Node) | JWT | Profile; DELETE = GDPR erasure |
| GET · POST | `/api/users/me/routes` | User (Node) → Mobility | JWT | List / save a plan alternative |
| GET · POST | `/api/users/me/trips` | User (Node) → Mobility | JWT | Trip history / log a trip |
| GET | `/api/users/me/stats` | User (Node) | JWT | Cumulative CO₂, km, exposure |
| GET | `/api/mobility/bike-stations` | Mobility (FastAPI) | — | Bilbaobizi stations (GeoJSON) |
| GET | `/api/mobility/air-quality/stations` | Mobility (FastAPI) | — | Latest NO₂ / PM10 (GeoJSON) |
| POST | `/api/mobility/routes/plans` | Mobility (FastAPI) → ORS | — | Plan and score up to 3 routes |
| GET | `/api/mobility/geocode?q=` | Mobility (FastAPI) → ORS | — | Address autocomplete |
| GET | `/api/dashboard` | **Gateway (orchestration)** | JWT | Profile + stats + trips + air quality + bikes |
| POST | `/api/assistant/chat` | Mobility (FastAPI) → OpenAI | JWT | *Optional:* AI assistant |

**Footer line:** Full contracts in OpenAPI 3.0.3 (`api/*.yaml`) · Swagger UI at
`/api/docs` · Internal-only: `GET /internal/plans/{id}/alternatives/{i}`.

---

## Slide 5 — Technologies  *(Section 4)*

| Technology | Role in UrbanPulse | Why this one |
|---|---|---|
| **Python 3.12 + FastAPI** | Mobility & Analytics service | Async I/O for the external APIs; Pydantic → automatic OpenAPI 3; good geospatial libraries (Shapely, GeoAlchemy2) |
| **Node.js 22 + Express (TypeScript)** | User Core service + API Gateway | Mature JWT and proxy middleware; ES modules; type safety shared with the SPA |
| **http-proxy-middleware** | Gateway routing | Path rewriting and proxying in a few lines; we keep full control over auth and orchestration |
| **PostgreSQL 16 + PostGIS 3** | `users_db` + `mobility_db` | Relational integrity for users; spatial types and functions (`Point`, `LineString`, `ST_LineInterpolatePoints`) for routes and stations |
| **OpenRouteService API** | Route alternatives + elevation + geocoding | Walking and cycling profiles, alternative routes and elevation in one call, built on OSM. No routing engine to host ourselves |
| **HTML5 + TypeScript + Vite + Leaflet** | SPA web client | Light, no map token needed, ES modules, `fetch()` with async/await |
| **OpenAPI 3.0.3 + Swagger UI** | API documentation | Contract-first design; one spec per service |
| **JWT (HS256) + bcrypt** | Authentication | Stateless auth validated once at the gateway |
| **Docker + Docker Compose** | Packaging and local orchestration | One command starts all 5 containers |
| **GitHub Actions** | CI | Lint, unit tests, OpenAPI lint on every push |
| *OpenAI API (optional)* | AI assistant | Function calling maps natural language to our own endpoints |

**Not used in the core (on purpose):** Qdrant / RAG and GraphQL. Possible future
evolutions, not needed by the core requirements.

---

## Slide 6 — Data model and external data  *(Section 5)*

**Body**

*Where each entity lives*
- **`users_db`** (User service): `APP_USER`, `SAVED_ROUTE`, `TRIP`.
- **`mobility_db` + PostGIS** (Mobility service): `BIKE_STATION`,
  `BIKE_STATION_STATUS` (time series), `AQ_STATION`, `AQ_MEASUREMENT` (hourly
  time series), `ROUTE_PLAN`, `ROUTE_ALTERNATIVE` (`LineString`, 24 h TTL),
  `INGESTION_RUN`.
- Cross-service references (`source_plan_id`) are **logical**, not foreign keys.
  They are resolved through the internal REST API.

*External data sources*

| Source | Endpoint | Format | Frequency | Licence |
|---|---|---|---|---|
| Bilbaobizi (GBFS v3.0) | `https://bilbao.publicbikesystem.net/customer/gbfs/v3.0/gbfs.json` → `station_information`, `station_status` | JSON (GBFS) | every 60 s (respects `ttl`) | CC BY 4.0 |
| Open Data Euskadi: air quality | REST API `https://api.euskadi.eus/air-quality`: `GET /stations` (GeoJSON, 62 stations) + `GET /measurements/hourly/stations/{id}/from/{from}/to/{to}` | JSON | hourly (values are hourly averages) | CC BY 4.0 (attribution: "Open Data Euskadi") |
| OpenRouteService | `https://api.openrouteservice.org/v2/directions/{profile}/geojson`, `/geocode/search` | GeoJSON | on demand (cached 10 min) | Free API key; OSM data under ODbL |
| Base map tiles (OSM data: Esri Streets, CyclOSM, OSM-HOT — user-selectable) | e.g. `https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}` | PNG | client-side | ODbL + provider attribution |

*Robustness.* The air-quality adapter is isolated and configurable (`EUSKADI_AQ_MEASUREMENTS_PATH`, default
`/stations/{stationId}/measurements`); if the live API fails or changes its fields, the service falls back
to realistic demo series for the Europa and Mazarredo stations, clearly labelled as demo data.

*Integration.* APScheduler jobs in FastAPI fetch, validate and normalise the data,
then UPSERT stations and INSERT time-series rows. The route planner samples each
ORS route every 50 m, interpolates NO₂ / PM10 from nearby stations (inverse
distance weighting), and stores the plan with its exposure, elevation and CO₂
metrics. CO₂ saved = distance × 120 g CO₂/km (average-car reference value, European Environment
Agency), configurable via `CAR_EF_G_PER_KM`.

**Visual:** `02a-er-users_db.png` and `02b-er-mobility_db.png` side by side
(or one per half slide), and `03-data-flow.png` on a second slide if space is
tight. Replaces the old ER + data-flow image.

---

## Slide 7 — User interface sketch  *(Section 6)*

**Approach:** **SPA** (HTML5 + TypeScript ES modules + Vite), hash router
(`#/map`, `#/login`, `#/profile`), all data loaded with `fetch()` + async/await.

**Why SPA:** the map is the core of the app. Toggling layers, comparing route
alternatives and refreshing bike availability must happen **without reloading
the map**, which would lose the zoom level, position and loaded layers.

**Main screens**
1. **Map view** (`#/map`): top bar · left panel (origin and destination with
   autocomplete, **mode selector walk / bike / e-bike**, priority fastest /
   cleanest / balanced, layer toggles) · central Leaflet map with stations and
   up to 3 coloured route alternatives · **route cards** (time, distance, ascent,
   exposure badge, CO₂ saved, "Save" / "I did this trip").
2. **Login / Register** (`#/login`): email and password, privacy-policy consent.
3. **My profile / dashboard** (`#/profile`): CO₂ saved this month and in total,
   km by mode, average exposure, recent trips, saved routes (open on map /
   rename / delete), data export and account deletion.
4. *(Optional)* **Assistant drawer:** collapsible chat panel on the map view.

**Visual:** keep the current map mockup but (a) add the mode selector, (b) turn
the chat into a collapsed "Assistant (beta)" tab, and (c) fix the corrupted map
attribution text. Add two small wireframes for Login and Profile. Caption:
*"Illustrative mock-up. Not the final visual design."*

---

## Slide 8 — Real-world deployment and business model  *(Section 7)*

**Deployment**
- **Hosting:** a single EU-region VPS (for example Hetzner or OVH, about 2 vCPU /
  4 GB RAM) running `docker compose` with **Caddy** as the reverse proxy and
  automatic HTTPS. Only ports 80/443 are open, and only the gateway sits behind
  Caddy. Alternative: Render or Railway with managed PostgreSQL.
- **Secrets:** `.env` on the server, never committed (JWT secret, internal key,
  ORS and OpenAI keys).
- **Maintenance:** GitHub Actions CI (lint, tests, OpenAPI lint) builds the
  images; `/api/health` plus `INGESTION_RUN` monitor data freshness; nightly
  `pg_dump` backups kept for 7 days; plan for upstream API changes (GBFS and AQ
  adapters are isolated).
- **Scaling path:** stateless services allow horizontal replicas; Kubernetes
  (k3s) only if load requires it.

**GDPR (basic compliance)**
- Data minimisation: email, display name and hashed password only. No
  continuous location tracking.
- Trip history is **opt-in** (`consent_history`); users can **export**
  (`GET /users/me/export`) and **delete** (`DELETE /users/me`) all their data.
- EU hosting, HTTPS everywhere, bcrypt hashing, server logs rotated after 30 days.
- The optional AI assistant never receives personal identifiers.

**Business model**
- **B2C freemium:** free map and route planning; *Premium* (around €2/month) adds
  NO₂ alerts on saved routes, exposure history and the AI assistant.
- **B2G / B2B (future):** an anonymised, aggregated dashboard of route demand and
  exposure hot-spots for Bilbao City Council (for example to monitor the Low
  Emission Zone), or for companies' sustainable-commuting programmes.
- Open-data licences allow commercial reuse **with attribution**, shown in the app.
