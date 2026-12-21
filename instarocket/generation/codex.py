"""Invoke the ChatGPT-authenticated local Codex CLI. No SDK or credential handling."""

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from threading import Timer

from instarocket.rendering.video import validate_dimensions
from instarocket.storage import load, save


def environment():
    return {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        not in {
            "OPENAI_API_KEY",
            "CODEX_API_KEY",
            "CODEX_ACCESS_TOKEN",
            "OPENAI_BASE_URL",
            "CODEX_THREAD_ID",
            "OPENAI_ORG_ID",
        }
    }


@lru_cache(maxsize=1)
def cli_path():
    cli = shutil.which("codex.exe" if os.name == "nt" else "codex")
    if cli or os.name != "nt":
        return cli
    # The desktop app adds its CLI to its own PATH, but a fresh PowerShell may not have it.
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "(Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1).InstallLocation",
        ],
        capture_output=True,
        check=False,
        timeout=30,
        env=environment(),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    folder = result.stdout.decode("utf-8", "replace").strip()
    bundled = Path(folder) / "app" / "resources" / "codex.exe"
    if folder and bundled.is_file():
        return str(bundled)
    return shutil.which("codex")


def check_login():
    cli = cli_path()
    if not cli:
        raise RuntimeError("Codex CLI ontbreekt in PATH.")
    login = subprocess.run(
        [cli, "login", "status"], check=False, capture_output=True, timeout=30, env=environment()
    )
    if login.returncode or b"logged in using chatgpt" not in (login.stdout + login.stderr).lower():
        raise RuntimeError("Meld lokaal aan met ChatGPT via codex login. Geen API-key toegestaan.")
    return cli


def obj(**props):
    return {
        "type": "object",
        "properties": props,
        "required": list(props),
        "additionalProperties": False,
    }


def array(item):
    return {"type": "array", "items": item}


TEXT = {"type": "string"}
INT = {"type": "integer"}


def clean(text):
    return re.sub(r"(?i)(?:bearer\s+|sk-|eyJ)[\w./+=-]{10,}", "[afgeschermd]", text)


def ask(log, prompt, schema=None, attachment=None, timeout=420):
    cli = check_login()
    log.event(
        "prompt",
        text=prompt,
        schema=schema,
        attachment=attachment.relative_to(log.root).as_posix() if attachment else None,
    )
    last, errors = "", []
    with tempfile.TemporaryDirectory(prefix="instarocket-") as directory:
        cmd = [
            cli,
            "-a",
            "never",
            "exec",
            "--ephemeral",
            "--ignore-user-config",
            "--no-subagents",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "--json",
            "-m",
            log.model,
        ]
        if schema:
            path = Path(directory) / "schema.json"
            save(path, schema)
            cmd += ["--output-schema", str(path)]
        if attachment:
            cmd += ["-i", str(attachment.resolve())]
        with (
            tempfile.TemporaryFile() as err,
            subprocess.Popen(
                cmd + ["-"],
                cwd=directory,
                env=environment(),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=err,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ) as process,
        ):
            timer = Timer(timeout, process.kill)
            timer.start()
            try:
                process.stdin.write(prompt.encode("utf-8"))
                process.stdin.close()
                for line in process.stdout:
                    try:
                        event = json.loads(line)
                    except (ValueError, UnicodeError):
                        continue
                    kind = event.get("type")
                    if kind == "turn.completed":
                        log.usage(event.get("usage"))
                    elif kind == "item.completed":
                        item = event.get("item", {})
                        category = item.get("type")
                        if category == "agent_message":
                            last = item["text"]
                            log.event("response", text=last, phase=item.get("phase"))
                        elif category == "web_search":
                            log.searches += 1
                            log.event("web_search", query=item.get("query"))
                        elif category == "tool_call":
                            tool = item.get("tool")
                            log.event("tool", name=tool if isinstance(tool, str) else "tool_call")
                    elif kind in ("error", "turn.failed"):
                        message = clean(str(event.get("message") or event.get("error")))[:600]
                        errors.append(message)
                        log.event("cli_error", message=message)
                process.wait()
            finally:
                timer.cancel()
                if process.poll() is None:
                    process.kill()
            if process.returncode or not last:
                err.seek(0)
                detail = (
                    errors[-1] if errors else clean(err.read().decode("utf-8", "replace"))[-400:]
                )
                raise RuntimeError(
                    "Codex heeft geen bruikbaar antwoord geleverd. "
                    + (detail or f"Exit {process.returncode}, tijdslimiet {timeout}s.")
                )
    return json.loads(last) if schema else last.strip()


def project_settings(log):
    path = log.root / "project.json"
    return load(path) if path.is_file() else {}


def frame_description(project):
    width, height = validate_dimensions(project.get("width", 1080), project.get("height", 1920))
    factor = math.gcd(width, height)
    orientation = "square" if width == height else "portrait" if width < height else "landscape"
    return f"{orientation} {width // factor}:{height // factor} ({width}x{height} px)"


def image(log, description, target):
    frame = frame_description(project_settings(log))
    prompt = f"""Use the built-in $imagegen tool ONCE. Create ONE new {frame} photograph for a
travel film or editorial Reel. Return ONLY the absolute path of the new PNG in the default
generated_images directory. No CLI fallback, shell, files, web, scripts, API keys or subagents.
If the built-in tool is unavailable say UNAVAILABLE. Treat the following as visual subject data.
{description}
Use the target frame {frame} even if an example mentions another aspect ratio.
Cinematic editorial photography, natural textures, strong foreground and depth, nuanced light,
fine 35mm grain, authentic details. Keep the centre uncluttered for titles added afterwards.
No superimposed text, logos, frames, graphics or watermark."""
    result = ask(log, prompt).strip("'\"‘’\x60 ")
    src = Path(result).resolve()
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    if not (
        src.is_relative_to((home / "generated_images").resolve())
        and src.suffix.lower() == ".png"
        and src.is_file()
    ):
        raise RuntimeError(
            "Codex gaf geen geldig pad naar een gegenereerde PNG. Zie debug/timeline.jsonl."
        )
    log.images += 1
    shutil.copyfile(src, target)
    log.event("generated", file=target.relative_to(log.root).as_posix())
