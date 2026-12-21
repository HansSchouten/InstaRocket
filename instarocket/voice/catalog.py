"""Stable voice ids shared by project settings, the editor and the renderer."""

import hashlib
from functools import lru_cache
from typing import NamedTuple

from . import local


class Voice(NamedTuple):
    model: str
    label: str
    language: str


DEFAULT_PIPER = "en_US-lessac-medium"
PIPER = {
    DEFAULT_PIPER: "5efe09e69902187827af646e1a6e9d269dee769f9877d17b16b1b46eeaaf019f",
    "en_GB-cori-high": "470b4dd634c98f8a4850d7626ffc3dfc90774628eeef6605a6dd8f88f30a5903",
    "nl_NL-pim-medium": "1e1ed370c3b60ca734e525bdcd1f05f71b42bfb0a15693f1e89c012d72052d2a",
    "nl_BE-nathalie-medium": "2f12aea027806c24a0e9fb00080d2ee4cb0954604cc74e2fcdfe40b5d1015a09",
}
CHATTERBOX = "en_chatterbox-default"
# The picker preselects the first available voice of each model.
VOICES = {
    DEFAULT_PIPER: Voice("Piper", "Lessac", "Engels (VS)"),
    "en_GB-cori-high": Voice("Piper", "Cori", "Engels (VK)"),
    "nl_NL-pim-medium": Voice("Piper", "Pim", "Nederlands"),
    "nl_BE-nathalie-medium": Voice("Piper", "Nathalie", "Vlaams"),
    **{
        f"en_voxcpm2-{label.lower()}": Voice("VoxCPM2", label, "Engels")
        for label in (
            "Oliver",
            "Sophie",
            "James",
            "Charlotte",
            "Henry",
            "Emma",
            "Jack",
            "Noah",
        )
    },
    **{
        f"nl_voxcpm2-{label.lower()}": Voice("VoxCPM2", label, "Nederlands")
        for label in ("Daan", "Lotte", "Eva", "Mila")
    },
    CHATTERBOX: Voice("Chatterbox", "Standaard", "Engels"),
}


def reference(name):
    return local.VOX / "voices" / (VOICES[name].label.lower() + ".wav")


@lru_cache(maxsize=32)
def _file_hash(path, mtime_ns):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def signature(name):
    """Keep the original Piper cache and invalidate clones when their reference changes."""
    if name in PIPER:
        return PIPER[name]
    path = local.CHATTER / "conds.pt" if name == CHATTERBOX else reference(name)
    if not path.is_file():
        raise ValueError(f"{VOICES[name].model} mist het stemprofiel {path}.")
    return f"{name}:v1:" + _file_hash(path, path.stat().st_mtime_ns)
