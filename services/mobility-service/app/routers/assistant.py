"""Optional AI mobility assistant — function calling (OpenAI, or Gemini via its
OpenAI-compatible API) over this service.

The LLM never sees personal data: only the conversation text and the results
of three read-only tools that call our own domain functions."""
import json
import logging

from fastapi import APIRouter, Header

from .. import places, repo
from ..config import get_settings
from ..db import connect
from ..errors import AppError
from ..routing.exposure import eaqi_level
from ..routing.planner import plan_route
from ..schemas import ChatRequest, ChatResponse, LatLon, RoutePlanRequest

log = logging.getLogger("assistant")
router = APIRouter(prefix="/assistant", tags=["Assistant"])

MAX_TOOL_ROUNDS = 4

SYSTEM_PROMPT = (
    "You are UrbanPulse, a sustainable-mobility assistant for Bilbao (Spain). "
    "Help users walk, cycle or use Bilbaobizi e-bikes while limiting exposure to traffic "
    "pollution. Use the tools for any route, air-quality or bike-availability question; never "
    "invent numbers. Air-quality values are hourly averages (Open Data Euskadi); exposure index "
    "1.0 = WHO 2021 24-h guideline. Answer in the user's language, briefly (max ~120 words)."
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "plan_route",
            "description": "Plan up to 3 route alternatives in Bilbao scored by pollution exposure, time and CO2 saved.",
            "parameters": {
                "type": "object",
                "properties": {
                    "origin": {"type": "string", "description": "Place name or address in Bilbao"},
                    "destination": {"type": "string", "description": "Place name or address in Bilbao"},
                    "mode": {"type": "string", "enum": ["walking", "cycling", "ebike"]},
                    "priority": {"type": "string", "enum": ["fastest", "cleanest", "balanced"]},
                },
                "required": ["origin", "destination", "mode"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_air_quality",
            "description": "Latest hourly NO2/PM10 per monitoring station in Bilbao with EAQI level.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_bike_stations",
            "description": "Nearest Bilbaobizi stations to a place, with bikes/e-bikes/free docks.",
            "parameters": {
                "type": "object",
                "properties": {"near": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 5}},
                "required": ["near"],
            },
        },
    },
]


def _resolve(place: str) -> LatLon:
    hits = places.search(place, 1)
    if not hits:
        raise ValueError(f"Place not found: {place}")
    h = hits[0]
    return LatLon(lat=h["lat"], lon=h["lon"], label=h["label"])


def _run_tool(name: str, args: dict, state: dict) -> dict:
    if name == "plan_route":
        req = RoutePlanRequest(
            origin=_resolve(args["origin"]),
            destination=_resolve(args["destination"]),
            mode=args.get("mode", "walking"),
            priority=args.get("priority", "balanced"),
        )
        plan = plan_route(req)
        state["route_plan"] = plan
        return {
            "routingSource": plan.routing_source,
            "alternatives": [
                {"altIndex": a.alt_index, "km": round(a.distance_m / 1000, 2), "minutes": round(a.duration_s / 60),
                 "ascentM": a.ascent_m, "exposureIndex": a.exposure.index, "co2SavedG": a.co2_saved_g,
                 "recommended": a.recommended}
                for a in plan.alternatives
            ],
        }
    if name == "get_air_quality":
        with connect() as conn:
            rows = repo.aq_latest(conn)
        return {"stations": [
            {"name": r["name"], "no2": r["no2"], "pm10": r["pm10"], "level": eaqi_level(r["no2"], r["pm10"]),
             "measuredAt": r["measured_at"].isoformat() if r["measured_at"] else None, "source": r["source"]}
            for r in rows
        ]}
    if name == "find_bike_stations":
        p = _resolve(args["near"])
        with connect() as conn:
            rows = repo.nearest_bike_stations(conn, p.lon, p.lat, int(args.get("limit", 3)))
        return {"near": p.label, "stations": [
            {"name": r["name"], "distanceM": int(r["distance_m"]), "bikes": r["bikes_available"],
             "ebikes": r["ebikes_available"], "freeDocks": r["docks_available"]}
            for r in rows
        ]}
    raise ValueError(f"Unknown tool {name}")


@router.post("/chat", response_model=ChatResponse, summary="(Optional) Natural-language mobility assistant")
def chat(body: ChatRequest, x_user_id: str | None = Header(default=None)):
    s = get_settings()
    if not x_user_id:
        raise AppError(401, "UNAUTHORIZED", "Authentication required")
    llm = s.llm()
    if llm is None:
        raise AppError(503, "ASSISTANT_DISABLED",
                       "The assistant is not configured (set OPENAI_API_KEY or GEMINI_API_KEY)")
    provider, api_key, model, base_url = llm

    from openai import OpenAI  # imported lazily: optional dependency at runtime

    # Gemini speaks the same Chat Completions protocol: only the base URL, key and model change.
    client = OpenAI(api_key=api_key, base_url=base_url, timeout=s.llm_timeout_s, max_retries=0)
    # Gemini models think before answering; little thinking keeps each tool round fast.
    extra = {"reasoning_effort": "low"} if provider == "gemini" else {}
    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
    if body.context and body.context.mode:
        messages.append({"role": "system", "content": f"The user's preferred mode is {body.context.mode}."})
    messages += [{"role": m.role, "content": m.content} for m in body.messages]

    state: dict = {}
    used: list[str] = []
    try:
        for _ in range(MAX_TOOL_ROUNDS):
            completion = client.chat.completions.create(model=model, messages=messages, tools=TOOLS, **extra)
            msg = completion.choices[0].message
            if not msg.tool_calls:
                return ChatResponse(reply=msg.content or "", tool_calls=used, route_plan=state.get("route_plan"))
            # Sent back as received: Gemini adds a "thought signature" to each tool call
            # (extra_content) and refuses the next turn without it.
            messages.append({
                "role": "assistant",
                "content": msg.content,
                "tool_calls": [tc.model_dump(exclude_none=True) for tc in msg.tool_calls],
            })
            for tc in msg.tool_calls:
                used.append(tc.function.name)
                try:
                    result = _run_tool(tc.function.name, json.loads(tc.function.arguments or "{}"), state)
                except (AppError, ValueError, KeyError) as exc:
                    result = {"error": getattr(exc, "message", str(exc))}
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(result, default=str)})
    except AppError:
        raise
    except Exception as exc:
        log.exception("Assistant failure (%s)", provider)
        code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
        detail = f"{exc.__class__.__name__}" + (f" ({code})" if code else "")
        raise AppError(502, "ASSISTANT_UPSTREAM_ERROR", f"LLM provider error [{provider}]: {detail}") from exc

    return ChatResponse(reply="I could not complete the request in a few steps. Please rephrase it.",
                        tool_calls=used, route_plan=state.get("route_plan"))
