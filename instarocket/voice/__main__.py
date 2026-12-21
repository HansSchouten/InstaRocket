"""Install the configured Piper voices via python -m instarocket.voice."""

from .synthesis import VOICES, install

if __name__ == "__main__":
    for key in VOICES:
        print(install(key), flush=True)
