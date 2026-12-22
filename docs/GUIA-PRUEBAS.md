# UrbanPulse Bilbao — Guía de pruebas y defensa

Guion para probar el prototipo y explicar, en cada paso, **qué hace**, **por qué está
diseñado así** y **a qué punto del enunciado responde**.

## 0. Arranque

```bash
bash scripts/start.sh            # construye y levanta los 5 contenedores; espera a que estén sanos
docker compose ps                # db, mobility-service, user-service, gateway, web → "healthy"/"running"
```

| Contenedor | Qué es | Enunciado |
|---|---|---|
| `db` | PostgreSQL 16 + PostGIS, **dos bases de datos con dos roles** (`users_db`, `mobility_db`) | §3 data stores · §4 PostgreSQL · §5 qué BD guarda cada entidad |
| `mobility-service` | Python + FastAPI (ingesta, rutas, exposición, IA opcional) | §3 *backend service in Python (FastAPI)* |
| `user-service` | Node.js + Express + TypeScript (usuarios, JWT, rutas guardadas, viajes) | §3 *backend service in Node.js* |
| `gateway` | Node.js + Express: único punto de entrada, JWT, proxy, orquestación | §3 *Gateway that orchestrates the services* |
| `web` | SPA HTML5 + TypeScript + Vite + Leaflet servida por nginx | §3 *web client HTML5/TS* · §6 SPA |

## 1. Demo automática de la API (≈1 min)

```bash
bash scripts/demo.sh
```

Ejecuta 27 pasos (38 comprobaciones) contra el Gateway e imprime para cada uno la
explicación y el punto del enunciado. Debe terminar con `28 correctos · 0 fallidos`.

| Paso | Qué demuestra | Enunciado |
|---|---|---|
| 1–2 | Gateway como único punto de entrada; health agregado | §3 |
| 3 | GBFS Bilbaobizi → PostGIS → GeoJSON | §5 open data · Core 1 |
| 4 | Calidad del aire Open Data Euskadi (adaptador + fallback) | §5 · Core 1 |
| 5 | Geocodificación (ORS o gazetteer) | §5 API REST externa |
| 6 | Ruta saludable: ORS + muestreo PostGIS + IDW + CO₂ + puntuación | Core 2 · §3 · §4 |
| 7 | Errores del contrato (400/422 con `{code,message,requestId}`) | §4 OpenAPI/REST |
| 8–9 | Registro/login, bcrypt, JWT, RGPD | §4 OAuth2/JWT · §7 |
| 10 | El Gateway valida el JWT y no se puede suplantar `X-User-Id` | §3 seguridad |
| 11–12 | Llamada **servicio→servicio** (Node → Python `/internal`) | §3 *RESTful APIs between components* |
| 13 | Estadísticas de CO₂ | Core 4 |
| 14 | **Orquestación** `/api/dashboard` (5 llamadas en paralelo) | §3 *Gateway that orchestrates* |
| 15 | `/internal` bloqueado (incluso ofuscado) | §3 |
| 16–17 | Exportar y borrar datos | §7 RGPD |
| 18 | Puntos de interés de **Wikidata** vía SPARQL | §4 DBpedia/Wikidata · §5 Web de Datos |
| 19 | POIs a lo largo de la ruta (cruce espacial PostGIS) | §5 integración con datos propios |
| 20 | Superficie estimada de NO₂ (IDW, rejilla 400 m) | Core 1 · análisis de datos |

## 2. Pruebas en el navegador (SPA)

Abre el puerto **5173** (Codespaces: pestaña *Ports*).

1. **Mapa en vivo** — puntos verdes/ámbar/rojos = estaciones Bilbaobizi (color según bicis
   disponibles); círculos grandes = estaciones de calidad del aire con el color del índice
   europeo (EAQI). Pulsa uno para ver NO₂/PM10 y la hora. Los checkboxes *Live layers*
   ocultan/muestran capas sin recargar.
   → Core 1 · §6 *por qué SPA*: el mapa conserva zoom y capas; los datos se refrescan con
   `fetch()` (bicis cada 60 s, aire cada 10 min).
2. **Planificar ruta** — escribe "Moyúa" y "San Mamés" (autocompletado) **o** haz clic en el
   mapa (A = origen, B = destino). Elige *Bike* y *Cleanest air* → *Plan route*.
   Aparecen hasta 3 rutas de colores; la **recomendada** está resaltada. Cada tarjeta muestra
   tiempo, distancia, subida, **exposición** (verde < 0,75 · amarillo < 1 · rojo ≥ 1 respecto
   a la guía OMS) y **CO₂ ahorrado**. Cambia a *Fastest* y vuelve a planificar: la
   recomendación puede cambiar → la prioridad cambia los pesos de la puntuación.
   → Core 2. Sin `ORS_API_KEY` las rutas salen **discontinuas** con un aviso (fallback).
3. **Registro** — *Log in → Create account*. Fíjate en las dos casillas: histórico de viajes
   (opt-in) y política de privacidad (obligatoria). → §4 JWT · §7 RGPD.
4. **Guardar y registrar viaje** — vuelve al mapa, planifica, pulsa *Save* (nombre editable)
   y *I did this trip*. → Core 3 y 4; el CO₂ lo calcula el servidor, no el navegador.
5. **Perfil** — *My profile*: KPIs de CO₂/km/viajes/exposición de 30 días, estado del aire y
   de Bilbaobizi **ahora** (todo viene de una sola llamada a `/api/dashboard`), viajes
   recientes, rutas guardadas (*Show on map*, *Log trip*, *Rename*, *Delete*).
6. **Privacidad** — *Download my data* descarga el JSON; desactiva el histórico y prueba
   *I did this trip*: aparece el error 403 explicado. *Delete my account* lo borra todo.
7. **Web de Datos y análisis** — en *Live layers* activa **Points of interest (Wikidata)**:
   puntos morados con foto, descripción y enlaces a Wikipedia/Wikidata. Planifica una ruta: bajo
   las tarjetas aparece **"Along this route"** con los POIs numerados en orden de paso (clic →
   centra el mapa). Pulsa una estación de calidad del aire: el popup dibuja las **últimas 48 h**
   de NO₂ y PM10. En **Estimated pollution** elige *NO₂ surface*: celdas de 400 m coloreadas
   con el índice europeo, solo cerca de las estaciones (no se extrapola).
   → §4 *DBpedia/Wikidata* · §5 *Web of Data* · Core 1.
8. **Asistente (opcional)** — panel *Assistant* del mapa. Sin `OPENAI_API_KEY` ni `GEMINI_API_KEY` responde que
   no está configurado (503 controlado). Con clave: "ruta en bici limpia de Moyúa a San
   Mamés" → el LLM llama a la herramienta `plan_route` y la ruta se dibuja en el mapa.
   → Funcionalidad opcional · §4 *third-party LLM API*.
9. **Iniciar sesión con Google / GitHub / Claude** — solo si has puesto el `CLIENT_ID` y el
   `CLIENT_SECRET` del proveedor en tu `.env` (ver README, *Social sign-in*) y has registrado la
   redirect URI `http://localhost:5173/api/auth/oauth/<proveedor>/callback`. En *Log in*
   aparece **Continue with …**; tras aceptar en el proveedor vuelves a *My profile* ya dentro.
   En *Your data* se ve **Sign-in methods** (p. ej. "Google" o "email + password, Claude").
   Si ya tenías cuenta con el mismo email verificado, se vincula a esa cuenta en vez de crear
   otra. → §4 Autenticación (OAuth 2.0 + OpenID Connect, PKCE) · §7 RGPD (solo nombre y email).
10. **Linked Data** — abre cualquier estación o POI del mapa: abajo aparece *Linked Data: Turtle ·
    JSON-LD*. Es la descripción RDF de ese recurso con una IRI propia; los POIs llevan `owl:sameAs`
    a Wikidata. En la tarjeta *Datos abiertos y APIs* está el dataset entero (VoID).
    → §4-5 Web de Datos: publicamos, no solo consumimos.
11. **Alertas en tiempo real** — guarda una ruta (p. ej. Moyúa → San Mamés). En *Alertas de
    contaminación* el indicador pone *En directo*. Pulsa *Simular un episodio (demo)*: la estación
    se pone roja en el mapa sin recargar y aparece la alerta de tu ruta (y una notificación si las
    activaste). → Server-Sent Events + servicio que reacciona a datos nuevos.
12. **Búsqueda semántica** — en *Buscar lugares* escribe "algo tranquilo con arte cerca de la ría":
    salen museos y parques junto a la ría aunque no contengan esas palabras. La primera vez puede
    decir "coincidencia de texto" mientras el modelo se carga. → embeddings + similitud coseno.
13. **GraphQL** — *Datos abiertos y APIs → Explorador GraphQL* y pega
    `{ airQualityStations { name level measurements(hours: 6) { measuredAt value } } }`.
14. **PWA** — en Chrome, botón *Instalar app* arriba (o el icono de la barra de direcciones). En
    DevTools → Network marca *Offline* y recarga: la app sigue abriéndose con los últimos datos.
15. **Zonas por estación más cercana** — en *Contaminación estimada* elige *Zonas de NO₂ (estación
    más cercana)*: Bilbao queda dividido en polígonos (Voronoi/Thiessen), cada uno del color del
    NO₂ de su estación. Pulsa una zona: estación, valor, nivel y superficie. Con *Simular un
    episodio* la zona de esa estación se pone roja al instante. → análisis espacial + tiempo real.
16. **Idiomas** — selector arriba a la derecha: Español / Euskara / English. Los nombres de los POIs
    también cambian (etiquetas de Wikidata en cada idioma).

## 3. Swagger / OpenAPI

Puerto **8080**, ruta `/api/docs`. Selector arriba a la derecha con los 3 contratos:
*Public API (Gateway)*, *User Core Service*, *Mobility & Analytics Service*.
Con *Try it out* puedes lanzar `POST /api/mobility/routes/plans` desde el navegador.
→ §4 *OpenAPI 3.x documentation for the REST APIs*.

## 4. Pruebas de resiliencia (para la defensa)

```bash
# a) Caída de un microservicio → el dashboard sigue respondiendo en modo degradado
docker compose stop mobility-service
#   recarga "My profile": aviso "Some data is temporarily unavailable: airQuality, bikes"
#   (o: curl -H "Authorization: Bearer $TOKEN" localhost:8080/api/dashboard → "degraded")
docker compose start mobility-service

# b) Estado de la ingesta (ok / fallback / error) guardado en la tabla ingestion_run
docker compose exec db psql -U postgres -d mobility_db \
  -c "SELECT source, status, records, started_at FROM ingestion_run ORDER BY id DESC LIMIT 6;"

# c) Separación de bases de datos: cada servicio solo ve la suya
docker compose exec db psql -U postgres -c "\l"          # users_db (users_svc) · mobility_db (mobility_svc)
docker compose exec db psql -U postgres -d mobility_db -c "\dt"

# d) Forzar datos de demostración de calidad del aire (demo sin internet)
echo "AQ_MODE=mock" >> .env && docker compose up -d mobility-service

# e) Rutas reales por calles con desnivel
echo "ORS_API_KEY=tu_clave" >> .env && docker compose up -d mobility-service

# f) Rate limiting del login (21 intentos en un minuto → 429)
for i in $(seq 1 21); do curl -s -o /dev/null -w "%{http_code} " -X POST localhost:8080/api/auth/login \
  -H 'Content-Type: application/json' -d '{"email":"x@y.es","password":"x"}'; done; echo
```

## 5. Trazabilidad enunciado → implementación

| Requisito del enunciado | Dónde está | Cómo demostrarlo |
|---|---|---|
| Servicio Python (FastAPI) | `services/mobility-service/app/` | demo pasos 2–7 · `/api/docs` |
| Servicio Node.js | `services/user-service/src/` | demo pasos 8–13 |
| APIs REST entre componentes | `user-service/src/clients/mobilityClient.ts` → `/internal/...` | demo paso 11 · diagrama de secuencia |
| Gateway que orquesta | `gateway/src/routes/dashboard.ts`, `proxies.ts` | demo paso 14 · prueba 4a |
| Cliente HTML5 + TS, ES modules, `fetch` async/await | `web/src/api/client.ts`, `views/` | apartado 2 |
| Almacén de datos | `infra/postgres/init/` (2 BD, PostGIS) | prueba 4c |
| OpenAPI 3.x | `api/*.openapi.yaml` + `/api/docs` | apartado 3 |
| Datos externos (open data) | `app/ingestion/gbfs.py`, `euskadi_aq.py` | demo pasos 3–4 · prueba 4b |
| API REST externa | `app/routing/ors_client.py` | demo pasos 5–6 |
| Web de Datos (Wikidata, SPARQL) | `app/ingestion/wikidata.py`, `app/routers/pois.py` | demo 18–19 · apartado 2.7 |
| Linked Data (publicación RDF, owl:sameAs Wikidata) | `app/linkeddata.py`, `routers/linked_data.py` | demo 22 · apartado 2.10 |
| Tiempo real (SSE) y alertas | `app/alerts.py`, `routers/events.py`, `components/livePanel.ts` | demo 23–24 · apartado 2.11 |
| Búsqueda semántica (embeddings) | `app/semantic.py` | demo 25 · apartado 2.12 |
| GraphQL | `app/graphql_api.py`, gateway `/api/graphql` | demo 26 · apartado 2.13 |
| Zonas por estación (Voronoi) | `app/zones.py`, `routers/air_quality.py` (`/zones`) | demo 27 · apartado 2.15 |
| PWA e idiomas | `web/public/sw.js`, `web/src/pwa.ts`, `web/src/i18n.ts` | apartados 2.14 y 2.16 |
| LLM de terceros (opcional) | `app/routers/assistant.py` (function calling) | apartado 2.8 |
| Autenticación JWT / endpoints protegidos | `gateway/src/middleware/core.ts`, `authService.ts` | demo pasos 8–10 |
| Inicio de sesión con Google / GitHub / Claude (OAuth 2.0 + OIDC) | `user-service/src/oauth/`, `web/src/oauthReturn.ts` | demo paso 21 · README «Social sign-in» |
| Despliegue real | `docker-compose.prod.yml`, `infra/caddy/`, `.github/workflows/ci.yml` | README |
| RGPD | `consentHistory`, `/users/me/export`, `DELETE /users/me` | demo 16–17 · apartado 2.6 |

## 6. Problemas frecuentes

| Síntoma | Causa / solución |
|---|---|
| `demo.sh` dice que no hay respuesta | El stack aún arranca: `docker compose ps`; espera a `gateway` *healthy* |
| Mapa sin estaciones o con "demo" | El feed externo no responde desde el Codespace → se usan datos de demostración |
| Rutas en línea discontinua | No hay `ORS_API_KEY` → fallback geométrico (esperado) |
| Cambié `.env` y no se nota | `docker compose up -d` (recrea los contenedores afectados) |
| Quiero empezar de cero | `docker compose down -v && bash scripts/start.sh` |
| Ver errores de un servicio | `docker compose logs -f mobility-service` (o `user-service`, `gateway`) |
