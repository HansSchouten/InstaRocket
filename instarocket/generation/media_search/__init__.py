"""Open-web discovery shared by stills, footage and audio."""

import json

from .. import codex

ASSET = codex.obj(**{field: codex.TEXT for field in (
    "title", "page", "url", "author", "license", "license_url"
)})
KINDS = ("photo", "video", "audio")


def discover(log, requests, *, context=None, feedback=None, status="Media zoeken"):
    """Research only the requested assets, with context supplied by the calling editor."""
    if not requests:
        return []
    tasks = [dict(request, request=i) for i, request in enumerate(requests, 1)]
    kinds = {task["kind"] for task in tasks}
    if not kinds <= {*KINDS, "auto"}:
        raise ValueError("Onbekend mediatype.")
    brief = {"requests": tasks, "context": context, "failed_downloads": feedback}
    hints = []
    if "auto" in kinds:
        hints.append("For auto, infer the requested kind from the user's words before searching. "
                     "If unspecified use photo. A clip with its original sound is one video request.")
    if "photo" in kinds or "auto" in kinds:
        hints.append("A photo page featuring the right main photograph works even without a direct URL.")
    music = kinds == {"audio"} and all(s.get("purpose") == "background_music" for s in tasks)
    if music:
        hints.append("""Find playable audio for the requested soundtrack. Follow the musical brief.
Prefer tracks with clear reuse rights for the intended project. Include the title, artist,
source page, license name, license URL and a direct downloadable audio URL when available.""")
    elif kinds & {"audio", "video", "auto"}:
        hints.append("Describe useful segments and known timecodes in the title.")
    prompt = f"""Use live web search now. Only research the requested media for each scene.
The scope is {', '.join(sorted(kinds))}. Context is for relevance, not additional tasks.
Choose your own research strategy, languages,
queries, websites and creative interpretation. Follow links and inspect individual pages.
Change source or approach when blocked. Preserve the identity of real subjects.
Rank the strongest options first. Include alternatives on independent sites. Prefer clear
reuse rights. Supply the actual source page and a direct media URL when visible.
{' '.join(hints)}
Never invent links, creators, timecodes or rights. Leave unknown fields empty.
Use download feedback to find different options. Give a genuinely different next_approach
if there is a promising avenue left should these links fail, otherwise leave it empty.
Return a result for each request number.
Brief: {json.dumps(brief, ensure_ascii=False)}"""
    schema = codex.obj(results=codex.array(codex.obj(
        request=codex.INT, kind={"type": "string", "enum": list(KINDS) if "auto" in kinds else sorted(kinds)},
        candidates=codex.array(ASSET), next_approach=codex.TEXT,
    )))
    label = "Andere bronnen zoeken" if feedback else "Media zoeken op internet"
    numbers = [s["id"] for s in tasks if "id" in s]
    label += f" · scènes {', '.join(map(str, numbers))}" if numbers else " · achtergrondmuziek"
    with log.track(label, ai=True, scenes=numbers, status=status):
        data = codex.ask(log, prompt, schema, timeout=max(420, len(tasks) * 120))
        if not log.searches:
            log.event("warning", message="Codex heeft geen webzoekactie gerapporteerd.")
        results = {r["request"]: r for r in data["results"]}
        return [results.get(task["request"], {}) for task in tasks]
