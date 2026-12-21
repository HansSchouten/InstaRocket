# InstaRocket

InstaRocket maakt een MP4 met beelden, grafische scènes, titels, muziek, optionele voice-over en een publicatietekst. Je kiest een onderwerp in het dashboard of in PowerShell. Bij vrije opbouw is de standaardduur 30 seconden. De speelduur van een blueprint of montage is de som van de scèneduren. Je publiceert de video zelf.

## Studio openen

Dubbelklik op **Start InstaRocket.bat** en laat het venster open. De lokale [Streamlit-editor](http://127.0.0.1:8501/) opent in de browser. Je kunt ook vanuit de installatiemap starten met `.\.venv\Scripts\python.exe -m streamlit run app.py`. Stop de server met Ctrl+C in het terminalvenster.

## Projecten en posttypes

Na F5 opent **Alle posts** van het laatst gekozen project in deze browser. Klik op het raketje of **InstaRocket** om terug te gaan naar **Alle posts**. Studio slaat openstaande montagewijzigingen eerst op.

Bij de eerste start maakt Studio **Mijn project** aan. Klik linksboven op de projectnaam om van project te wisselen, een nieuw project aan te maken of het huidige project te hernoemen. Elk project heeft een eigen map, database, planner en wachtrij.

- Kies **Nieuw posttype** in de zijbalk om een reeks posts te groeperen.
- Klik op een posttype om de posts of blueprints te filteren. Met de instellingen naast de titel kies je de standaardblueprint en het formaat, de duur, de beeldbron en de stem voor vrije opbouw.
- **Nieuwe post** neemt het gekozen posttype over. Vanuit **Alle posts** kiest Studio het eerste posttype op de planning van vandaag, of het eerste van het project als er vandaag niets gepland is. Je kunt die keuze aanpassen. **Idee opslaan** bewaart je prompt zonder modelaanroep. **Variant maken** begint met een kopie en geeft de nieuwe post een eigen status, montage en versies.

Elke post begint als **Concept**. Klik op de status op de postkaart of bij **Publicatie** om de post als **Ingepland** of **Geplaatst** te markeren, eventueel met een lokale datum en tijd. Hier kun je ook de post hernoemen of naar een ander posttype in hetzelfde project verplaatsen. Je publiceert zelf en wijzigt de publicatiestatus handmatig.

## Projectbestanden en back-ups

Elk project staat in `projects/<projectnaam>/`. De mapnaam is de zichtbare naam. De vaste UUID in `project.json` blijft bij hernoemen gelijk. Hieronder staan de paden vanaf de projectmap.

| Pad | Inhoud |
| --- | --- |
| `project.json` | Project-ID in `id` en aanmaaktijd in UTC in `created`. |
| `project.sqlite3` | Posttypes, blueprints, kalender, posts, status, wachtrij en geschiedenis. |
| `branding/` | Eigen merkmateriaal zoals logo’s. |
| `assets/images/`, `assets/videos/`, `assets/audio/`, `assets/fonts/` | Ruimte voor herbruikbaar materiaal van dit project. Bestanden hier neerzetten voegt ze niet automatisch toe aan een montage. |
| `blueprints/designs/` | Logboeken van AI-ontwerpen en voorgestelde blueprintwijzigingen. Opgeslagen blueprints staan in de database. |
| `posts/<post-id>/` | De productie van één post. De `project.json` **in deze submap** bevat de productie-instellingen. Hier staan ook `storyboard.json`, de bewerkbare montage in `draft.json`, de eerste MP4, de publicatietekst en `debug/`. |
| `posts/<post-id>/assets/` | Gedownloade, gemaakte en toegevoegde beelden van de post. |
| `posts/<post-id>/music/`, `posts/<post-id>/voiceovers/` | Kopie van eigen muziek en lokale spraakopnames voor de versies van deze post. |
| `posts/<post-id>/tasks/`, `posts/<post-id>/renders/<versie>/` | Losse bewerkingen en afzonderlijke renderversies. |
| `trash/<post-id>/` | Tijdelijk bewaarde bestanden van een verwijderde post. |

**Een project kopiëren of verhuizen**

1. Laat de lopende opdrachten afronden. Stop de Streamlit-server en alle opdrachten van `main.py`. Alleen het browsertabblad sluiten laat de server draaien.
2. Kopieer de **volledige projectmap** naar de back-uplocatie. SQLite gebruikt write-ahead logging (WAL). Recente wijzigingen kunnen nog in `project.sqlite3-wal` staan. Neem alle bestanden mee, ook eventuele `-wal`- en `-shm`-bestanden. Vermijd een handmatige kopie terwijl de database in gebruik is.
3. Bewaar reservekopieën buiten `projects/`. Plaats bij herstel één volledige kopie onder `projects/` en start Studio opnieuw. Twee kopieën met dezelfde UUID in `projects/` geven een fout, ook als je de mapnaam verandert.

De logboeken bevatten prompts en antwoorden. Houd daar rekening mee wanneer je een project overdraagt. Bij verhuizing naar een andere computer zijn ook een werkende installatie en de gewenste lokale stemmodellen nodig.

## Posts verwijderen en terugzetten

Klik met rechts op een postkaart of gebruik **⋯ → Verwijderen**. In een geopend idee, storyboard of de postinstellingen staat **Verwijderen** onderaan. In de montage vind je de optie onder **⋯** rechtsboven en bij **Publicatie**. Vanuit de videovoorvertoning kies je **Post verwijderen**. Bevestig de naam van de post in het venster. Een lopende taak moet eerst klaar zijn.

De post verdwijnt uit **Posts** en de **Planner**. Studio annuleert wachtende taken en verwijdert alle wachtrijregels van de post, ook geslaagde en mislukte taken. Gebruik meteen **Ongedaan maken** of ga binnen zeven dagen naar **Posts → Prullenbak → Terugzetten**. De prullenbak verschijnt zodra er een verwijderde post in het actieve project staat. Je ziet per post tot wanneer herstel mogelijk is. Bij herstel komen de opgeslagen montage, versies, status en planning terug. De wachtrijgeschiedenis blijft verwijderd.

Na **7 × 24 uur** wist Studio de post uit de database en de bijbehorende map in `trash/`, inclusief alle opnames en renders. De lokale server regelt dit ook als het tabblad gesloten is. Staat de server uit, dan ruimt Studio verlopen posts op zodra je de app weer opent. Blueprints, andere posts en berichten die je al op sociale media hebt geplaatst blijven bestaan.

## Planner

Open **Planner** in het hoofdmenu van het actieve project. Stel rechts onder **Weekritme** in welke posttypes elke week terugkomen. Je kunt meerdere posttypes aan één weekdag koppelen of één posttype op meerdere dagen gebruiken. De kalender toont deze als open plekken. Een post met de juiste datum en het bijbehorende posttype vult zo’n plek vanzelf.

- Kies **Maand** voor het overzicht. Klik op een weeknummer of kies **Week** om alle posts van die week te bekijken. Met de pijlen, **Vandaag** en **Ga naar datum** wissel je van periode.
- Klik op een datum en kies **Dag aanpassen** om voor die dag een ander posttype te gebruiken. Vink alle posttypes uit om die dag over te slaan. Voeg eventueel een notitie toe en kies **Alleen deze dag opslaan**. Met **Weekritme herstellen** verwijder je de uitzondering en de notitie. Bestaande posts blijven in beide gevallen staan.
- Klik op een open plek om een post te maken met die datum en dat posttype. Met het plusje bij de datum kun je ook op een vrije dag een post toevoegen. **Concept kiezen** koppelt een bestaand concept zonder datum aan deze dag.
- Een concept met een **Plandatum** blijft een concept. Bij een overstap naar **Ingepland** of **Geplaatst** kun je de voorgestelde datum en tijd aanpassen. De kalender gebruikt dan de publicatiedatum. Het wijzigen van de planning start geen render en verbruikt geen tokens.

## Een render wijzigen zonder de editor te openen

1. Klik op de postkaart op **Wijzig met prompt**. Kies het origineel of een specifieke versie. Vanuit de editor kun je ook de huidige montage als basis nemen.
2. Beschrijf welke scènes je wilt wijzigen en wat je wilt aanpassen. Klik op **Variant renderen**. De postprompt, blueprintinstructies en wijzigingen via tekst ondersteunen maximaal 32.000 tekens per instructie.
3. De nieuwe variant verschijnt in **Versies**. Klik daar op een versie om te kijken of wissel in de videospeler. **Kies definitief** bepaalt welke MP4 vanaf de postkaart opent. Je kunt later een andere keuze maken. Een nieuwe render verandert deze keuze en de publicatiestatus niet.
4. Met **Laden in montage** maak je in de editor een bewerkbare kopie van een eerdere versie. De oorspronkelijke render blijft beschikbaar. Per scène kun je onder meer het beeld, de uitsnede, camerabeweging, timing en spreektekst wijzigen.

De wachtrij toont opdrachten en eventuele foutmeldingen. De versielijst bevat alleen voltooide video's. Een herhaalde, gelijke wijziging met dezelfde basis hergebruikt de bewaarde opdracht. Studio verwijdert geen eerdere versies automatisch.

## Wachtrij per project en totaaloverzicht

1. Kies **Nieuwe post**, vul je prompt in en klik op **Post in wachtrij**. Codex maakt het storyboard, de beelden en teksten volgens je instellingen. Studio verzorgt de eventuele voice-over en de MP4. Wil je eerst de beelden controleren, kies dan **Alleen storyboard** en open de post wanneer die taak klaar is.
2. Voeg meer posts toe en wissel gerust van project. Elk project heeft één worker die de opdrachten in volgorde van binnenkomst afhandelt. Binnen één project draait steeds één opdracht. Verschillende projecten kunnen tegelijk werken. Na een fout gaat de worker door met de volgende opdracht.
3. Open **Wachtrij** en kies **Dit project** of **Alle projecten**. Klik op **Bezig**, **In wachtrij**, **Geslaagd** of **Mislukt** om te filteren. Bij een fout zie je de reden. Open de post via de pijl om de prompt te corrigeren of de productie vanuit het bewaarde storyboard te hervatten. Bij een geslaagde montage open je via het montagesymbool de editor en vervolgens **Versies**.

Laat de lokale Streamlit-server draaien. Het tabblad mag dicht. Studio bewaart de opdrachten en hun geschiedenis in de `project.sqlite3` van elk project. **Alle projecten** combineert deze wachtrijen in één overzicht. Bij een herstart gaan wachtende opdrachten verder. Een afgebroken opdracht krijgt de status **Mislukt** om dubbele AI-kosten te voorkomen. Controleer eerst wat al klaar is voordat je de opdracht hervat.

## Blueprints en videoformaten

Een **blueprint** is de herbruikbare opbouw van een reeks. Een **storyboard** is de invulling van die opbouw voor één concrete post. Elke post heeft een eigen prompt en een eigen kopie van de gekozen blueprint.

1. Kies **Blueprints → Ontwerpen met AI**, selecteer een posttype en beschrijf je reeks. Codex maakt één voorstel met de scènes, timing, beeld- en tekstregie, stem, muziek en publicatie-instructies. Je kunt ook **Zelf maken** of **Vanuit montage** kiezen.
2. Kies bij **Algemeen** de naam, het beeldformaat, de muziek en de stem. Schrijf hier de stijl, vertelwijze en instructies voor de caption en hashtags.
3. Voeg scènes toe met **Scène toevoegen**. Sleep ze naar de juiste plek of gebruik de pijlen. Je kunt een scène dupliceren of verwijderen. De tijdvakken en de totale speelduur worden meteen bijgewerkt.
4. Kies per scène de lay-out, achtergrond, camerabeweging en inkomende overgang. Met **Grafisch · zonder media** kun je direct met kleur, tekst en grafische elementen werken. Eén kleur geeft een effen achtergrond, meerdere kleuren een verloop. Voor deze scènes zoekt of genereert InstaRocket geen foto.
5. Kies voor schermtekst en voice-over afzonderlijk **AI-instructie**, **Vaste tekst** of **Uit**. Vaste tekst komt letterlijk in het storyboard. Een voice-over klinkt alleen als je bij **Algemeen** een stem hebt gekozen.
6. Kies **Blueprint opslaan** of **Opslaan en post maken**. Geef de nieuwe post een onderwerp en kies **Alleen storyboard** om de concrete teksten en beeldopdrachten te bekijken. Een volgende post start je met **Gebruik blueprint**.

Met **Aanpassen met AI** geef je in de editor aan wat je wilt veranderen. Codex werkt met de versie die je voor je hebt, inclusief je onopgeslagen wijzigingen. Je kiest per veld wat je overneemt. Toevoegen, verwijderen en verplaatsen van scènes beoordeel je samen. Je kunt het voorstel direct na het toepassen terugdraaien.

AI-ontwerpen lopen via de gewone wachtrij. Het voorstel opent in de editor zodra het klaar is. Sluit je het venster, dan kun je het oorspronkelijke voorstel via het lagenicoon in **Wachtrij** opnieuw openen. Pas bij opslaan komt de blueprint in je overzicht. De prompt, het antwoord en het tokenverbruik staan in `blueprints/designs/<tijdstip>/debug/` in de projectmap.

| Keuze | Afmetingen |
| --- | --- |
| Instagram Reel | 1080 × 1920 (9:16) |
| Facebook-feed | 1080 × 1350 (4:5) |
| Vierkant | 1080 × 1080 (1:1) |
| YouTube-advertentie | 1920 × 1080 (16:9) |
| Eigen afmetingen | Even pixelwaarden van 360 t/m 2160, maximaal 4,2 megapixels en een verhouding van 1:2 tot 2:1 |

De tijdlijn telt 30 frames per seconde. De duur van een scène wordt afgerond op een heel frame, met een minimum van 9 frames (0,3 seconde). Overgangen veranderen de totale speelduur niet.

## Voice-over

Bij een nieuwe post schrijft Codex bij een ingeschakelde stem de spreektekst tegelijk met de andere teksten. Kies **Geen voice-over** voor alleen muziek. Voor een bestaande post kies je **Voice-over → Spreektekst met AI**. De extra regie is optioneel. Je kunt ook zelf tekst invullen. Dezelfde opdracht hergebruikt de eerdere tekst, tenzij je een nieuwe versie aanvraagt.

Beluister de stem of afzonderlijke zinnen, pas ze aan en klik op **Render Reel**. Lege velden blijven stil. De muziek wordt tijdelijk zachter en een iets te lange zin wordt versneld. Bij een te lange tekst geeft Studio aan welke zin je moet inkorten. Als de eerste productie daar stopt, kies je **Hervatten** om de zin te verbeteren. De gemonteerde mix is beschikbaar bij **Versies**. Bij nog niet gerenderde wijzigingen kan de montagespeler een eerdere audiomix laten horen.

Klik op de huidige stem om de stemkiezer te openen bij een posttype, een vrije post, een blueprint of de montage. Je kunt tussen Chatterbox, VoxCPM2 en Piper wisselen. VoxCPM2 stelt Oliver voor en Piper stelt Lessac voor, tenzij je al een stem van dat model hebt gekozen. Beluister de stemmen met de afspeelknop. De Nederlandse en Vlaamse stemmen zeggen *Hallo daar, hoe kan ik helpen?* en de Engelse stemmen *Hi there, how can I help?* Klik op een stem en dan op **Toepassen**. Pas daarna verandert je keuze.

**Gemaakt in** geeft de gemeten tijd voor één keer tekst naar spraak omzetten op deze computer. Het laden van het model, het schrijven van bestanden en de MP3-conversie vallen erbuiten. Piper meet de synthese van de audiofragmenten, Chatterbox de aanroep van `generate` en VoxCPM2 de interne tijd voor invoerverwerking, generatie en vocoder. Spreektempo, pauzes, lengte van de audio en systeembelasting beïnvloeden de tijd.

| Model | Stemmen op deze installatie | Lokale bestanden |
|---|---|---|
| [Piper](https://pypi.org/project/piper-tts/) | [Cori](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_GB/cori/high/MODEL_CARD), Lessac, [Pim](https://huggingface.co/rhasspy/piper-voices/blob/main/nl/nl_NL/pim/medium/MODEL_CARD) en [Nathalie](https://huggingface.co/rhasspy/piper-voices/blob/main/nl/nl_BE/nathalie/medium/MODEL_CARD) | `models/piper/`. De opdracht `.\.venv\Scripts\python.exe -m instarocket.voice` haalt ontbrekende Piper-bestanden op. |
| VoxCPM2 | 8 Engelse en 4 Nederlandse stemprofielen | `models/voxcpm2/` met `bin/llama-tts.exe`, de bijbehorende DLL's, `VoxCPM2-Q8_0.gguf`, `mmproj-VoxCPM2-BF16.gguf` en de referentieopnames in `voices/`. |
| Chatterbox | Engelse standaardstem | `models/chatterbox/` met `conds.pt`, `tokenizer.json`, `ve.safetensors`, `t3_cfg.safetensors` en `s3gen.safetensors`. De aparte CPU-omgeving laadt het model één keer voor de ontbrekende zinnen van een post. |

Elk stemmodel bewaart de ingebouwde stemvoorbeelden en gemeten aanmaaktijden in zijn eigen map `models/<model>/demos/`. Studio speelt ze direct af. Je eigen zinnen worden per stem en tekst opgeslagen in `posts/<post-id>/voiceovers/` van het actieve project. Een nieuwe versie van dezelfde post hergebruikt de ongewijzigde zinnen. Lokale spraaksynthese en afspelen gebruiken geen API-sleutel of tokens.

De Chatterbox-omgeving is afzonderlijk geïnstalleerd voor Windows met Python 3.12. De geteste versies van enkele CPU-pakketten wijken af van de pakketvereisten van Chatterbox. De installatie gebruikt daarom de volledige vastgelegde lijst zonder extra afhankelijkheden. Bij een nieuwe installatie met de lokale modelbestanden kun je de omgeving en ontbrekende voorbeelden als volgt opbouwen.

```powershell
py -3.12 -m venv .venv-chatterbox
.\.venv-chatterbox\Scripts\python.exe -m pip install --no-deps -r instarocket\voice\requirements-chatterbox.txt
.\.venv\Scripts\python.exe -m instarocket.voice --demos
```

Gebruik `--refresh` in plaats van `--demos` voor een nieuwe opname en tijdmeting. Voeg bijvoorbeeld `--voice en_voxcpm2-sophie` toe om alleen Sophie te meten.

## Montage en export

1. Kies **Alleen storyboard** en open het storyboard op de postkaart zodra het klaar is. In **Hybrid** zoekt InstaRocket webfoto's en genereert Codex beelden. Pas eventueel de zoektermen, beeldprompts en het aantal extra AI-beelden aan. **Post in wachtrij** start de productie zodra Studio aan de beurt is met deze post. Bij hervatten blijft je limiet voor extra AI-beelden behouden. Een limiet van 0 schakelt vervanging van ontbrekende webfoto's door AI uit. Al gemaakte beelden kun je na afloop in de montage veranderen.
2. Selecteer een scène in de lijst of op de tijdlijn. Pas beeld, tekst, uitsnede, camerabeweging of duur aan. Deze wijzigingen gelden alleen voor de geselecteerde scène. De totale speelduur verandert mee met de scèneduur. Sleep scènes om de volgorde te veranderen. Wacht op **Opgeslagen** voordat je het tabblad sluit.
3. Kies **Alle beelden** voor bestaande foto's, **Zoeken** voor nieuwe webfoto's of **AI-beeld** voor een nieuwe afbeelding via je lokale Codex-login. Uploaden is optioneel. **Tekst met AI** herschrijft alleen de geselecteerde scène. Gegenereerde foto's blijven in de bibliotheek, ook als je intussen de pagina sluit. Bij dezelfde beeldprompt of zoekopdracht voor dezelfde scène hergebruikt de editor het resultaat, tenzij je expliciet een nieuwe variant aanvraagt.
4. Bewerk in **Publicatie** je caption en hashtags. De credits volgen de geselecteerde beelden. Controleer voor plaatsing de bron en licentie van nieuwe webfoto's. De speler in de editor geeft een snel voorbeeld. Controleer de precieze overgang en tekstweergave in de uiteindelijke MP4.
5. Kies **Render Reel** en bekijk de MP4 via **Versies**. Het publicatiepakket bevat de MP4, een omslag en `post.txt`. Als er niets veranderd is, hergebruikt Studio de bestaande versie.

Het openen van een project, handmatig bewerken, zoeken in fotobanken en lokaal renderen kosten **0 Codex-tokens**. Alleen expliciete AI-opdrachten en de productie van een nieuwe Reel gebruiken Codex. **Verbruik** toont prompts, antwoorden, tokens en geschatte API-kosten per stap en in totaal. De schatting is geen afrekening van je abonnement.

## Een video maken vanuit PowerShell

Open PowerShell in de installatiemap. Met de onderstaande opdracht maak je een post in het gekozen project. Voer de mapnaam of UUID in. Zonder `--project` gebruikt InstaRocket het eerst aangemaakte project.

```powershell
$project = Read-Host "Projectnaam of UUID"
$prompt = Read-Host "Beschrijf je video"
.\.venv\Scripts\python.exe main.py $prompt --project $project
```

De opdracht draait direct in deze terminal en registreert de post in Studio. De eerste regel toont het pad naar `projects/<projectnaam>/posts/<post-id>/`. Open na afloop `reel.mp4` en gebruik `post.txt` voor de volledige tekst inclusief hashtags en credits. `cover.jpg` is de omslag.

| Instelling | Werking |
| --- | --- |
| `--project "Mijn project"` | Kies een bestaand project op naam of UUID. |
| `--duration 30` | Duur in positieve hele seconden. |
| `--mode hybrid` | Codex kiest per scène de passende bron en bepaalt de volgorde en timing op basis van de prompt. |
| `--mode web` | Zoek de beelden in fotobanken. Grafische scènes hebben geen foto nodig. |
| `--mode ai` | Genereer de beelden met Codex. Grafische scènes hebben geen beeldgeneratie nodig. |
| `--max-extra-ai 2` | Maximaal twee extra AI-foto's per hybride productie als webbeelden ontbreken. Gebruik 0 om dit uit te zetten. |
| `--music .\muziek.wav` | Kopieer dit audiobestand naar de postmap. Zonder dit argument bepaalt het storyboard de muziek of stilte. |
| `--output .\mijn-video` | Schrijf naar een nieuwe, zelfstandige map buiten Studio. Kies één van `--project`, `--output` of `--resume`. |
| `--model gpt-6.3-astra` | Standaardmodel. Andere geprijsde modellen staan in `--help`. Beschikbaarheid en beeldgeneratie hangen van het account af. |

## Onderbreken, aanpassen en hervatten

```powershell
$map = Read-Host "Pad naar de postmap of losse uitvoermap"
.\.venv\Scripts\python.exe main.py --resume $map
```

Deze opdracht hergebruikt de productie in die map en rendert de video opnieuw. Een bestaande MP4 wordt pas vervangen na de controle. Bij ontbrekende stappen kan Codex nog worden aangeroepen. Geef de map met de productie-instellingen op. Gebruik bij een project dus `projects/<projectnaam>/posts/<post-id>/`. De CLI werkt dan ook de post in Studio bij. Hervat alleen eigen, vertrouwde producties. Start nooit twee processen tegelijk op dezelfde post.

- `storyboard.json` bevat het oorspronkelijke plan en de zoektermen. Bij ontbrekende foto's kun je de mislukte zoekopdracht en de alternatieve zoekterm aanpassen. Bronservices kunnen tijdelijk een pauze vragen. InstaRocket onthoudt die in `~/.cache/instarocket`. Indien gewenst verhoog je de totale grens voor vervangende AI-foto's met `--resume $map --max-extra-ai 4`.
- `debug/choices.jpg` geeft de opties per scène weer. In `edit.json` kun je de gekozen kolom (vanaf 1), uitsnede (percentages), titels, caption en hashtags wijzigen. `review.json` kan afzonderlijke subtitels en gecontroleerde brongegevens overschrijven.
- `montage.json` toont de werkelijke volgorde, timing, beeldbron en tekst per scène. `sources.json` en `credits.txt` vermelden de gekozen bronnen. `caption.txt` en `hashtags.txt` bevatten de losse tekstonderdelen.

## Foto's en controle

InstaRocket gebruikt [Wikimedia Commons](https://commons.wikimedia.org/), de [WordPress Photo Directory](https://wordpress.org/photos/license/) en [Openverse](https://openverse.org/). Het filter kiest materiaal met vermelde CC0- of CC BY-licentie. Het downloadt alleen van geselecteerde fotohosts. Codex ontvangt een contactblad en de titels van de foto's voor de selectie.

Controleer voor publicatie de originele bronpagina's, naamsvermelding en [licenties](https://creativecommons.org/licenses/by/4.0/). De gegevens van een zoekdienst kunnen verouderd zijn. Bewaar de vereiste credits bij de post. Kies eigen muziek waarvoor je de juiste rechten hebt.

## Debugging en prijsvergelijking

`debug/index.html` opent lokaal in je browser. Klap een stap open om de prompts en antwoorden te lezen. Zet het filter uit om ook de lokale stappen te bekijken. Het [Codex CLI-proces](https://learn.chatgpt.com/docs/non-interactive-mode) gebruikt de bestaande ChatGPT-login en een tijdelijke werkmap met alleen-lezenrechten voor de gegenereerde shellopdrachten. De CLI heeft internet nodig. Het gebruik telt mee voor je abonnement. Het programma leest geen inlogtokens uit en geeft geen OpenAI API-key door.

| Bestand | Inhoud |
| --- | --- |
| `debug/timeline.jsonl` | Tijdstempels in UTC, invoer, prompts, uitvoerschema's, zichtbare CLI-antwoorden, fotoselectie, fouten, gebruik en hervattingen. |
| `debug/usage.json` | Per stap de duur, status, invoer, cache, uitvoer en geschatte USD-kosten, plus de cumulatieve som. |
| `debug/pricing.json` | Kopie van de tarieventabel voor deze productie. Voor nieuwe producties kun je `instarocket/diagnostics/pricing.json` bijwerken. |
| `debug/ffprobe.json` | Duur, codecs, resolutie, aantal frames en bestandsgrootte na controle. |

De ruwe metingen komen uit `turn.completed.usage`. Het totaal is invoer plus uitvoer. Cachetokens zitten al in de invoer. Eventuele redeneertokens zitten in de uitvoer. Interne systeemprompts en verborgen redeneerstappen zijn geen onderdeel van het rapport. Ontbrekende metingen verschijnen als onbekend. Het rapport bevat lokale paden en promptteksten. Deel het bewust.

De rekenregel is `((input − cache) × invoertarief + cache × cachetarief + output × uitvoertarief) / 1.000.000`. Daar komen eventuele ingebouwde webzoekacties en de geschatte beelduitvoer bij. Zoekopdrachten bij fotobanken hebben geen OpenAI-zoektoeslag. Het rapport gebruikt [standaard API-tarieven](https://developers.openai.com/api/docs/pricing/) voor korte context, zonder aparte cachewrites, prijsopslagen of belastingen. De CLI geeft geen aparte beeldtokenmeting. Als vaste referentie gebruiken we [GPT Image 2, medium, 1024 × 1536](https://developers.openai.com/api/docs/guides/image-generation#calculating-costs) voor USD 0,041 per opgeslagen AI-foto. De werkelijke resolutie, kwaliteit en kosten kunnen verschillen. Deze vergelijking is geen factuur.

## Code-indeling

`app.py` start Studio en `main.py` voert een productie uit vanaf de opdrachtregel. De Python-code in `instarocket/` is per onderdeel gegroepeerd.

| Map | Verantwoordelijkheid |
| --- | --- |
| `studio/` | Projecten, kalender, blueprints, editor, versies en wachtrij |
| `generation/` | Codex, scèneplanning, fotobronnen en beeldselectie |
| `rendering/` | Videocompositie, geluid en FFmpeg |
| `voice/` | Lokale stemmen, spraaksynthese en audiomix |
| `diagnostics/` | Logboeken, rapportage en tarieven |

`instarocket/projects.py` beheert de projectmappen en SQLite-databases. `instarocket/storage.py` bevat de gedeelde bestandsfuncties. De browserinterface staat in `ui/`, met de kalender in `planner.js` en `planner.css`. De installatie deelt de stemmodellen in `models/` tussen alle projecten.

## Opnieuw installeren

Getest op Windows met Python 3.13.12, FFmpeg en FFprobe in PATH en de desktopversie van Codex. Op Windows zoekt InstaRocket ook de gebundelde CLI van de geïnstalleerde Codex-app. Meld je met ChatGPT aan in Codex.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

De renderer controleert ieder eindresultaat met FFprobe en laat FFmpeg het hele bestand decoderen. De standaarduitvoer is 1080 × 1920, 30 fps, H.264 en AAC-stereo.
