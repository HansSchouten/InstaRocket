"""Design an editable, reusable blueprint in a single local Codex call."""

import json

from instarocket.rendering.video import FPS
from instarocket.studio.blueprint import OPTIONS, SCENE_TEXT, make_blueprint, text
from instarocket.voice.catalog import VOICES

from . import codex

FINISHING = """Met finishing kan Codex de hele video zelf maken of afzonderlijke scènes
bewerken met eigen code, animatie, data, geluid, externe media en andere tools. Zet hier
de creatieve opdracht die verder gaat dan de standaardvelden. Kies voor zelf te bouwen
scènes custom als bron en beschrijf het beoogde resultaat in visual. Codex krijgt
ook de oorspronkelijke opdracht en scènegegevens. De uitvoer behoudt de gekozen afmetingen,
framerate en speelduur. Laat finishing leeg als de standaardmontage volstaat."""


def _choice(values):
    return {"type": "string", "enum": sorted(values)}


SCENE = codex.obj(
    name=codex.TEXT,
    frames=codex.INT,
    palette=codex.array(codex.TEXT),
    **{key: _choice(values) for key, values in OPTIONS.items()},
    **{key: codex.TEXT for key in SCENE_TEXT},
)
SCHEMA = codex.obj(
    name=codex.TEXT,
    width=codex.INT,
    height=codex.INT,
    voice=_choice(["", *VOICES]),
    background_music={"type": "boolean"},
    music_prompt=codex.TEXT,
    instructions=codex.TEXT,
    publication=codex.TEXT,
    finishing=codex.TEXT,
    scene_specs=codex.array(SCENE),
)


def design(log, brief, project_name, post_type_name) -> dict:
    context = {
        "project": project_name,
        "posttype": post_type_name,
        "ontwerpopdracht": brief,
    }
    prompt = f"""Ontwerp een herbruikbare blueprint voor de beschreven video.
Geef het ontwerp als JSON volgens het schema.
Volg de ontwerpopdracht en de gevraagde taal. Kies zelf hoe je het idee uitwerkt.
Geef de blueprint en elke scène een naam. Gebruik instructions voor de regie van het geheel,
publication voor de publicatietekst en hashtags, role en visual voor de regie per scène.
Maak duidelijk wat vaststaat en wat per onderwerp mag variëren.
{FINISHING}

Geef de duur per scène in positieve hele frames bij {FPS} fps. Controleer de som
als de gebruiker een speelduur vraagt. Kies positieve, even beeldmaten in pixels.
Stem voice af op de taal,
gebruik "" zonder stem. Zet background_music alleen op true als de gebruiker
achtergrondmuziek vraagt. Beschrijf specifieke muzikale wensen in music_prompt. Laat dit
veld anders leeg zodat de muziekzoeker zelf passende muziek bij de video kan vinden.
Verzin geen bestandsnamen.

Bron graphic gebruikt een grafische achtergrond zonder foto. Geef palette als lijst van
#RRGGBB-kleuren.
Kies screen_mode en voice_mode afzonderlijk. Bij ai staan de instructies in onscreen en
narration. Bij fixed komt de exacte tekst in title en line of speech. Kicker is letterlijk.
Kies off als tekst of spraak ontbreekt. Laat ongebruikte velden leeg.
Opdracht: {json.dumps(context, ensure_ascii=False)}"""
    with log.track("Blueprint ontwerpen", ai=True):
        result = codex.ask(log, prompt, SCHEMA)
        name = text(result["name"], "De blueprintnaam")
        if not name:
            raise ValueError("Het ontwerp mist een blueprintnaam.")
        return dict(make_blueprint(result), name=name)
