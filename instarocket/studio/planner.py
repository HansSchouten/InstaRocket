"""Local calendar days, separate from publication timestamps and rendering inputs."""

from datetime import date


def _day(value):
    # fromisoformat also accepts ISO week dates and dates without hyphens.
    try:
        canonical = date.fromisoformat(value).isoformat()
    except (TypeError, ValueError) as exc:
        raise ValueError("Kies een geldige kalenderdatum.") from exc
    if canonical != value:
        raise ValueError("Gebruik een datum in de vorm JJJJ-MM-DD.")
    return canonical


def concept_date(cmd, post, status):
    value = cmd.get("planned_date", post.get("planned_date", ""))
    if value != "":
        value = _day(value)
    return value if status == "concept" else ""


def parse_exception(cmd, resolve_post_type):
    """None restores the weekly pattern. An empty list explicitly skips this day."""
    day = _day(cmd.get("date"))
    reset = cmd.get("reset", False)
    if reset is True:
        return day, None
    if reset is not False:
        raise ValueError("Ongeldige keuze voor het herstellen van het weekritme.")
    note = cmd.get("note", "")
    if not isinstance(note, str):
        raise ValueError("De notitie moet tekst zijn.")
    post_type_ids = cmd.get("post_type_ids")
    if not isinstance(post_type_ids, list) or not all(isinstance(key, str) for key in post_type_ids):
        raise ValueError("Kies de posttypes voor deze dag.")
    selected = list(dict.fromkeys(resolve_post_type(key) for key in post_type_ids))
    return day, {"post_type_ids": selected, "note": note.strip()}
