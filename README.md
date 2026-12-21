# InstaRocket

Maak vanuit een prompt een video met een caption en hashtags. In Studio kun je het storyboard aanpassen, varianten renderen en een definitieve versie kiezen. Je publiceert zelf.

## Starten

Dubbelklik op **Start InstaRocket.bat**. Houd het venster open zolang er opdrachten lopen. De [lokale Studio](http://127.0.0.1:8501/) draait met Streamlit. Je kunt ook `.\.venv\Scripts\python.exe -m streamlit run app.py` gebruiken.

InstaRocket gebruikt je lokale Codex CLI met de bestaande ChatGPT-login. De worker draait met **Full Access** en voert lokale opdrachten uit zonder bevestiging. Deze opdrachten kunnen ook bestanden buiten de postmap wijzigen. Voor AI-opdrachten is internet nodig. Het gebruik telt mee voor je abonnement.

## Van prompt naar video

1. Kies linksboven een project en ga naar **Posts → Nieuwe post**. Beschrijf wat de kijker moet zien en horen. Je kunt direct beginnen zonder posttype of blueprint.
2. Bij vrije opbouw staat de beeldbron standaard op **AI kiest vrij** (`auto`). Codex bepaalt de aanpak, volgorde en timing op basis van je prompt. Onder **Aanvullende instellingen** kun je onder meer het formaat, de duur, de stem en de muziek kiezen.
3. Kies **Idee opslaan** om alleen de invoer te bewaren, **Alleen storyboard** om het plan eerst te beoordelen of **Post in wachtrij** om de hele productie te starten.
4. In het storyboard kun je scènes toevoegen, dupliceren, verplaatsen en verwijderen. Pas duur, beeldregie, tekst, spraak en publicatietekst aan. Bij verplaatsen gaan opgeslagen beelden en uitsneden mee. Een gewijzigde beeldopdracht vraagt nieuw materiaal voor die scène.
5. Bekijk de gerenderde MP4 en controleer de tekst, het geluid en de bronnen. Het publicatiepakket bevat `reel.mp4`, `cover.jpg` en `post.txt`.

De standaardinstelling is 1080 × 1920 en 30 seconden. Je kunt eigen afmetingen kiezen met positieve, even pixelwaarden. De tijdlijn telt 30 frames per seconde. Elke scène duurt minstens één frame. De scèneduren samen bepalen de totale speelduur.

### Vrije AI-productie

Codex kan per scène een webfoto, een gegenereerd beeld, een grafische achtergrond of **Vrije AI-productie** kiezen. Bij een vrije scène beschrijf je in **Beeldregie** wat er moet gebeuren. Met **Vrije AI-regie** geef je aanwijzingen voor de hele montage.

Klik tijdens de productie op **Montage volgen** zodra het storyboard klaar is. Je kunt afspelen en door de tijdlijn bladeren. Beelden, videofragmenten en geluid verschijnen zodra de maker ze deelt. Je afspeelpositie blijft behouden. Groen boven de tijdlijn geeft beschikbare video aan, geel een stilstaand beeld en paars een fragmentwijziging. De teller toont de totale beschikbare videoduur zonder overlappingen dubbel te tellen.

De worker werkt in de postmap of de map van de gekozen render. Bij volledig vrij beeldontwerp kan Codex direct met `scenes.json` en het aanwezige geluid beginnen. Een bruikbare lokale basismontage komt in `input.mp4`. De definitieve video heet `reel.mp4`. Als de productie mislukt, kun je via de omslag de beschikbare montage bekijken. Met **Hervatten** ga je verder met dezelfde post.

Lokale renders delen automatisch afgeronde delen. AI kan vrij previews en shotgrenzen publiceren via `instarocket/rendering/previews.py`. De aanwijzingen staan in de productieprompt. Het bestand `preview/timeline.jsonl` verwijst naar de media in de werkmap. Een preview mag elk tijdvak beslaan. Bij overlap geldt de laatste update voor dat deel van het beeld of geluid. De editor leest de bestanden via een lokale streamingserver die alleen op 127.0.0.1 luistert.

Herbruikbare code en bestanden staan in `finishing/` bij de oorspronkelijke productie en in `renders/<versie>/finishing/` bij een variant. Een volgende bewerking kan verder bouwen op het werk van de gekozen bronversie.

### Geluid

Via **Versies → Stemvarianten** of **Voice-over → Stemvarianten** kies je een gerenderde bronversie en een of meer lokale stemmen. Ze komen in de gekozen volgorde in de wachtrij. Elke variant kopieert het videospoor zonder hercodering. De oorspronkelijke versie, de montage en je definitieve keuze blijven behouden. De lokale spraaksynthese gebruikt geen Codex-tokens.

Bij maatwerk gebruikt InstaRocket het aparte achtergrondspoor uit `finishing/background.wav` en de eventuele spreektijden uit `finishing/narration.json`. Ontbreekt het aparte achtergrondspoor, dan kan de worker alleen de opgeslagen achtergrondmuziek hergebruiken. Extra effecten uit de gemengde MP4 komen dan niet mee.

**Achtergrondmuziek** staat standaard uit. Zet de schakelaar aan bij de post, blueprint, het storyboard of de montage. Met **AI laten zoeken** zoekt Codex tijdens de productie een nummer. **Muziekstijl** is optioneel. Je kunt ook muziek uit het project kiezen of zelf een bestand **Uploaden**. Dezelfde post kan een eerder gevonden nummer opnieuw gebruiken.

Klik op de stem om Chatterbox, VoxCPM2 of Piper te beluisteren, of kies **Geen voice-over**. **Gemaakt in** meet de spraaksynthese van het voorbeeld zonder het laden van het model. Je kunt de spreektekst laten schrijven of zelf aanpassen. Ongewijzigde opnames worden per post hergebruikt.

De mixer maakt achtergrondmuziek zachter tijdens spraak. Als een zin langer is dan de scène, wordt de opname versneld. Verleng de scène of verkort de tekst als de stem daardoor te snel klinkt.

### Montage en versies

- Kies links een scène of klik op een paars segment bovenaan de filmstrook voor een shot. Zodra video beschikbaar is, schat de editor ontbrekende shotgrenzen automatisch op de achtergrond. Sleep op de tijdliniaal of het audiospoor om een eigen tijdvak te selecteren. Versleep de randen of gebruik de pijltjestoetsen om ze per frame bij te stellen.
- Beschrijf rechts je wijziging en kies **Aanpassen**. Via de paperclip kun je foto’s, video- of audiobronnen bij je prompt voegen. Voor een hele scène kun je een foto ook direct als scènebeeld instellen via het lagenicoon bij de bijlage.
- Opdrachten tijdens een productie komen achter de lopende taak. Elk fragment krijgt een eigen map onder `tasks/`. De editor speelt het resultaat direct in je concept af. Onder **Wijzigingsgeschiedenis** kun je de wijziging terugdraaien. **Render video** maakt een nieuwe volledige versie.
- Met **Wijzig met prompt** kies je de montage of een eerdere versie als uitgangspunt. Beschrijf de wijzigingen en kies **Variant renderen**. Controleer het resultaat onder **Versies**. Met **Kies definitief** bepaal je welke versie op de postkaart opent.
- Controleer de nieuwe mix, overgangen en eventuele AI-nabewerking in de gerenderde MP4. De montage toont voor een ongewijzigde vrije productie de gerenderde video. Na wijzigingen zie je de bewerkbare basis met de al beschikbare audio. Controleer voor publicatie de gebruiksrechten en naamsvermelding van het materiaal.

### Hergebruik en planning

Een **blueprint** bewaart de opbouw, timing en stijl voor volgende posts. Ontwerp hem zelf, laat Codex een voorstel maken of gebruik een montage als basis. Via **Aanpassen met AI** kun je ook een bestaande blueprint wijzigen. Elke post krijgt een eigen kopie.

**Posttypes** groeperen posts en blueprints binnen één project. Verwijder je een posttype, dan blijven de gekoppelde items beschikbaar onder **Zonder posttype**. In **Planner** bepaal je het weekritme en de uitzonderingen per datum. Nieuwe posts beginnen als **Concept**. Je markeert ze zelf als **Ingepland** of **Geplaatst**.

### Wachtrij en logboeken

Elk project verwerkt één opdracht tegelijk. In **Wachtrij** wissel je tussen **Dit project** en **Alle projecten**. Het logboek toont de nieuwste actie bovenaan en blijft beschikbaar na afloop. Tijdens de productie kun je het opgeslagen storyboard al lezen. Na een fout kun je vanuit dat storyboard hervatten.

**Verbruik** en `debug/index.html` tonen de stappen, prompts, antwoorden en gemeten tokens. `debug/usage.json` bevat ook de geschatte kosten tegen de ingestelde API-tarieven. De schatting dient alleen ter vergelijking. Een nieuwe render kan Codex gebruiken voor bijvoorbeeld muziek zoeken of vrije AI-productie.

## Bestanden en back-ups

Elk project heeft een eigen map onder `projects/<projectnaam>/`.

| Pad | Inhoud |
| --- | --- |
| `project.json` en `project.sqlite3` | Projectidentiteit, posttypes, blueprints, planning, posts en wachtrij |
| `branding/` en `assets/` | Merkmateriaal en projectbestanden, waaronder muziek in `assets/audio/` |
| `blueprints/designs/` | Opdrachten en logboeken van AI-ontwerpen |
| `posts/<post-id>/` | Instellingen, storyboard, montage, media, spraakopnames, exports en logboeken |
| `posts/<post-id>/renders/<versie>/` | Afzonderlijke renderversie met eigen uitvoer en eventueel `finishing/` |
| `trash/<post-id>/` | Verwijderde post, zeven dagen terug te zetten via de prullenbak |

Verwijder een post met de rechtermuisknop of het menu **⋯**. Ook de wachtrijregels en bijbehorende logregels verdwijnen. Terugzetten herstelt de post zonder wachtrijgeschiedenis.

Laat voor een back-up opdrachten afronden en stop de server en eventuele CLI-processen. Kopieer de volledige projectmap, inclusief eventuele SQLite-bestanden met `-wal` en `-shm`, naar een locatie buiten `projects/`. Plaats bij herstel één kopie per project-ID terug. Logboeken kunnen prompts en lokale paden bevatten. De gedeelde stemmodellen staan apart in `models/`.

## PowerShell

```powershell
$project = Read-Host "Projectnaam of UUID"
$prompt = Read-Host "Beschrijf je video"
.\.venv\Scripts\python.exe main.py $prompt --project $project
```

De CLI draait direct in de terminal. Kies één van `--project`, `--output` voor een nieuwe losse map of `--resume` voor een bestaande productie. Zonder deze opties wordt het eerste project gebruikt. Met `--duration` geef je de duur in seconden op. `--mode auto` is standaard. Met `--music .\muziek.wav` gebruik je een eigen audiobestand. Zie `main.py --help` voor alle opties.

```powershell
$map = Read-Host "Pad naar de postmap of losse uitvoermap"
.\.venv\Scripts\python.exe main.py --resume $map
```

Hervatten kan nog AI-opdrachten uitvoeren. Laat Studio en de CLI niet tegelijk aan dezelfde post werken.

## Installatie op Windows

Zorg dat FFmpeg en FFprobe in `PATH` staan en meld je met ChatGPT aan bij Codex. Maak in de installatiemap de Python-omgeving aan.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Voor lokale spraak staan de modelbestanden in `models/piper/`, `models/voxcpm2/` en `models/chatterbox/`. Met `.\.venv\Scripts\python.exe -m instarocket.voice` haal je ontbrekende Piper-bestanden op. VoxCPM2 gebruikt de lokale GGUF-bestanden, referentieopnames en `bin/llama-tts.exe`. Chatterbox gebruikt een eigen Python-omgeving. Met de modelbestanden op hun plek kun je deze omgeving aanmaken en ontbrekende stemvoorbeelden genereren.

```powershell
py -3.12 -m venv .\models\chatterbox\.venv
.\models\chatterbox\.venv\Scripts\python.exe -m pip install --no-deps -r instarocket\voice\requirements-chatterbox.txt
.\.venv\Scripts\python.exe -m instarocket.voice --demos
```
