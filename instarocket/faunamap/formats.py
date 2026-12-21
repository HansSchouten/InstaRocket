"""FaunaMap post types, default outlines and editable text placement."""

from instarocket.voice.catalog import DEFAULT_PIPER

COUNTRY = "country-spotlight"
QUIZ = "guess-bird-reel"
PHOTO = "photo-of-the-week"
VOICE = DEFAULT_PIPER

SERIES = {
    COUNTRY: (
        "Country in the Spotlight",
        1,
        "bright",
        """Take birders to three distinct habitats in the requested country. Start on an inviting
sense of place. For each stop, name a species and a real, accessible birding location. Give one
observation tip that someone could actually use there. Let the stops feel different, like moving
from tidal flats to woodland. Keep the final invitation to plan a trip with FaunaMap natural.
Build a saveable English caption with an opening, a compact field note for each stop and a reason
to open FaunaMap. Prefer a local detail to promotional adjectives. Do not promise sightings or
disclose nests. Respect a requested species list, region or season when supplied.""",
        [
            (4, "Open met de bestemming en een pakkend vooruitzicht.", "out"),
            (7, "Eerste soort, kijkplek en een gerichte observatietip.", "in"),
            (7, "Tweede soort in een ander habitat en een kijktip.", "out"),
            (7, "Derde soort, plek en een detail om op te letten.", "in"),
            (5, "Sluit af met een uitnodiging om in FaunaMap te plannen.", "still"),
        ],
    ),
    QUIZ: (
        "Guess the Bird",
        3,
        "pulse",
        """Make a playable English bird quiz. Invite a guess, let the audience listen, then reveal
the same bird with its English name and a distinctive field mark. Keep both the question and the
clue free of the answer. If no sound recording is available, make the clue visual or behavioural
and never imply that the audience can hear a bird. Keep the countdown free of narration.
After the answer, invite viewers to try identifying wildlife with FaunaMap. The caption should
start with the challenge. Leave space before the spoiler, show the answer, include a useful
recognition note and end with a friendly question or invitation. Avoid generic trivia.""",
        [
            (3, "Vraag om te raden zonder de vogel te verraden.", "still"),
            (10, "Geef één aanwijzing en laat ruimte om te luisteren.", "still"),
            (6, "Onthul de vogel en één herkenningskenmerk.", "out"),
            (5, "Nodig de kijker uit om een vogel te herkennen met FaunaMap.", "still"),
        ],
    ),
    PHOTO: (
        "Photo of the Week",
        6,
        "calm",
        """Celebrate a real FaunaMap community observation in English. Let the photograph do the work.
Choose a compelling frame that reads well on a phone. Prefer a clear subject, expressive gesture,
natural light and an uncluttered background. Preserve a surprising moment even if the image is not
technically perfect. Keep the photographer's credit legible. Draw attention to one visible detail
and end with a warm invitation to submit a sighting. Do not invent a backstory, camera settings,
location or author. Use a short caption that feels personal to this image. Default to a quiet,
silent film so the publisher can add audio in Instagram.""",
        [
            (4, "Presenteer de gekozen communityfoto en de week.", "out"),
            (5, "Maak één bijzonder detail van de waarneming zichtbaar.", "in"),
            (3, "Bedank de maker en nodig uit om zelf een foto te delen.", "still"),
        ],
    ),
}

PALETTES = {
    COUNTRY: ["#deb97f", "#3b7b76", "#153933"],
    QUIZ: ["#e6c46a", "#376655", "#102825"],
    PHOTO: ["#ede6d7", "#808775", "#203936"],
}


LENGTHS = {key: len(outline) for key, (*_, outline) in SERIES.items()}
TEXT_POSITIONS = {
    COUNTRY: (1, 2, 3, 4),
    QUIZ: (3,),
    PHOTO: (1, 2),
}


def format_of(project):
    key = (project.get("blueprint") or {}).get("format")
    return key if key in SERIES else ""
