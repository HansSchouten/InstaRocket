"""Scene choices supported by the built-in renderer."""

SOURCES = {"graphic", "web", "ai"}
POSITIONABLE = {"cover", "standard", "center", "quote", "caption"}
LAYOUTS = POSITIONABLE | {"clean", "countdown"}
