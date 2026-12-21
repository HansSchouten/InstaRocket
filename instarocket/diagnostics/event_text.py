"""Short Dutch queue messages with expandable journal details."""

import json
from textwrap import shorten

_PROVIDERS = {"commons": "Wikimedia Commons", "wordpress": "WordPress", "openverse": "Openverse"}
_ERRORS = {
    "source_error": "Fotobron niet beschikbaar",
    "download_error": "Download mislukt",
    "cli_error": "Codex meldt een fout",
    "error": "Stap mislukt",
    "failure": "Productie mislukt",
}


def _details(event):
    data = {k: v for k, v in event.items() if k not in ("event", "time", "step") and v is not None}
    lines = []
    for key in ("text", "message", "traceback"):
        if isinstance(data.get(key), str):
            lines.append(data.pop(key))
    if data:
        lines.append(json.dumps(data, ensure_ascii=False, indent=2))
    return "\n\n".join(lines)


def _seconds(value):
    if isinstance(value, (int, float)):
        return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " s"
    return ""


def _tokens(value):
    if not isinstance(value, int):
        return "tokens onbekend"
    return f"{value:,}".replace(",", ".") + (" token" if value == 1 else " tokens")


def _message(kind, event):
    get = event.get
    provider = str(get("provider") or "")
    source = _PROVIDERS.get(provider, provider) or get("host")
    if kind in {"progress", "warning", "cached"}:
        return (get("message"),)
    if kind == "start":
        return get("name") or "Stap gestart", get("model")
    if kind == "end":
        label = "Mislukt" if get("status") == "error" else "Afgerond"
        used = get("total_tokens") if get("usage_known") is not False else None
        price = get("estimated_usd")
        cost = ""
        if isinstance(price, (int, float)) and (used is not None or price):
            cost = f"≈ ${price:.5f}".replace(".", ",")
        return label, get("name"), _seconds(get("seconds")), _tokens(used), cost
    if kind == "usage":
        usage = get("usage")
        if not isinstance(usage, dict) or not {"input_tokens", "output_tokens"} <= usage.keys():
            return ("Tokenverbruik onbekend",)
        return "Codex", _tokens(usage["input_tokens"]) + " in", _tokens(usage["output_tokens"]) + " uit"
    if kind == "prompt":
        return "Prompt naar Codex", get("attachment")
    if kind == "response":
        return ("Tussenbericht van Codex" if get("phase") == "commentary" else "Antwoord van Codex",)
    if kind == "web_search":
        return "Codex zoekt op het web", get("query")
    if kind == "tool":
        if "exit_code" in event and get("exit_code") != 0:
            return "Lokale opdracht mislukt", get("error") or get("status")
        return "Codex gebruikt een hulpmiddel", get("name")
    if kind == "photo_search":
        return "Foto’s zoeken", source, get("query")
    if kind == "photo_results":
        count = get("count")
        if count is None:
            return ("Zoekresultaten ontvangen", source)
        return "1 foto gevonden" if count == 1 else f"{count} foto’s gevonden", source
    if kind == "source_retry":
        delay = _seconds(get("seconds"))
        attempt = get("attempt")
        return (
            "Opnieuw proberen" + (f" over {delay}" if delay else ""),
            get("host") or source, f"poging {attempt}" if attempt is not None else "", get("message"),
        )
    if kind in _ERRORS:
        return _ERRORS[kind], source, get("message")
    if kind == "download":
        return "Foto gedownload", get("title") or get("file")
    if kind == "fallback":
        replacement = "AI-beeld gebruiken" if get("source") == "ai" else get("source")
        return "Geen geschikte webfoto gevonden", replacement
    if kind == "generated":
        return "AI-beeld gemaakt", get("file")
    if kind == "speech":
        label = "Voice-over" if get("text") else "Geen voice-over"
        return label, f"scène {get('scene')}" if get("scene") is not None else "", get("voice")
    if kind == "music":
        return ("Achtergrondmuziek", get("file")) if get("file") else ("Geen achtergrondmuziek",)
    if kind == "review":
        return ("Montagewijzigingen ingelezen",)
    if kind == "run":
        if get("action") == "revise":
            return ("Variant gestart", get("base_version"))
        if get("action") == "local_render":
            return ("Lokale render gestart",)
        return ("Productie hervat" if get("resume") else "Productie gestart",)
    if kind == "finished":
        return "Productie afgerond" if get("success") else "Productie gestopt", get("message")
    return kind.replace("_", " ").capitalize(), get("message")


def describe(event: dict) -> tuple[str, str, str]:
    """Keep the original event key and full content alongside the single-line summary."""
    kind = str(event.get("event") or "gebeurtenis")
    line = " · ".join(str(part) for part in _message(kind, event) if part)
    return kind, shorten(line, width=150, placeholder="…"), _details(event)
