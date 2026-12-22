# UrbanPulse Bilbao

Health-aware sustainable mobility platform for Bilbao: live **Bilbaobizi** availability,
hourly **air quality** (NO₂ / PM10) with 48 h history and an estimated pollution surface,
**points of interest from Wikidata** (SPARQL, Web of Data) and up to three route alternatives
scored by **pollution exposure, time, climb and CO₂ saved**, listing what you pass on the way. Microservices behind a Node.js API Gateway.

## Run in GitHub Codespaces (zero setup)

**Code → Codespaces → Create codespace on main.** The dev container installs Docker,
Node 22 and Python 3.12, then `scripts/start.sh` builds and starts the whole stack
automatically (first time ≈ 3–5 min; a 4-core machine is faster). When it finishes, the
**Ports** tab shows:

- **5173 — UrbanPulse SPA** (opens in the browser)
- **8080 — API Gateway + Swagger** → add `/api/docs` to the URL

Restart at any time with `bash scripts/start.sh` (add `--logs` to follow logs).
Guided end-to-end test of the whole API (27 steps, 38 checks): `bash scripts/demo.sh` — see **docs/GUIA-PRUEBAS.md**.
Optional: put `ORS_API_KEY` (real street routing) and `OPENAI_API_KEY` or `GEMINI_API_KEY` (assistant) in `.env`,
then run `docker compose up -d` again.

## Quick start (local)

Requirements: Docker with **Compose v2.24+** (Docker Desktop 4.27+).

```bash
cp .env.example .env        # optional: every variable has a dev default
docker compose up --build
```

| URL | What |
|---|---|
| http://localhost:5173 | SPA (map, route planner, login, profile) |
| http://localhost:8080/api/docs | Unified Swagger UI (gateway + both services) |
| http://localhost:8080/api/health | Aggregated health |

First start takes ~1–2 min (image builds + database init). The stack works **fully
offline**: when an external source is unreachable the services fall back to
clearly-labelled demo data (see *Data sources & fallbacks*).

To reset the database: `docker compose down -v`.

> Apple Silicon: `postgis/postgis` may run under amd64 emulation (slower first start, works).

### Try the API from the terminal

```bash
# public: live layers
curl -s localhost:8080/api/mobility/bike-stations | head -c 400; echo
curl -s localhost:8080/api/mobility/air-quality/stations | head -c 400; echo

# plan a route (Plaza Moyúa → San Mamés, by bike, cleanest air first)
PLAN=$(curl -s -X POST localhost:8080/api/mobility/routes/plans -H 'Content-Type: application/json' \
  -d '{"origin":{"lat":43.2630,"lon":-2.9349,"label":"Plaza Moyúa"},"destination":{"lat":43.2642,"lon":-2.9493,"label":"San Mamés"},"mode":"cycling","priority":"cleanest"}')
PLAN_ID=$(echo "$PLAN" | python3 -c 'import sys,json;print(json.load(sys.stdin)["planId"])')

# register (returns a JWT) and log the trip — metrics are fetched server-side
TOKEN=$(curl -s -X POST localhost:8080/api/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"ana@example.es","password":"supersecret","displayName":"Ana","acceptPrivacyPolicy":true,"consentHistory":true}' \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["accessToken"])')
curl -s -X POST localhost:8080/api/users/me/trips -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d "{\"planId\":\"$PLAN_ID\",\"altIndex\":0}"; echo

# orchestrated dashboard (gateway fans out to both services)
curl -s localhost:8080/api/dashboard -H "Authorization: Bearer $TOKEN"; echo

# internal endpoints are never exposed
curl -s -o /dev/null -w '%{http_code}\n' localhost:8080/api/mobility/internal/plans/$PLAN_ID/alternatives/0   # 404
```

## Architecture

| Component | Stack | Port | Owns |
|---|---|---|---|
| `gateway` | Node.js 22 · Express · TypeScript · http-proxy-middleware · jsonwebtoken · express-rate-limit | 8080 (public) | — |
| `services/user-service` | Node.js 22 · Express · TypeScript · pg · zod · bcryptjs · jsonwebtoken | 3001 (internal) | `users_db` |
| `services/mobility-service` | Python 3.12 · FastAPI · SQLAlchemy Core · psycopg 3 · httpx · APScheduler | 8000 (internal) | `mobility_db` (PostGIS) |
| `web` | HTML5 · TypeScript (ES modules) · Vite · Leaflet → served by nginx | 5173 → 80 | — |
| `db` | PostgreSQL 16 + PostGIS 3.4, one instance, **two databases, two roles** | 5432 | — |

Gateway routing (`api/gateway.openapi.yaml`):

| Public prefix | Target | Auth |
|---|---|---|
| `/api/auth/*` | user-service `/auth/*` | public (rate-limited 20/min) |
| `/api/users/*` | user-service `/users/*` | JWT → `X-User-Id` |
| `/api/mobility/*` | mobility-service `/*` | public |
| `/api/assistant/*` | mobility-service `/assistant/*` | JWT (rate-limited 10/min) |
| `/api/dashboard` | **gateway orchestration** (`Promise.allSettled` over 5 calls) | JWT |
| `/api/mobility/internal/*` | **blocked (404)** — also protected by `X-Internal-Key` | — |

Security notes: clients can never send `X-User-Id` / `X-Internal-Key` (stripped at the
edge); JWT is HS256 with issuer + audience; passwords use bcrypt (12 rounds); route
metrics for saved routes/trips are fetched from the mobility service, never trusted
from the client.

Diagrams: `docs/diagrams/*.mmd` (Mermaid source) + `*.png`.

## Data sources & fallbacks

| Source | Use | Licence | If unavailable |
|---|---|---|---|
| Bilbaobizi GBFS v3.0 (`bilbao.publicbikesystem.net/.../gbfs.json`) | bike stations, every 60 s | CC BY 4.0 | 6 demo stations (only if no live data was ever stored) |
| Open Data Euskadi air quality (`api.euskadi.eus/air-quality`: `/stations` + `/measurements/hourly/stations/{id}/from/{from}/to/{to}`) | hourly NO₂/PM10 for every station in Greater Bilbao | CC BY 4.0 — "Open Data Euskadi" | `AQ_MODE=auto`: demo hourly series for **Europa** and **Mazarredo** |
| OpenRouteService | directions, elevation, geocoding | free API key; OSM data ODbL | OSRM street routing → geometric fallback; offline gazetteer |
| OSRM · routing.openstreetmap.de (FOSSGIS) | keyless bike/foot street routing with alternatives (no elevation) | OSM data ODbL, fair use | geometric fallback |
| Base map tiles (OpenStreetMap data): Esri Streets · CyclOSM · OSM-HOT · OSM | base map in the browser, switchable in the map's layer control (choice remembered); `VITE_TILE_URL` adds a custom one | ODbL + provider attribution | switch provider in the layer control (public tile services change access rules: OSM blocks app domains, CARTO now needs a key) |
| Wikidata SPARQL endpoint (`query.wikidata.org`) | points of interest in Bilbao (`wdt:P131* wd:Q8692`): museums, monuments, theatres, churches, bridges, parks, squares, stadiums; image (Commons) and Wikipedia link; refreshed daily | CC0 (images: per-file Commons licence) | 8 demo POIs if never reachable |
| OpenAI (optional) | assistant (function calling) | paid API | endpoint returns 503 |

The air-quality adapter is isolated in `services/mobility-service/app/ingestion/`
(`euskadi_aq.py` + defensive parsers in `parsers.py`). The measurements URL is
`EUSKADI_AQ_BASE_URL + EUSKADI_AQ_MEASUREMENTS_PATH` with placeholders `{stationId}`,
`{from}`, `{to}` (UTC), `{fromDate}`, `{toDate}`; station ids are the numeric ids of `GET /stations`. Every run is logged in `ingestion_run`
(`ok` / `fallback` / `error`) and surfaced in `GET /api/mobility/health`.
Demo data is flagged with `source: "mock"` in the API and "demo data" in the UI.

Routing chain: **OpenRouteService** (with `ORS_API_KEY`: streets + elevation) →
**OSRM** (keyless: streets, no climb) → **geometric fallback** (offline; dashed on the map).

## Web of Data & analytics (mobility-service)

- **Wikidata POIs:** `GET /api/mobility/pois` (GeoJSON) and
  `GET /api/mobility/routes/plans/{planId}/alternatives/{i}/pois` — POIs within 150 m of a route
  (`ST_DWithin`), ordered from start to end (`ST_LineLocatePoint`). Shown as a map layer and as
  "Along this route" in the route card.
- **Air-quality history:** each station popup draws the last 48 h of NO₂ / PM10
  (`GET /api/mobility/air-quality/stations/{id}/measurements`).
- **Estimated pollution surface:** `GET /api/mobility/air-quality/grid?pollutant=NO2|PM10` —
  IDW on 400 m cells from stations with data ≤ 3 h old; cells > 3 km from any station are omitted.
- New tables are added at start-up with `CREATE TABLE IF NOT EXISTS` (`app/schema.py`), so an
  existing database does not need to be reset.

## Linked Data, real time, semantic search, GraphQL, PWA, languages

| Feature | Where | Try it |
|---|---|---|
| **Linked Data** — stations, hourly SOSA observations and POIs as RDF (schema.org, GeoSPARQL, SOSA, Dublin Core, VoID), POIs `owl:sameAs` Wikidata; dereferenceable IRIs, content negotiation (JSON-LD default, Turtle with `Accept: text/turtle` or `?format=ttl`) | `services/mobility-service/app/linkeddata.py`, `routers/linked_data.py` | `/api/mobility/ld/dataset?format=ttl` · "Linked Data: Turtle · JSON-LD" in every map popup |
| **Real-time pollution alerts** — Server-Sent Events stream pushed after every AQ ingestion; the browser asks which saved routes are affected (IDW exposure ≥ WHO guideline or a "poor" station ≤ 500 m) and shows/notifies | `app/alerts.py`, `routers/events.py`, `web/src/components/livePanel.ts` | "Pollution alerts" card → *Simulate an episode (demo)* (`DEMO_TOOLS_ENABLED`, off in production) |
| **Semantic POI search** — local multilingual embeddings (fastembed, paraphrase-multilingual-MiniLM-L12-v2, baked into the image), vectors in `poi.embedding real[]`, cosine similarity in SQL; text fallback | `app/semantic.py`, `GET /api/mobility/pois/search` | "Find places": *algo tranquilo con arte cerca de la ría* |
| **GraphQL** — read-only API (Strawberry) over stations, measurements, POIs and semantic search; GraphiQL explorer | `app/graphql_api.py`; gateway `/api/graphql` | `/api/graphql` in the browser |
| **Air-quality zones (Voronoi)** — the area split into Thiessen polygons by nearest station with recent data (computed in metres, pure Python), each coloured by its NO₂/PM10 EAQI level; recoloured live by SSE updates | `app/zones.py`, `GET /api/mobility/air-quality/zones` | *Estimated pollution → NO₂ zones (nearest station)* |
| **PWA** — installable (manifest, icons), offline app shell, last API responses and map tiles (service worker); personal data cleared on logout | `web/public/sw.js`, `manifest.webmanifest`, `web/src/pwa.ts` | Chrome → *Install app*; DevTools → Network → Offline |
| **Spanish / Basque / English** — UI dictionary, language selector, POI names and descriptions from Wikidata labels in each language (`?lang=es\|eu\|en`) | `web/src/i18n.ts`; Wikidata SPARQL per-language labels | selector in the top bar |

New POI columns (`names`, `descriptions`, `wikipedia_urls`, `embedding`…) are added at start-up
(`app/schema.py`); no database reset is needed.

## Social sign-in: Google, GitHub, Claude (user-service)

Optional. Email + password always works; a "Continue with …" button appears on the login page
only for providers whose `*_CLIENT_ID` **and** `*_CLIENT_SECRET` are set in your local `.env`
(never commit them). After editing `.env`: `docker compose up -d user-service`.

1. Set `PUBLIC_BASE_URL` to the address you open in the browser
   (`http://localhost:5173` locally; `https://<codespace>-5173.app.github.dev` in Codespaces).
2. Register this **redirect URI** at each provider (exact match):
   `${PUBLIC_BASE_URL}/api/auth/oauth/<google|github|claude>/callback`

| Provider | Where to create the client | Notes |
|---|---|---|
| Google | Google Cloud Console → APIs & Services → Credentials → *OAuth client ID* (Web application) | Configure the OAuth consent screen first; in *Testing* add your account as a test user. |
| GitHub | GitHub → Settings → Developer settings → *OAuth Apps* | Callback URL as above; generate a client secret. |
| Claude | Claude Console → *OAuth apps* (Sign in with Claude, **beta**) | Needs a Claude Console organization on the Claude API where you are Admin. Choose *Sign in with Claude for individuals*, **confidential client**, create a client secret. New apps are in testing: only listed test users (max 10) can sign in until Anthropic approves the app. `http://localhost` redirect URIs are allowed. |

**Codespaces, set once:** instead of editing `.env`, store the keys as Codespaces secrets
(github.com → Settings → Codespaces → *New secret*, repository `UrbanPulse-Bilbao`) named
`UP_GITHUB_CLIENT_ID`, `UP_GITHUB_CLIENT_SECRET`, `UP_GOOGLE_CLIENT_ID`, … (secret names can't start
with `GITHUB_`). Every new or restarted codespace picks them up, and `scripts/start.sh` prints the
exact redirect URIs to register.

How it works (`services/user-service/src/oauth/`):
- Authorization code flow; **PKCE S256** and **nonce** for Google and Claude (OpenID Connect),
  state for all. State, nonce, verifier and the consent choice live in a 10-minute, HMAC-signed,
  HttpOnly `SameSite=Lax` cookie, deleted on the callback (single use).
- ID tokens are verified locally against the provider's JWKS (signature ES256/RS256, `iss`,
  `aud`, `exp`, `nonce`); Claude's callback `iss` is checked too (RFC 9207). GitHub (plain OAuth 2.0)
  uses `/user` + verified `/user/emails`.
- Account mapping: a known `(provider, sub)` → that user; otherwise an existing account with the
  same **verified** email gets the identity linked; an existing but *unverified* email is refused
  (prevents account takeover); otherwise a new account is created (no password). Table
  `user_identity`, added at start-up to existing databases.
- The service then issues the usual UrbanPulse JWT and redirects to `/#/oauth?token=…`; the token
  travels in the URL fragment (never sent to a server) and the SPA removes it from the address bar.

## Scoring (mobility-service)

- **Exposure:** each route is sampled every 50 m in PostGIS (`ST_LineInterpolatePoints`);
  NO₂ and PM10 are interpolated by inverse-distance weighting from stations with data
  ≤ 3 h old; `exposure_index` = mean of `(NO₂/25 + PM10/45)/2` (WHO 2021 24-h guidelines,
  so 1.0 = at the guideline).
- **CO₂ saved:** `distance_km × CAR_EF_G_PER_KM` (default **120 g CO₂/km**, reference
  average car value from the European Environment Agency).
- **Score** (lower is better): `w_t·duration + w_e·exposure + w_h·climb`, each normalised
  to the best alternative; weights depend on priority (fastest / cleanest / balanced).

## Repository layout

```text
urbanpulse-bilbao/
├── docker-compose.yml            # dev stack (5 containers), defaults for every variable
├── docker-compose.prod.yml       # + Caddy (HTTPS), only 80/443 published
├── .env.example
├── .github/workflows/ci.yml      # OpenAPI lint · pytest · node tests · web build · docker build
├── api/                          # OpenAPI 3.0.3 contracts (source of truth)
├── docs/diagrams/ · docs/presentation/
├── infra/
│   ├── postgres/init/20_urbanpulse.sh   # roles + databases + schemas (runs once)
│   ├── postgres/init/sql/{users_db,mobility_db}.sql
│   └── caddy/Caddyfile
├── gateway/src/
│   ├── app.ts                    # middleware order: request-id → CORS → strip trusted headers → block internal → docs → rate limit → JWT → proxies
│   ├── security.ts               # isInternalPath (path-normalising), bearer parsing
│   ├── middleware/core.ts        # requestId, requireAuth, errors, access log
│   └── routes/{proxies,dashboard,health,docs}.ts
├── services/user-service/src/
│   ├── routes/{auth,users}.ts    # /auth/*, /users/me/*
│   ├── services/{auth,user,route,trip}Service.ts
│   ├── clients/mobilityClient.ts # X-Internal-Key call
│   ├── schemas/index.ts          # zod (mirrors OpenAPI)
│   └── mappers.ts
├── services/mobility-service/app/
│   ├── main.py · config.py · db.py · repo.py (SQL + PostGIS) · schemas.py (Pydantic)
│   ├── routers/{bikes,air_quality,routes,geocode,internal,assistant,health}.py
│   ├── ingestion/{scheduler,gbfs,euskadi_aq,parsers,mock_data,runlog}.py
│   └── routing/{planner,ors_client,fallback,exposure,scoring,models}.py
└── web/src/
    ├── main.ts · router.ts (hash: #/map #/login #/profile)
    ├── api/{client,types}.ts     # typed fetch wrapper
    ├── views/{mapView,loginView,profileView}.ts
    └── components/{layers,routePanel,chatPanel}.ts
```

## Development without Docker

```bash
# database only
docker compose up db
# mobility service
cd services/mobility-service && pip install -r requirements.txt
DATABASE_URL=postgresql+psycopg://mobility_svc:mobility_dev_pw@localhost:5432/mobility_db uvicorn app.main:app --reload
# user service / gateway (each in its folder)
npm install && npm run build && npm start      # see docker-compose.yml for the env variables
# web
cd web && npm install && npm run dev           # proxies /api to localhost:8080
```

Tests: `pytest -q` (mobility), `npm test` (gateway, user-service).

## Conventions

- JSON in `camelCase`, SQL in `snake_case`; coordinates WGS84 (`[lon, lat]` in GeoJSON).
- Errors everywhere: `{ code, message, details?, requestId }`; `X-Request-Id` is propagated end to end.
- No cross-database foreign keys: `source_plan_id` in `users_db` is a logical reference.
- GDPR: trip history is opt-in (`consentHistory`), `GET /api/users/me/export`, `DELETE /api/users/me` (cascade).
