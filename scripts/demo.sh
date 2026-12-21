#!/usr/bin/env bash
# UrbanPulse Bilbao — demo guiada + smoke test de toda la API a través del Gateway.
# Cada paso explica QUÉ hace, POR QUÉ y a qué punto del ENUNCIADO corresponde.
#
#   bash scripts/demo.sh              # contra http://localhost:8080/api
#   API=https://mi-host/api bash scripts/demo.sh
#   bash scripts/demo.sh --fast       # sin pausas entre pasos
set -uo pipefail
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

API="${API:-http://localhost:8080/api}"
PAUSE=1; [ "${1:-}" = "--fast" ] && PAUSE=0
PASS=0; FAIL=0
BODY=""; CODE=""

B=$'\e[1m'; D=$'\e[2m'; G=$'\e[32m'; R=$'\e[31m'; C=$'\e[36m'; Y=$'\e[33m'; N=$'\e[0m'

# ---------------------------------------------------------------- helpers
req() { # req METHOD PATH [JSON_BODY] [TOKEN] [EXTRA_HEADER]
  local m=$1 p=$2 b=${3:-} t=${4:-} h=${5:-}
  local args=(-s -o /tmp/urbanpulse_body -w '%{http_code}' -X "$m" "$API$p" -H 'Accept: application/json')
  [ -n "$b" ] && args+=(-H 'Content-Type: application/json' --data "$b")
  [ -n "$t" ] && args+=(-H "Authorization: Bearer $t")
  [ -n "$h" ] && args+=(-H "$h")
  CODE=$(curl "${args[@]}" 2>/dev/null || echo 000)
  BODY=$(cat /tmp/urbanpulse_body 2>/dev/null || true)
}

# py 'expresión python sobre d (el JSON de BODY)'
py() { printf '%s' "$BODY" | "$PY" -c '
import sys, json
try:
    d = json.load(sys.stdin)
except Exception:
    d = None
exec(sys.argv[1])' "$1" 2>/dev/null; }

step() { # step N "Título" "§ enunciado" "explicación"
  echo
  echo "${B}${C}━━━ Paso $1 · $2${N}"
  echo "${Y}Enunciado:${N} $3"
  echo "${D}$4${N}"
  [ "$PAUSE" = 1 ] && sleep 1
}

expect() { # expect CODE_ESPERADO "descripción"
  if [ "$CODE" = "$1" ]; then
    PASS=$((PASS+1)); echo "  ${G}✔${N} HTTP $CODE — $2"
  else
    FAIL=$((FAIL+1)); echo "  ${R}✘${N} HTTP $CODE (esperado $1) — $2"
    echo "    ${D}$(printf '%s' "$BODY" | head -c 400)${N}"
  fi
}

# ---------------------------------------------------------------- 0. pre-check
echo "${B}UrbanPulse Bilbao — demo guiada${N}  (API: $API)"
# Python: "python3" en Linux/macOS; en Windows suele ser "python" (y "python3" puede ser
# el acceso directo de Microsoft Store, que existe pero no funciona).
PY=""
for cand in python3 python; do
  if command -v "$cand" >/dev/null 2>&1 && "$cand" -c "import json" >/dev/null 2>&1; then PY="$cand"; break; fi
done
[ -z "$PY" ] && { echo "Necesito Python 3 para leer el JSON (python.org)"; exit 1; }
req GET /health
if [ "$CODE" = "000" ]; then
  echo "${R}No hay respuesta en $API. Arranca antes el stack: bash scripts/start.sh${N}"; exit 1
fi

# ============================================================ ARQUITECTURA
step 1 "Health agregado del Gateway" "§3 Arquitectura — Gateway como punto de entrada único" \
"El Gateway (Node/Express) es el ÚNICO puerto público. /api/health lo responde el propio
Gateway: consulta en paralelo /health de los dos microservicios y agrega el resultado."
req GET /health
expect 200 "gateway + user-service + mobility-service operativos"
py 'print("  servicios:", d["services"])'

step 2 "Estado del microservicio de movilidad (FastAPI)" "§3 Servicio Python/FastAPI · §5 Datos externos" \
"Petición a /api/mobility/health: el Gateway reescribe /api/mobility/* → mobility-service/*.
Muestra cuándo se ingirieron por última vez GBFS y calidad del aire, y si el enrutado usa
OpenRouteService (con API key) o el fallback geométrico."
req GET /mobility/health
expect 200 "mobility-service responde a través del proxy"
py 'print("  GBFS último OK:", d.get("gbfsLastSuccess")); print("  Calidad aire último OK:", d.get("aqLastSuccess"), "· estado:", d.get("aqLastStatus")); print("  Enrutado:", d.get("routing"), "· Asistente IA:", d.get("assistantEnabled"))'

# ============================================================ DATOS ABIERTOS
step 3 "Estaciones Bilbaobizi en GeoJSON" "§5 Open data (GBFS v3.0, CC BY 4.0) · §4 PostgreSQL+PostGIS · Core 1 (mapa en vivo)" \
"Un job APScheduler descarga el feed GBFS cada 60 s, lo normaliza y lo guarda en mobility_db
(BIKE_STATION + BIKE_STATION_STATUS, serie temporal). La API devuelve un FeatureCollection
GeoJSON con la última disponibilidad de cada estación (consulta LATERAL + geometría PostGIS)."
req GET /mobility/bike-stations
expect 200 "FeatureCollection de estaciones"
py 'f=d["features"]; src=sorted({x["properties"]["source"] for x in f}); total=sum((x["properties"]["bikesAvailable"] or 0) for x in f)
print("  ", len(f), "estaciones · bicis disponibles:", total, "· origen:", src, "(mock = feed no accesible)")
for x in f[:3]: print("   -", x["properties"]["name"], "→", x["properties"]["bikesAvailable"], "bicis")'

step 4 "Calidad del aire (NO₂ / PM10)" "§5 Open Data Euskadi (CC BY 4.0) · Core 1 · adaptador aislado + fallback" \
"Job horario (HH:15): adaptador configurable (EUSKADI_AQ_MEASUREMENTS_PATH) que lee el catálogo
de estaciones y sus mediciones horarias. Si la API falla o cambia de formato, AQ_MODE=auto
carga series realistas de Europa y Mazarredo marcadas como 'mock'. El nivel es el índice
europeo EAQI (peor de NO₂ y PM10)."
req GET /mobility/air-quality/stations
expect 200 "estaciones con última medición horaria"
py 'for x in d["features"]:
    p=x["properties"]; print("   -", p["name"] + ": NO2=" + str(p["no2"]), "PM10=" + str(p["pm10"]), "µg/m³ →", p["level"], "(" + p["source"] + ")")'
AQ_ID=$(py 'print(d["features"][0]["properties"]["stationId"] if d and d["features"] else "")')
if [ -n "$AQ_ID" ]; then
  req GET "/mobility/air-quality/stations/$AQ_ID/measurements?pollutant=NO2"
  expect 200 "serie horaria de NO₂ de la estación $AQ_ID"
  py 'print("  ", len(d), "valores horarios; último:", d[-1]["measuredAt"], "=", d[-1]["valueUgm3"], "µg/m³") if d else print("  sin datos")'
fi

step 5 "Geocodificación" "§5 API REST externa (OpenRouteService) con fallback" \
"Autocompletado de direcciones limitado al área de Bilbao. Con ORS_API_KEY usa el geocoder
de OpenRouteService; sin clave, un gazetteer offline de lugares conocidos."
req GET "/mobility/geocode?q=moyua"
expect 200 "resultados para 'moyua'"
py '[print("   -", p["label"], p["lat"], p["lon"]) for p in d[:3]]'

# ============================================================ RUTA SALUDABLE
step 6 "Planificar ruta saludable (bici, prioridad 'aire limpio')" "Core 2 · §3 FastAPI · §4 PostGIS · lógica propia" \
"1) Pide hasta 3 alternativas a ORS (o fallback). 2) Muestrea cada ruta cada 50 m con
ST_LineInterpolatePoints (PostGIS). 3) Interpola NO₂/PM10 por IDW desde las estaciones.
4) Índice de exposición (1.0 = guía OMS 2021), CO₂ ahorrado (120 g/km, ref. EEA) y
puntuación ponderada según la prioridad. 5) Guarda el plan 24 h y devuelve 201 + Location."
ROUTE='{"origin":{"lat":43.2630,"lon":-2.9349,"label":"Plaza Moyúa"},"destination":{"lat":43.2642,"lon":-2.9493,"label":"San Mamés"},"mode":"cycling","priority":"cleanest"}'
req POST /mobility/routes/plans "$ROUTE"
expect 201 "plan creado"
PLAN_ID=$(py 'print(d["planId"])')
py 'print("   planId =", d["planId"], "· enrutado =", d["routingSource"])
for a in d["alternatives"]:
    print("   opción", a["altIndex"] + 1, ":", a["distanceM"], "m ·", round(a["durationS"] / 60), "min · subida", a["ascentM"], "m · exposición", a["exposure"]["index"], "· CO2 ahorrado", a["co2SavedG"], "g", "← RECOMENDADA" if a["recommended"] else "")'

step 7 "Validación y errores del contrato" "§4 OpenAPI 3 / diseño REST" \
"Los errores siguen siempre el formato {code, message, requestId}. Fuera del área de servicio
→ 422 ROUTE_OUT_OF_AREA; JSON inválido según el esquema → 400 VALIDATION_ERROR."
req POST /mobility/routes/plans '{"origin":{"lat":40.4168,"lon":-3.7038},"destination":{"lat":43.2642,"lon":-2.9493},"mode":"walking"}'
expect 422 "origen en Madrid rechazado"
py 'print("  ", d.get("code"), "-", d.get("message"))'
req POST /mobility/routes/plans '{"origin":{"lat":43.26},"mode":"plane"}'
expect 400 "cuerpo inválido rechazado"
py 'print("  ", d.get("code"), "·", len(d.get("details") or []), "errores de campo")'

# ============================================================ USUARIOS + JWT
EMAIL="demo.$(date +%s)@urbanpulse.test"; PASSWORD="demo-password-123"
step 8 "Registro de usuario" "§3 Servicio Node.js · §4 Autenticación JWT · RGPD" \
"El Gateway reenvía /api/auth/* al User Core Service (Node/TS). Valida con zod, guarda la
contraseña con bcrypt en users_db y firma un JWT HS256 (issuer + audience, 1 h). Exige
aceptar la política de privacidad; el histórico de viajes es opt-in (consentHistory)."
req POST /auth/register "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\",\"displayName\":\"Demo\",\"acceptPrivacyPolicy\":true,\"consentHistory\":true}"
expect 201 "usuario $EMAIL creado"
TOKEN=$(py 'print(d["accessToken"])')
py 'print("  token JWT (inicio):", d["accessToken"][:40] + "…", "· expira en", d["expiresIn"], "s")'
req POST /auth/register "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\",\"displayName\":\"Demo\",\"acceptPrivacyPolicy\":true}"
expect 409 "email duplicado rechazado (EMAIL_TAKEN)"

step 9 "Login" "§4 Autenticación" \
"Credenciales → JWT. Con contraseña errónea devuelve 401 sin revelar si el email existe."
req POST /auth/login "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}"
expect 200 "login correcto"
req POST /auth/login "{\"email\":\"$EMAIL\",\"password\":\"incorrecta\"}"
expect 401 "contraseña incorrecta"

step 10 "Endpoints protegidos y seguridad del Gateway" "§3 Gateway (validación JWT, cabeceras de confianza)" \
"Solo el Gateway lee el JWT: lo verifica y añade X-User-Id para los servicios internos.
Cualquier X-User-Id enviado por el cliente se elimina, así que no se puede suplantar a otro."
req GET /users/me
expect 401 "sin token → rechazado por el Gateway"
req GET /users/me "" "$TOKEN" "X-User-Id: 11111111-1111-4111-8111-111111111111"
expect 200 "con token + X-User-Id falso → se ignora la cabecera falsa"
py 'print("  usuario devuelto:", d["email"], "(el del token, no el suplantado)")'

# ============================================================ RUTAS GUARDADAS / VIAJES
step 11 "Guardar la ruta recomendada" "§3 Comunicación REST entre servicios (Node → Python)" \
"El cliente solo envía planId + altIndex. El User Service llama al endpoint INTERNO del
servicio de movilidad (/internal/plans/{id}/alternatives/{i}, con X-Internal-Key) para
obtener las métricas reales: el cliente no puede inventarse su CO₂."
REC=$(req GET "/mobility/routes/plans/$PLAN_ID"; py 'print(next((a["altIndex"] for a in d["alternatives"] if a["recommended"]), 0))')
req POST /users/me/routes "{\"planId\":\"$PLAN_ID\",\"altIndex\":${REC:-0},\"name\":\"Moyúa → San Mamés\"}" "$TOKEN"
expect 201 "ruta guardada en users_db"
ROUTE_ID=$(py 'print(d["id"])')
py 'print("  ", d["name"], "·", d["distanceM"], "m · exposición", d["exposureIndex"], "· CO2", d["co2SavedG"], "g (métricas traídas del servicio Python)")'

step 12 "Registrar viajes" "Core 4 (histórico de viajes y CO₂)" \
"Dos formas: desde un plan (planId + altIndex, vuelve a llamar al servicio interno) o desde
una ruta guardada. Sin consentimiento de histórico devolvería 403."
req POST /users/me/trips "{\"planId\":\"$PLAN_ID\",\"altIndex\":${REC:-0}}" "$TOKEN"
expect 201 "viaje registrado desde el plan"
req POST /users/me/trips "{\"savedRouteId\":\"$ROUTE_ID\"}" "$TOKEN"
expect 201 "viaje registrado desde la ruta guardada"

step 13 "Estadísticas de CO₂" "Core 4 (dashboard de impacto)" \
"Agregados SQL sobre la tabla TRIP: nº de viajes, km, CO₂ ahorrado y exposición media, por
periodo (week/month/year/all) y por modo."
req GET "/users/me/stats?period=month" "" "$TOKEN"
expect 200 "estadísticas del mes"
py 'print("  ", d["trips"], "viajes ·", d["distanceKm"], "km ·", d["co2SavedKg"], "kg CO2 · exposición media", d["avgExposureIndex"], "· por modo", d["byMode"])'

# ============================================================ ORQUESTACIÓN
step 14 "Dashboard orquestado por el Gateway" "§3 'A Gateway that orchestrates the services behind'" \
"GET /api/dashboard NO es un proxy: el Gateway hace 5 llamadas en paralelo (3 al servicio de
usuarios, 2 al de movilidad) con Promise.allSettled y compone una sola respuesta. Si un
servicio cae, ese bloque llega a null y aparece en 'degraded' en vez de fallar todo."
req GET /dashboard "" "$TOKEN"
expect 200 "respuesta agregada"
py 'print("  bloques:", [k for k in d if k not in ("generatedAt","degraded")]); print("  degraded:", d["degraded"]); print("  CO2 mes:", (d["stats"] or {}).get("co2SavedKg"), "kg · aire ahora:", ((d["airQuality"] or {}).get("worstStation") or {}).get("level"), "· bicis:", (d["bikes"] or {}).get("bikesAvailable"))'

step 15 "Endpoints internos bloqueados" "§3 Seguridad de la arquitectura" \
"/internal/* solo es accesible dentro de la red Docker. El Gateway devuelve 404 antes de
proxyar, incluso con trucos de codificación (%69 = 'i'), y además exige X-Internal-Key."
req GET "/mobility/internal/plans/$PLAN_ID/alternatives/0"
expect 404 "/api/mobility/internal/... bloqueado"
req GET "/mobility/%69nternal/plans/$PLAN_ID/alternatives/0"
expect 404 "variante ofuscada también bloqueada"

# ============================================================ RGPD
step 16 "Exportación de datos (RGPD art. 20)" "§7 Despliegue real — cumplimiento RGPD" \
"Devuelve en un JSON todo lo que se guarda del usuario: perfil, rutas y viajes."
req GET /users/me/export "" "$TOKEN"
expect 200 "exportación completa"
py 'print("   perfil +", len(d["savedRoutes"]), "rutas +", len(d["trips"]), "viajes")'

step 17 "Borrado de cuenta (RGPD art. 17)" "§7 Despliegue real — cumplimiento RGPD" \
"DELETE /users/me borra el usuario y, por ON DELETE CASCADE, sus rutas y viajes."
req DELETE /users/me "" "$TOKEN"
expect 204 "cuenta eliminada"
req GET /dashboard "" "$TOKEN"
expect 401 "el token ya no sirve: la cuenta no existe (USER_NOT_FOUND)"

# ============================================================ WEB DE DATOS
step 18 "Puntos de interés desde Wikidata (SPARQL)" "§4 DBpedia/Wikidata · §5 Web de Datos" \
"Un job diario consulta el endpoint SPARQL de Wikidata: elementos situados en Bilbao
(wdt:P131* wd:Q8692) con coordenadas (P625) y tipo museo, monumento, teatro, iglesia, puente,
parque, plaza, estadio… Se guardan en PostGIS con foto (Commons) y enlace a Wikipedia."
req GET /mobility/pois
expect 200 "FeatureCollection de puntos de interés"
py 'f=d["features"]; cats={}
for x in f: cats[x["properties"]["category"]]=cats.get(x["properties"]["category"],0)+1
print("  ", len(f), "POIs · origen:", sorted({x["properties"]["source"] for x in f}), "· por categoría:", cats)
for x in f[:3]: print("   -", x["properties"]["name"], "(" + x["properties"]["category"] + ")", x["properties"].get("wikidataUrl") or "")'

step 19 "Qué hay a lo largo de la ruta" "§5 integración de datos externos con datos propios (PostGIS)" \
"Cruce espacial entre la ruta planificada (LineString) y los POIs de Wikidata: ST_DWithin a
150 m y ST_LineLocatePoint para ordenarlos del origen al destino."
req GET "/mobility/routes/plans/$PLAN_ID/alternatives/${REC:-0}/pois"
expect 200 "POIs a menos de 150 m de la ruta recomendada"
py 'print("  ", len(d), "puntos en la ruta")
for p in d[:5]: print("   ", round(p["position"]*100), "% del trayecto ·", p["name"], "·", p["distanceM"], "m")'

step 20 "Superficie estimada de contaminación" "Core 1 · análisis de datos (IDW sobre la red de estaciones)" \
"Interpola NO₂ en una rejilla de 400 m a partir de las estaciones con datos de las últimas 3 h.
Las celdas a más de 3 km de cualquier estación se omiten: no se extrapola donde la red no mide."
req GET "/mobility/air-quality/grid?pollutant=NO2"
expect 200 "rejilla de NO₂"
py 'lv={}
for c in d["cells"]: lv[c["level"]]=lv.get(c["level"],0)+1
print("  ", len(d["cells"]), "celdas de", d["cellSizeM"], "m ·", d["stationsUsed"], "estaciones · niveles:", lv)'

step 21 "Inicio de sesión con Google, GitHub o Claude" "§4 Autenticación · OAuth 2.0 / OpenID Connect" \
"El user-service publica qué proveedores están configurados (los que tienen CLIENT_ID y SECRET
en .env). /start guarda state + nonce + verificador PKCE en una cookie firmada y redirige (302)
al proveedor; el callback valida el ID token contra el JWKS y emite nuestro JWT de siempre."
req GET /auth/providers
expect 200 "proveedores de inicio de sesión configurados"
FIRST=$(py 'print(d["providers"][0]["id"] if d and d["providers"] else "")')
py 'print("  ", ", ".join(p["name"] for p in d["providers"]) or "ninguno configurado (solo email + contraseña)")'
if [ -n "$FIRST" ]; then
  req GET "/auth/oauth/$FIRST/start?consentHistory=true"
  expect 302 "redirección a la página de autorización de $FIRST (PKCE S256 + state)"
else
  req GET /auth/oauth/google/start
  expect 404 "Google sin configurar → PROVIDER_DISABLED (el botón no aparece en la web)"
fi
req GET /auth/oauth/facebook/start
expect 404 "proveedor desconocido rechazado"

# ============================================================ WEB DE DATOS (2) Y TIEMPO REAL
step 22 "Linked Data: publicamos nuestros datos como RDF" "§4-5 Web de Datos (publicar, no solo consumir)" \
"Cada estación, observación y POI tiene una IRI HTTP que devuelve su descripción RDF (JSON-LD o
Turtle según el Accept). Vocabularios: schema.org, GeoSPARQL, SOSA, Dublin Core, VoID; los POIs
se enlazan con owl:sameAs a su entidad de Wikidata."
req GET "/mobility/ld/dataset?format=ttl"
expect 200 "dataset completo en Turtle"
printf '%s' "$BODY" | grep -m1 "void:triples" | sed 's/^/   /'
POI=$(req GET /mobility/pois >/dev/null; py 'print(d["features"][0]["properties"]["poiId"] if d and d["features"] else "")')
req GET "/mobility/ld/pois/$POI" "" "" "Accept: application/ld+json"
expect 200 "POI $POI en JSON-LD"
py 'n=[x for x in d["@graph"] if "owl:sameAs" in x]; print("   owl:sameAs →", n[0]["owl:sameAs"]["@id"] if n else "(POI de demo, sin Wikidata)")'

step 23 "Tiempo real: Server-Sent Events" "Comunicación en tiempo real servidor → navegador" \
"El navegador abre una conexión que el servidor mantiene; tras cada ingesta horaria empuja un
evento aq-update con todas las estaciones. Aquí escuchamos 4 segundos."
BODY=$(curl -sN --max-time 4 "$API/mobility/events/air-quality" 2>/dev/null || true)
if printf '%s' "$BODY" | grep -q "^event: aq-update"; then CODE=200; else CODE=000; fi
expect 200 "evento aq-update recibido por el stream"

step 24 "Alertas de contaminación para rutas guardadas" "Servicio que reacciona a datos nuevos" \
"Con un episodio simulado (NO₂ 260 µg/m³ junto a la ruta), el servicio evalúa la exposición de la
ruta con el mismo modelo IDW del planificador y devuelve la alerta."
req POST /mobility/air-quality/route-alerts '{"routes":[{"id":"r1","name":"Moyúa → San Mamés","coordinates":[[-2.9350,43.2630],[-2.9496,43.2642]]}],"stations":[{"stationId":"x","name":"Simulada","lon":-2.942,"lat":43.264,"no2":260,"pm10":30}]}'
expect 200 "alertas calculadas"
py 'for a in d: print("  ", a["name"], "→", a["severity"], "· exposición", a["exposureIndex"], "· motivos", a["reasons"])'

step 25 "Búsqueda semántica de lugares" "Embeddings multilingües + similitud coseno en PostgreSQL" \
"La consulta y cada POI se convierten en vectores con un modelo local multilingüe; se ordenan por
significado, no por palabras. Si el modelo aún no está listo responde en modo texto."
req GET "/mobility/pois/search?q=algo%20tranquilo%20con%20arte%20cerca%20de%20la%20r%C3%ADa&limit=5"
expect 200 "resultados ordenados"
py 'print("   modo:", d["mode"]); [print("   -", r["name"], "·", r["category"], "·", r["score"]) for r in d["results"]]'

step 26 "API GraphQL" "Otro estilo de API: el cliente elige los campos" \
"Una sola petición pide estaciones de aire con su nivel y dos POIs con el nombre en euskera."
req POST /graphql '{"query":"{ airQualityStations { name level no2 } pointsOfInterest(limit: 2, lang: \"eu\") { name category linkedData } }"}'
expect 200 "respuesta GraphQL"
py 'print("  ", len(d["data"]["airQualityStations"]), "estaciones ·", [p["name"] for p in d["data"]["pointsOfInterest"]])'

step 27 "Zonas por estación más cercana (Voronoi)" "Análisis espacial de los datos abiertos" \
"Divide el área en polígonos de Thiessen: cada punto pertenece a la estación con dato reciente
más cercana (distancias en metros). Cada zona lleva el nivel europeo de su NO₂."
req GET "/mobility/air-quality/zones?pollutant=NO2"
expect 200 "zonas de NO₂"
py 'f=d["features"]; print("  ", len(f), "zonas · área total", round(sum(x["properties"]["areaKm2"] for x in f)), "km²")
for x in sorted(f, key=lambda x: -(x["properties"]["value"] or 0))[:4]: p=x["properties"]; print("   -", p["name"], p["value"], "µg/m³ ·", p["level"], "·", p["areaKm2"], "km²")'

# ============================================================ RESUMEN
echo
echo "${B}━━━ Resultado: ${G}$PASS correctos${N}${B} · $( [ $FAIL -gt 0 ] && echo "${R}$FAIL fallidos${N}" || echo "0 fallidos" )${N}"
echo "${D}Documentación interactiva: ${API%/api}/api/docs · Guía completa: docs/GUIA-PRUEBAS.md${N}"
[ "$FAIL" -eq 0 ]
