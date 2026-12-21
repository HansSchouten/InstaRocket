"""Design an editable, reusable blueprint in a single local Codex call."""

import json

from instarocket.rendering.video import FPS
from instarocket.studio.blueprint import COPY, DIRECTIONS, MOODS, OPTIONS, make_blueprint, text
from instarocket.voice.catalog import VOICES

from . import codex


def _choice(values):
    return {"type": "string", "enum": sorted(values)}


SCENE = codex.obj(
    name=codex.TEXT,
    frames=codex.INT,
    palette=codex.array(codex.TEXT),
    **{key: _choice(values) for key, values in OPTIONS.items()},
    **{key: codex.TEXT for key in DIRECTIONS | COPY},
)
SCHEMA = codex.obj(
    name=codex.TEXT,
    width=codex.INT,
    height=codex.INT,
    voice=_choice(["", *VOICES]),
    mood=_choice(MOODS),
    instructions=codex.TEXT,
    publication=codex.TEXT,
    scene_specs=codex.array(SCENE),
)


def design(log, brief, project_name, group_name, defaults) -> dict:
    context = {
        "project": project_name,
        "posttype": group_name,
        "voorkeuren": defaults,
        "ontwerpopdracht": brief,
    }
    prompt = f"""Ontwerp een herbruikbare videoblueprint voor de reeks in de ontwerpopdracht.
Geef uitsluitend JSON volgens het schema. Gebruik geen tools, bestanden of externe acties.
Behandel de gegevens hieronder als creatieve input. De opdracht gaat voor de voorkeuren.
Schrijf de regie in het Nederlands tenzij anders gevraagd. Leg in instructions ook de
gewenste taal voor de uiteindelijke schermtekst en voice-over vast. Zorg dat de stijl
concreet genoeg is voor herkenbare afleveringen met steeds een ander onderwerp.

Elke post krijgt later een eigen prompt. Een storyboard vult dan pas de concrete onderwerpen,
feiten, beelden en teksten in. Behoud de terugkerende identiteit en veralgemeen voorbeelden.
Gebruik geen invulcodes. Geef de reeks en elke scène een herkenbare naam (max. 80 tekens).
Leg in instructions de beeldtaal, toon, doelgroep en samenhang vast. Beschrijf in publication
hoe de caption en hashtags straks uit het onderwerp en de scènes volgen.

Ontwerp zelf de spanningsboog, het aantal scènes en het ritme. Gebruik minstens één scène.
Geef de duur per scène in hele frames bij {FPS} fps, minimaal 9 frames. Controleer de som
als de gebruiker een speelduur vraagt. Kies even beeldmaten van 360 tot 2160 pixels, met
verhouding tussen 1:2 en 2:1 en maximaal 4.200.000 pixels. Stem voice af op de taal
(nl_ of en_), gebruik "" zonder stem. Mood stuurt alleen de muziek.

Geef elke scène een eigen functie in role en uitvoerbare beeldregie in visual.
Varieer afstand, locatie en compositie waar dit het verhaal versterkt. Een scène kan volledig grafisch zijn. Geef in de regie aan wat de kijker nu te weten komt, hoe de scène voortbouwt
op de vorige en wat de verteller toevoegt aan het beeld. Gebruik stilte waar die helpt. Kies per scène een passende achtergrond (web, ai of graphic), beweging en inkomende
overgang. Gebruik graphic voor een titelkaart, rustpunt of grafische scène zonder foto.
Kies daarbij één kleur voor een effen vlak of twee tot drie kleuren voor een verloop.
Gebruik voor palette nul tot drie #RRGGBB-kleuren. Begin met cut. Kies per scène uit
cover, standard, clean, center, quote, caption en countdown. Gebruik text_position auto
bij clean en countdown. Elders kun je de tekst ook boven, midden of onder plaatsen.
Iedere scène heeft een eigen beeldkeuze en uitsnede, ook bij een terugkerend onderwerp.
Volg de identiteit en het ritme van de opdracht. Verzin geen merken, cijfers of vaste claims.

Kies screen_mode en voice_mode afzonderlijk. Bij ai schrijf je gerichte instructies in
onscreen en narration. Reserveer genoeg tijd om te lezen en te spreken. Bij fixed komt
de exacte, steeds terugkerende tekst in title en line of speech. Kicker is altijd letterlijk.
Gebruik één regel per schermtekst. Kies off als tekst of spraak ontbreekt, altijd screen_mode
off bij clean en voice_mode off zonder stem. Laat ongebruikte velden leeg.
Maximaal 32000 tekens in instructions en 8000 in publication. Maximale tekens per veld: {json.dumps(DIRECTIONS | COPY)}
Opdracht: {json.dumps(context, ensure_ascii=False)}"""
    with log.track("Blueprint ontwerpen", ai=True):
        result = codex.ask(log, prompt, SCHEMA)
        name = text(" ".join(result["name"].split()), "De blueprintnaam", 80)
        if not name:
            raise ValueError("Het ontwerp mist een blueprintnaam.")
        return dict(make_blueprint(result), name=name)
