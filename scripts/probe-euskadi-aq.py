#!/usr/bin/env python3
"""Discover the real Open Data Euskadi air-quality API routes (run where internet is available)."""
import json
import urllib.request
from datetime import datetime, timedelta

BASE = "https://api.euskadi.eus/air-quality"

def get(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "UrbanPulseBilbao-probe"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, repr(e)

def show(label, url, n=700):
    code, body = get(url)
    print(f"\n### {label}\nGET {url}\n→ {code}\n{body[:n]}")
    return code, body

# 1) Specs / station list
for p in ["/openapi.json", "/v3/api-docs", "/swagger.json", "/api-docs"]:
    code, _ = get(BASE + p)
    print(f"spec {p}: {code}")
code, body = show("stations", BASE + "/stations", 1500)

sid = None
try:
    data = json.loads(body)
    items = data if isinstance(data, list) else next((v for v in data.values() if isinstance(v, list)), [])
    first = items[0] if items else {}
    print("\nFIRST STATION KEYS:", list(first.keys()) if isinstance(first, dict) else first)
    for k in ("id", "stationId", "station_id", "code", "codigo"):
        if isinstance(first, dict) and k in first:
            sid = str(first[k]); break
except Exception as e:
    print("could not parse stations:", e)
sid = sid or "1"
print("USING STATION ID:", sid)

now = datetime.now().replace(minute=0, second=0, microsecond=0)
f, t = now - timedelta(hours=6), now
candidates = [
    f"/measurements/hourly/stations/{sid}/from/{f:%Y-%m-%dT%H:%M}/to/{t:%Y-%m-%dT%H:%M}",
    f"/measurements/hourly/stations/{sid}/from/{f:%Y-%m-%d}/to/{t:%Y-%m-%d}",
    f"/measurements/hourly/stations/{sid}",
    f"/measurements/hourly/at/{t:%Y-%m-%dT%H:%M}",
    f"/measurements/daily/stations/{sid}/from/{f:%Y-%m-%d}/to/{t:%Y-%m-%d}",
    f"/stations/{sid}/measurements/hourly",
    f"/stations/{sid}",
]
for c in candidates:
    show("candidate", BASE + c, 500)
