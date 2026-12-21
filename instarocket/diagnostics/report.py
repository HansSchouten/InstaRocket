"""Offline HTML report. Escape prompts, paths and external metadata."""

import json
from html import escape

from instarocket.storage import load


def report(root):
    debug = root / "debug"
    data = load(debug / "usage.json")
    project = load(root / "project.json")
    events = [
        json.loads(line)
        for line in (debug / "timeline.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    total, price = data["total"], data["rates"]
    state = "Voltooid" if events[-1].get("success") else "Onderbroken"
    blocks = [
        """<!doctype html><html lang="nl"><meta charset="utf-8"><meta name="viewport"
    content="width=device-width, initial-scale=1"><title>InstaRocket · Productierapport</title>
    <style>
    *{box-sizing:border-box}body{margin:0 auto;width:min(1150px,93%);font:16px/1.5 system-ui;
    color:#182f2b;background:#f6f5ee;padding:40px 0 80px} header{display:flex;align-items:center;
    justify-content:space-between;border-bottom:1px solid #becbc6;padding-bottom:17px}
    header b{font-size:20px;letter-spacing:-.7px}b i{color:#d84628}h1{font:normal clamp(40px,7vw,72px)/1
    Georgia;letter-spacing:-2px;margin:38px 0 20px}p{max-width:90ch}section{display:flex;flex-wrap:wrap;
    gap:2px;margin:28px 0}article{background:#173d35;flex:1;padding:20px;color:#c2d4d0;min-width:170px}
    strong{display:block;color:white;font-size:26px;font-variant-numeric:tabular-nums}
    article:last-of-type{background:#f8c8a9;color:#663621}article:last-of-type strong{color:#512512}
    a{color:#12624e;text-underline-offset:3px}nav{display:flex;gap:16px;flex-wrap:wrap}
    div{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px;background:white}
    td,th{text-align:right;font-variant-numeric:tabular-nums;padding:11px;border-bottom:1px solid #dadfdc}
    td:first-child,th:first-child{text-align:left;min-width:190px;max-width:340px}
    th,tfoot{background:#e3eae4}summary{cursor:pointer;font-weight:600;padding:16px 0}
    details{border-top:1px solid #c1ccc4;padding:2px 6px}time{font-size:13px;font-weight:400;
    color:#52716b;margin-right:12px}pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:16px;
    background:white;border-left:3px solid #89a494;font:14px/1.55 Consolas,monospace}
    .prompt{border-color:#e05b37}.error{color:#b72816}small{color:#49685e;display:block;margin:10px 0}
    h2{margin-top:42px;font-size:23px}footer{margin-top:36px}
    </style><header><b>Insta<i>Rocket</i></b><span>Productierapport · """
        + state
        + "</span></header>",
        f"<h1>{project['duration']} seconden · {escape(project['mode'].capitalize())}</h1>",
        f"<p>{escape(project['prompt'])}</p>",
        "<nav>"
        + " ".join(
            f'<a href="../{file}">{label}</a>'
            for file, label in [
                ("reel.mp4", "Reel"),
                ("post.txt", "Bericht"),
                ("credits.txt", "Bronnen"),
                ("storyboard.json", "Storyboard"),
            ]
            if (root / file).exists()
        )
        + ' <a href="timeline.jsonl">JSONL</a> <a href="usage.json">Verbruik</a></nav>',
        "<section>",
    ]
    for k, v in [
        ("Gemeten tokens", total["total_tokens"]),
        ("Waarvan cache", total["cached_input_tokens"]),
        ("AI-beelden", total["images"]),
        ("API-schatting", f"USD {total['estimated_usd']:.5f}"),
    ]:
        blocks.append(f"<article>{k}<strong>{v}</strong></article>")
    blocks.append("</section><h2>Verbruik per stap</h2>")
    blocks.append("""<label><input id="ai" type="checkbox" checked> Alleen Codex-aanroepen tonen</label>
    <style>body:has(#ai:checked) .local{display:none}</style>""")
    if total["unknown_steps"]:
        blocks.append(
            f'<p class="error">Geen meting voor stap {total["unknown_steps"]}. Som is onvolledig.</p>'
        )
    blocks.append("""<div><table><thead><tr><th>Stap</th><th>Sec.</th><th>In</th><th>In cache</th>
    <th>Uit</th><th>Tokens</th><th>Model $</th><th>Beeld $</th><th>Zoeken $</th><th>Som $</th></tr></thead><tbody>""")
    for step in data["steps"] + [total]:
        if step is total:
            blocks.append("</tbody><tfoot><tr><td>Totaal</td><td>–</td>")
        else:
            status = ("error " if step["status"] != "ok" else "") + (
                "" if step["model"] else "local"
            )
            blocks.append(
                f'<tr class="{status}"><td><a href="#s{step["id"]}">{step["id"]}. {escape(step["name"])}</a></td><td>{step["seconds"]:.1f}</td>'
            )
        for k in ("input_tokens", "cached_input_tokens", "output_tokens", "total_tokens"):
            blocks.append(f"<td>{step[k] if step.get('usage_known', True) else '?'}</td>")
        for k in ("tokens_usd", "image_usd", "search_usd", "estimated_usd"):
            blocks.append(f"<td>{step[k]:.5f}</td>")
        blocks.append("</tr>")
    blocks += ["</tfoot></table></div>", f"<small>{escape(' '.join(data['notes']))}</small>"]
    rates = price["per_million"][project["model"]]
    blocks.append(f"""<p>{escape(project["model"])} · {escape(price["tier"])} · USD per miljoen tokens
    {rates["input"]} invoer, {rates["cached"]} cache, {rates["output"]} uitvoer.
    Beeldreferentie {escape(price["image_reference"])} à USD {price["image_usd"]}.
    Openbare fotobanken tellen niet als OpenAI-zoekopdracht.</p>
    <nav><a href="{escape(price["source"])}">API-prijzen van {price["checked"]}</a>
    <a href="{escape(price["image_source"])}">Beeldtarieven</a><a href="pricing.json">Tarieven van deze run</a></nav>
    <h2>Tijdlijn in UTC</h2><p>Klap een stap uit voor de invoer en de zichtbare antwoorden van Codex.
    Het JSONL-bestand bevat ook schema’s, zoekresultaten en technische details.</p>""")
    for step in data["steps"]:
        category = "" if step["model"] else "local"
        blocks.append(
            f'<details class="{category}" id="s{step["id"]}"><summary><time>{step["start"][11:19]}</time>{step["id"]}. {escape(step["name"])}</summary>'
        )
        for event in events:
            if event["step"] != step["id"]:
                continue
            kind = event["event"]
            if kind in {
                "prompt",
                "response",
                "error",
                "source_error",
                "cli_error",
                "web_search",
                "source_retry",
                "warning",
                "photo_search",
                "download",
                "tool",
                "usage",
                "generated",
                "download_error",
                "fallback",
                "review",
                "music",
            }:
                msg = event.get("text") or json.dumps(
                    {k: v for k, v in event.items() if k not in ("event", "time", "step")},
                    ensure_ascii=False,
                    indent=2,
                )
                blocks.append(
                    f'<time>{event["time"][11:23]}</time>{escape(kind)}<pre class="{kind}">{escape(msg)}</pre>'
                )
                if event.get("attachment"):
                    blocks.append('<a href="choices.jpg">Bekijk het contactblad</a><br>')
        blocks.append("</details>")
    blocks.append(
        "<footer>Lokaal debugrapport · Deel dit bestand alleen als je de prompts en lokale paden wilt delen.</footer></html>"
    )
    (debug / "index.html").write_text("\n".join(blocks), encoding="utf-8")
