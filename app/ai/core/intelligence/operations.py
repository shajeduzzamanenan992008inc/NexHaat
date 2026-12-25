"""The action operations the tool bridge cannot reach, declared once.

WHY THIS FILE EXISTS
    `actions/*.py` has two shapes. Eighteen modules declare `TOOL`, and the
    bridge in `core/intelligence/tools.py` already registers those. The rest are
    modules — some with several distinct operations, some that are a whole
    sub-system — so a module name is not a capability and registering one as
    callable would hand the model whatever the module happened to do.

    So every entry here is one **operation**, with its own typed schema, its own
    permission classes and a real handler that calls the existing function. A
    module that is not safe to call is not listed; `docs/reference/feature-
    inventory.md` says why for each one.

WHAT IS DELIBERATELY ABSENT
    Process killing, shell/subprocess execution, shell bridges, phone control,
    desktop automation clicks and any module whose only entry point is a GUI
    window or a daemon loop. Those stay human-only. Registering them would make
    "the registry is bigger" look like progress while giving a model the keys to
    the machine.
"""
from __future__ import annotations

import importlib
from typing import Any, Callable

__all__ = ["OPERATIONS", "by_id"]

SCHEMA: dict[str, Any] = dict(type="object", properties={}, required=[],
                              additionalProperties=False)


def _schema(properties: dict, required: list[str] | None = None) -> dict:
    # Strict on purpose: an operation's arguments are read from this object,
    # so an unexpected key is a caller error worth reporting, not noise to drop.
    return dict(type="object", properties=dict(properties),
                required=list(required or []), additionalProperties=False)


def _prop(kind: str, description: str, **extra) -> dict:
    value = dict(type=kind, description=description)
    value.update(extra)
    return value


def _resolve(module: str) -> Any:
    return importlib.import_module(f"actions.{module}")


def _call_action(module: str, attr: str, kwargs: dict | None = None) -> Any:
    fn = getattr(_resolve(module), attr)
    return fn(**(kwargs or {}))


def _action_params(module: str, attr: str, params: dict | None = None):
    """Handler for an action module function that takes one `parameters` dict."""
    def handler(args: dict, ctx: dict) -> Any:
        fn = getattr(_resolve(module), attr)
        payload = {k: v for k, v in (params or {}).items()}
        payload.update({k: v for k, v in (args or {}).items() if v is not None})
        return fn(payload, player=None)
    return handler


def _no_error_text(value: Any) -> bool:
    """A generation operation succeeded only if it says so."""
    text = str(value or "").strip()
    if not text:
        return False
    low = text.lower()
    return not (low.startswith(("error", "failed", "could not", "unable",
                                "❌", "please provide", "file not found")))


def _non_empty(value: Any) -> bool:
    return bool(value) if not isinstance(value, str) else bool(value.strip())


def _google_ready() -> tuple[bool, str, str]:
    try:
        mod = _resolve("google_workspace_mcp")
        email, _token = mod.get_stored_gmail_credentials()
        if email:
            return True, f"signed in as {email}", "ready"
        return False, "Google Workspace is not signed in", "unavailable"
    except Exception as e:                                    # noqa: BLE001
        return False, f"Google Workspace check failed: {type(e).__name__}", "unavailable"


def _spotify_ready() -> tuple[bool, str, str]:
    try:
        if _resolve("spotify_controller").is_spotify_configured():
            return True, "Spotify credentials are configured", "ready"
        return False, "Spotify client id/secret are not configured", "unavailable"
    except Exception as e:                                    # noqa: BLE001
        return False, f"Spotify check failed: {type(e).__name__}", "unavailable"


def _notion_ready() -> tuple[bool, str, str]:
    try:
        ok, reason = _resolve("notion_control").configured()
        return (True, "Notion is connected", "ready") if ok \
            else (False, f"Notion is not configured: {reason}", "unavailable")
    except Exception as e:                                    # noqa: BLE001
        return False, f"Notion check failed: {type(e).__name__}", "unavailable"


def _op(capability_id: str, name: str, description: str, category: str,
        permissions: tuple[str, ...], handler: Callable,
        schema: dict | None = None, *, timeout: float = 60.0,
        available: Callable | None = None, verify: Callable | None = None,
        idempotent: bool = True, confirm_always: bool = False,
        tags: tuple[str, ...] = ()) -> dict:
    return dict(id=capability_id, name=name, description=description,
                category=category, permissions=permissions, handler=handler,
                input_schema=schema or dict(SCHEMA), timeout=timeout,
                available=available, verify=verify, idempotent=idempotent,
                confirm_always=confirm_always, tags=tags)


def _docs_op(capability_id: str, name: str, description: str, module: str,
             attr: str, properties: dict, required: list[str], tags: tuple[str, ...]) -> dict:
    return _op(capability_id, name, description, "documents",
               ("write",), _action_params(module, attr),
               _schema(properties, required), timeout=180.0,
               verify=_no_error_text, idempotent=False, confirm_always=True,
               tags=tags)


OPERATIONS: list[dict] = [
    # ── machine telemetry: read-only ─────────────────────────────────────────
    _op("op.system.metrics", "system metrics",
        "Live CPU, RAM, disk and battery summary of this computer.",
        "system", ("read", "system"),
        lambda args, ctx: _call_action("system_monitor", "get_system_status"),
        tags=("system_monitor",)),
    _op("op.system.health", "system health",
        "One health verdict: CPU load, memory pressure, disk space and top processes.",
        "system", ("read", "system"),
        lambda args, ctx: _call_action("system_manager", "get_system_health"),
        tags=("system_manager",)),
    _op("op.system.diagnostics", "hardware diagnostics",
        "CPU, memory, battery, storage and display vitals in one snapshot.",
        "system", ("read", "system"),
        lambda args, ctx: _call_action("system_diagnostics_mcp", "get_full_diagnostics"),
        timeout=45.0, tags=("system_diagnostics_mcp",)),
    _op("op.system.top_processes", "top processes",
        "The processes using the most memory or CPU, grouped by application.",
        "system", ("read", "system"),
        lambda args, ctx: _call_action(
            "system_diagnostics_mcp", "get_top_processes",
            dict(sort_by=str(args.get("sort_by") or "memory"),
                 limit=max(1, min(int(args.get("limit") or 5), 20)))),
        _schema({"sort_by": _prop("string", "Sort key: memory or cpu.",
                                  enum=["memory", "cpu"]),
                 "limit": _prop("integer", "How many processes (1-20).",
                                minimum=1, maximum=20)}),
        tags=("system_diagnostics_mcp",)),
    _op("op.system.battery", "battery status",
        "Battery percentage, charging state and estimated remaining time.",
        "system", ("read", "system"),
        lambda args, ctx: _call_action("system_diagnostics_mcp", "get_battery_status"),
        tags=("system_diagnostics_mcp",)),
    _op("op.system.storage", "storage status",
        "Every disk partition with total, used and free space.",
        "system", ("read", "system"),
        lambda args, ctx: _call_action("system_diagnostics_mcp", "get_storage_status"),
        tags=("system_diagnostics_mcp",)),

    # ── calendar: local event store the module already owns ─────────────────
    _op("op.calendar.upcoming", "upcoming events",
        "List upcoming events from the local calendar.",
        "calendar", ("read",),
        _action_params("calendar_scheduler", "calendar_scheduler",
                       dict(action="list_events")),
        verify=lambda v: isinstance(v, str) and bool(v.strip()),
        tags=("calendar_scheduler",)),

    # ── document generation: real files, explicit output path ───────────────
    _docs_op("op.docs.word", "create Word document",
             "Create or open a DOCX document, optionally from generated content.",
             "docx_tools", "word_document",
             {"title": _prop("string", "Document title."),
              "content": _prop("string", "Markdown/plain body to write."),
              "output_path": _prop("string", "Absolute path for the .docx file."),
              "action": _prop("string", "create or open.", enum=["create", "open"]),
              "file_path": _prop("string", "Existing .docx to open or extend.")},
             ["title"], ("docx_tools",)),
    _docs_op("op.docs.pdf", "create PDF",
             "Create a PDF from content, or a deep report from a topic.",
             "pdf_tools", "create_pdf",
             {"title": _prop("string", "Document title."),
              "content": _prop("string", "Body text for the PDF."),
              "subtitle": _prop("string", "Optional subtitle."),
              "output_path": _prop("string", "Absolute path for the .pdf file."),
              "auto_open": _prop("boolean", "Open the file after writing it.")},
             ["title"], ("pdf_tools",)),
    _docs_op("op.docs.spreadsheet", "create spreadsheet",
             "Create an XLSX workbook from headers, rows and optional charts.",
             "office_builder", "create_spreadsheet",
             {"title": _prop("string", "Workbook title."),
              "worksheets": _prop("array", "Sheets: name, headers, rows."),
              "output_path": _prop("string", "Absolute path for the .xlsx file."),
              "auto_open": _prop("boolean", "Open the file after writing it.")},
             ["title"], ("office_builder",)),
    _docs_op("op.docs.presentation", "create presentation",
             "Create a PPTX deck from an outline.",
             "office_builder", "create_presentation",
             {"title": _prop("string", "Deck title."),
              "subtitle": _prop("string", "Optional subtitle."),
              "outline": _prop("array", "Slides with title and bullets."),
              "output_path": _prop("string", "Absolute path for the .pptx file."),
              "auto_open": _prop("boolean", "Open the file after writing it.")},
             ["title"], ("office_builder",)),

    # ── public-data lookups: network reads, no credentials ──────────────────
    _op("op.geo.geocode", "geocode a place",
        "Resolve a city, area or airport name to coordinates and a label.",
        "geospatial", ("read", "network"),
        lambda args, ctx: _call_action("geospatial_globe", "geocode_location",
                                       dict(location_name=str(args.get("location") or ""))),
        _schema({"location": _prop("string", "Place name, or 'current' for this device.")},
                ["location"]), timeout=30.0, tags=("geospatial_globe",)),
    _op("op.geo.iss", "ISS position",
        "Live position and altitude of the International Space Station.",
        "geospatial", ("read", "network"),
        lambda args, ctx: _call_action("geospatial_globe", "fetch_live_iss"),
        timeout=20.0, tags=("geospatial_globe",)),
    _op("op.geo.earthquakes", "recent earthquakes",
        "Earthquakes from the last 24 hours above a magnitude threshold.",
        "geospatial", ("read", "network"),
        lambda args, ctx: _call_action(
            "geospatial_globe", "fetch_live_earthquakes",
            dict(min_magnitude=float(args.get("min_magnitude") or 2.5))),
        _schema({"min_magnitude": _prop("number", "Minimum magnitude (default 2.5).",
                                        minimum=0.0, maximum=10.0)}),
        timeout=30.0, tags=("geospatial_globe",)),
    _op("op.geo.weather", "weather at coordinates",
        "Current temperature, humidity, wind and condition for a latitude/longitude.",
        "geospatial", ("read", "network"),
        lambda args, ctx: _call_action(
            "geospatial_globe", "fetch_location_weather",
            dict(lat=float(args["latitude"]), lon=float(args["longitude"]))),
        _schema({"latitude": _prop("number", "Latitude.", minimum=-90, maximum=90),
                 "longitude": _prop("number", "Longitude.", minimum=-180, maximum=180)},
                ["latitude", "longitude"]),
        timeout=30.0, tags=("geospatial_globe",)),
    _op("op.geo.nearby", "nearby places",
        "Search nearby hospitals, hotels, restaurants, fuel or other places.",
        "geospatial", ("read", "network"),
        lambda args, ctx: _call_action(
            "geospatial_globe", "fetch_nearby_places",
            dict(query_or_category=str(args.get("query") or ""),
                 location_name=str(args.get("location") or "") or None)),
        _schema({"query": _prop("string", "Category or place type to find."),
                 "location": _prop("string", "Area name; omit for this device.")},
                ["query"]),
        timeout=45.0, tags=("geospatial_globe",)),
    _op("op.weather.current", "live weather",
        "Live weather for a city, or for this device's location when none is given.",
        "weather", ("read", "network"),
        lambda args, ctx: _call_action("weather_report", "get_live_weather",
                                       dict(city=args.get("city") or None)),
        _schema({"city": _prop("string", "City name; omit to use this device.")}),
        timeout=30.0, tags=("weather_report",)),

    # ── topic monitors: the module's own JSON store ─────────────────────────
    _op("op.monitor.list", "list monitors",
        "Topics this app is watching for changes.",
        "monitors", ("read",),
        lambda args, ctx: _call_action("background_monitor", "list_monitors"),
        verify=lambda v: isinstance(v, list),
        tags=("background_monitor",)),
    _op("op.monitor.add", "add monitor",
        "Start watching a topic for new developments.",
        "monitors", ("write",),
        lambda args, ctx: _call_action("background_monitor", "add_monitor",
                                       dict(topic=str(args.get("topic") or ""))),
        _schema({"topic": _prop("string", "Topic to watch.")}, ["topic"]),
        verify=_no_error_text, idempotent=False, confirm_always=True,
        tags=("background_monitor",)),
    _op("op.monitor.remove", "remove monitor",
        "Stop watching a topic.",
        "monitors", ("write",),
        lambda args, ctx: _call_action("background_monitor", "remove_monitor",
                                       dict(topic=str(args.get("topic") or ""))),
        _schema({"topic": _prop("string", "Topic to stop watching.")}, ["topic"]),
        verify=_no_error_text, idempotent=False, confirm_always=True,
        tags=("background_monitor",)),

    # ── account-backed services: available only when the user connected them ─
    _op("op.google.workspace", "Google Workspace",
        "Read Gmail, Google Calendar and Google Drive through the user's account.",
        "workspace", ("read", "network"),
        _action_params("google_workspace_mcp", "google_workspace"),
        _schema({"service": _prop("string", "gmail, calendar or drive.",
                                  enum=["gmail", "calendar", "drive"]),
                 "action": _prop("string", "list, search, read, send… (read actions only)"),
                 "query": _prop("string", "Search query for mail or files."),
                 "max_results": _prop("integer", "How many records (1-25).",
                                      minimum=1, maximum=25)},
                ["service", "action"]),
        timeout=60.0, available=_google_ready, tags=("google_workspace_mcp",)),
    _op("op.spotify.control", "Spotify control",
        "Search, play, pause, skip and report the current track in Spotify.",
        "media", ("read", "network", "write"),
        _action_params("spotify_controller", "spotify_controller"),
        _schema({"action": _prop("string",
                                 "status, current, play, pause, next, previous or search_play."),
                 "query": _prop("string", "Track, artist or playlist for search_play.")},
                ["action"]),
        timeout=60.0, available=_spotify_ready, idempotent=False,
        confirm_always=True, tags=("spotify_controller",)),
    _op("op.notion.control", "Notion",
        "Read and append pages, tasks and notes in the user's Notion workspace.",
        "notes", ("read", "write", "network"),
        _action_params("notion_control", "notion_control"),
        _schema({"action": _prop("string",
                                 "status, search, list_tasks, add_task, save_note, read_page…"),
                 "query": _prop("string", "Search text."),
                 "title": _prop("string", "Page or task title."),
                 "content": _prop("string", "Body text to save.")},
                ["action"]),
        timeout=60.0, available=_notion_ready, idempotent=False,
        confirm_always=True, tags=("notion_control",)),
]

by_id: dict[str, dict] = {op["id"]: op for op in OPERATIONS}
