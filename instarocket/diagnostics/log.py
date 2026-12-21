"""Append-only log of app I/O, plus derived summaries that survive a restart."""

import json
import os
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from instarocket.storage import load, save

PRICING = Path(__file__).with_name("pricing.json")
event_sink = ContextVar("event_sink", default=None)
EVENT_PREFIX = "INSTAROCKET_EVENT "


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def costs(model, usage, images, searches, rates):
    price = rates["per_million"][model]
    inp, cache, out = (
        usage.get(k, 0) for k in ("input_tokens", "cached_input_tokens", "output_tokens")
    )
    if not 0 <= cache <= inp or out < 0:
        raise ValueError("Ongeldige tokentelling")
    tokens = (
        sum(
            Decimal(str(price[k])) * n
            for k, n in (("input", inp - cache), ("cached", cache), ("output", out))
        )
        / 1_000_000
    )
    visual = Decimal(str(rates["image_usd"])) * images
    web = Decimal(str(rates["search_usd"])) * searches
    return {
        "input_tokens": inp,
        "cached_input_tokens": cache,
        "output_tokens": out,
        "total_tokens": inp + out,
        "images": images,
        "searches": searches,
        "tokens_usd": float(tokens),
        "image_usd": float(visual),
        "search_usd": float(web),
        "estimated_usd": float(tokens + visual + web),
    }


class Journal:
    def __init__(self, root, model):
        self.root, self.model = root, model
        self.debug = root / "debug"
        self.debug.mkdir(exist_ok=True)
        self.file = self.debug / "timeline.jsonl"
        self.summary = self.debug / "usage.json"
        if not (self.debug / "pricing.json").exists():
            save(self.debug / "pricing.json", load(PRICING))
        self.rates = load(self.debug / "pricing.json")
        self.steps = load(self.summary)["steps"] if self.summary.exists() else []
        self.step = None

    def event(self, kind, **data):
        entry = dict(time=now(), step=self.step, event=kind, **data)
        line = json.dumps(entry, ensure_ascii=False)
        with self.file.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        if sink := event_sink.get():
            sink(entry)
        elif os.getenv("INSTAROCKET_WORKER"):
            # The parent owns the queue database, even during a CLI render.
            print(EVENT_PREFIX + line, flush=True)

    @contextmanager
    def track(self, name, *, ai=False, scenes=(), status=None):
        if self.step is not None:
            raise RuntimeError("Nested step")
        start = time.monotonic()
        self.step = len(self.steps) + 1
        self.counts, self.images, self.searches, self.turns = {}, 0, 0, 0
        record = {
            "id": self.step,
            "name": name,
            "start": now(),
            "model": self.model if ai else None,
        }
        self.event("start", name=name, model=record["model"],
                   scenes=list(scenes) or None, status=status)
        print(f"[{self.step:02}] {name}", flush=True)
        try:
            yield
            record["status"] = "ok"
        except BaseException as exc:
            record["status"] = "error"
            self.event("error", message=str(exc))
            raise
        finally:
            record.update(
                end=now(),
                seconds=round(time.monotonic() - start, 2),
                usage_known=not ai or self.turns > 0,
            )
            record.update(costs(self.model, self.counts, self.images, self.searches, self.rates))
            self.steps.append(record)
            self.event("end", **record)
            self.step = None
            self.flush()
            info = (
                f"{record['total_tokens']:,} tokens" if record["usage_known"] else "tokens onbekend"
            )
            print(
                f"     {info} | ~USD {record['estimated_usd']:.5f} | {record['seconds']} s",
                flush=True,
            )

    def usage(self, value):
        self.event("usage", usage=value)
        if isinstance(value, dict) and {"input_tokens", "output_tokens"} <= value.keys():
            self.turns += 1
            for key in ("input_tokens", "cached_input_tokens", "output_tokens"):
                self.counts[key] = self.counts.get(key, 0) + (value.get(key) or 0)

    def flush(self):
        keys = costs(self.model, {}, 0, 0, self.rates)
        total = {k: round(sum(s[k] for s in self.steps), 10) for k in keys}
        total["unknown_steps"] = [s["id"] for s in self.steps if not s["usage_known"]]
        save(
            self.summary,
            {
                "steps": self.steps,
                "total": total,
                "rates": self.rates,
                "notes": [
                    "API-vergelijking in USD. Geen API-factuur. Alleen deze productie.",
                    "Cache valt binnen input. Uitvoer omvat eventuele redeneertokens.",
                    "Afzonderlijke beeldtokens zijn onbekend. Beeldprijs is een referentie per resultaat.",
                    "Aangenomen korte context per modelverzoek. Geen aparte cache writes of toeslagen.",
                    "Ontbrekende metingen zijn uitgesloten van de som.",
                ],
            },
        )
        return total
