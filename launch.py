"""Start a local dashboard or reopen the server we started earlier."""

import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

URL = "http://127.0.0.1:8501/"


def ready():
    try:
        with urllib.request.urlopen(URL + "_stcore/health", timeout=1) as r:
            return r.read(16).strip() == b"ok"
    except OSError:
        return False


if __name__ == "__main__":
    if ready():
        webbrowser.open(URL)
        sys.exit(0)
    server = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app.py"], cwd=Path(__file__).resolve().parent
    )
    for _ in range(60):
        if server.poll() is not None:
            sys.exit(server.returncode)
        if ready():
            webbrowser.open(URL)
            break
        time.sleep(0.35)
    try:
        sys.exit(server.wait())
    except KeyboardInterrupt:
        if server.poll() is None:
            server.terminate()
