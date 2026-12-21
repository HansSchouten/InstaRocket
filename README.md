# InstaRocket

InstaRocket maakt een MP4 met bewegende foto's, titels, muziek, optionele voice-over en een Nederlandse publicatietekst. Je kiest een onderwerp in het dashboard of in PowerShell. De standaardduur is 30 seconden. Het programma publiceert niets op Instagram.

## Studio openen

Dubbelklik op **Start InstaRocket.bat** en laat het venster open. De lokale [Streamlit-editor](http://127.0.0.1:8501/) opent in de browser. Je kunt ook vanuit de projectmap starten met `.\.venv\Scripts\python.exe -m streamlit run app.py`. Stop de server met Ctrl+C in het terminalvenster.

## Projecten en posttypes

Na F5 opent **Alle posts** van het laatst gekozen project in deze browser. Klik op het raketje of **InstaRocket** om terug te gaan naar **Alle posts** van het standaardproject. Studio slaat openstaande montagewijzigingen eerst op.

Klik linksboven op de projectnaam om te wisselen tussen **FalcoTravel**, **FaunaMap** en **LandRivals**. In hetzelfde menu vind je **Project hernoemen** en **Nieuw project**. Elk project heeft een eigen lijst met posttypes, posts en blueprints.

- Kies **Nieuw posttype** in de zijbalk voor een terugkerend onderwerp, bijvoorbeeld **Vogelreizen**.
- Klik op een posttype om de posts of blueprints te filteren. Met de instellingen naast de titel kies je de standaardblueprint en het formaat, de duur, de beeldbron en de stem voor vrije opbouw. Als je hier een ander project kiest, verhuizen het hele posttype, de bijbehorende posts en blueprints samen zodra je opslaat. Wacht hiermee tot alle taken van dat posttype klaar zijn.
- **Nieuwe post** neemt het gekozen posttype over. Vanuit **Alle posts** kiest Studio het eerste posttype op de planning van vandaag, of het eerste van het project als er vandaag niets gepland is. Je kunt die keuze aanpassen. **Idee opslaan** bewaart je prompt zonder modelaanroep. **Variant maken** begint met een kopie en geeft de nieuwe post een eigen status, montage en versies.

Elke post begint als **Concept**. Klik op de status op de postkaart of bij **Publicatie** om de post als **Ingepland** of **Geplaatst** te markeren, eventueel met een lokale datum en tijd. Hier kun je ook de post hernoemen of naar een ander posttype in hetzelfde project verplaatsen. Je publiceert zelf en wijzigt de publicatiestatus handmatig.

## Posts verwijderen en terugzetten

Klik met rechts op een postkaart of gebruik **⋯ → Verwijderen**. In een geopend idee, storyboard of de postinstellingen staat **Verwijderen** onderaan. In de montage vind je de optie onder **⋯** rechtsboven en bij **Publicatie**. Vanuit de videovoorvertoning kies je **Post verwijderen**. Bevestig de naam van de post in het venster. Een lopende taak moet eerst klaar zijn.

De post verdwijnt uit **Posts** en de **Planner**. Studio annuleert wachtende taken en verwijdert alle wachtrijregels van de post, ook geslaagde en mislukte taken. Gebruik meteen **Ongedaan maken** of ga binnen zeven dagen naar **Posts → Prullenbak → Terugzetten**. De prullenbak verschijnt zodra er een verwijderde post in het actieve project staat. Je ziet per post tot wanneer herstel mogelijk is. Bij herstel komen de opgeslagen montage, versies, status en planning terug. De wachtrijgeschiedenis blijft verwijderd.

Na **7 × 24 uur** verwijdert Studio de post met de bijbehorende productie- en montagemappen, inclusief alle renders. De lokale server regelt dit ook als het tabblad gesloten is. Staat de server uit, dan ruimt Studio verlopen posts op zodra je de app weer opent. Blueprints, andere posts en berichten die je al op sociale media hebt geplaatst blijven bestaan.

## Planner

Open **Planner** in het hoofdmenu van het actieve project. Stel rechts onder **Weekritme** in welke posttypes elke week terugkomen. Je kunt meerdere posttypes aan één weekdag koppelen of één posttype op meerdere dagen gebruiken. De kalender toont deze als open plekken. Een post met de juiste datum en het bijbehorende posttype vult zo’n plek vanzelf.

- Kies **Maand** voor het overzicht. Klik op een weeknummer of kies **Week** om alle posts van die week te bekijken. Met de pijlen, **Vandaag** en **Ga naar datum** wissel je van periode.
- Klik op een datum en kies **Dag aanpassen** om bijvoorbeeld op eerste kerstdag een ander posttype te gebruiken. Vink alle posttypes uit om die dag over te slaan. Voeg eventueel een notitie toe en kies **Alleen deze dag opslaan**. Met **Weekritme herstellen** verwijder je de uitzondering en de notitie. Bestaande posts blijven in beide gevallen staan.
- Klik op een open plek om een post te maken met die datum en dat posttype. Met het plusje bij de datum kun je ook op een vrije dag een post toevoegen. **Concept kiezen** koppelt een bestaand concept zonder datum aan deze dag.
- Een concept met een **Plandatum** blijft een concept. Bij een overstap naar **Ingepland** of **Geplaatst** kun je de voorgestelde datum en tijd aanpassen. De kalender gebruikt dan de publicatiedatum. Het wijzigen van de planning start geen render en verbruikt geen tokens.

## De drie FaunaMap-series

Kies **FaunaMap** linksboven. De drie posttypes hebben ieder een eigen, bewerkbare blueprint. De vooringevulde weekdagen zijn een voorstel. Onder **Blueprints → Bewerken** verander je onder meer de stijl, scènerollen, het beeldformaat en de duur. De volgende nieuwe posts nemen die instellingen over. De specialisatie blijft aan de blueprint gekoppeld. Bij **Vrije opbouw** krijg je de gewone editor.

| Serie | Startinstellingen | Voorbeeldprompt |
| --- | --- | --- |
| Country in the Spotlight | Dinsdag, 30 s. Een bestemming, drie vogels met hun kijkplek en tip, daarna FaunaMap. | Vogelen in Portugal. Kies drie heel verschillende habitats, met een tip voor het vroege voorjaar per plek. |
| Guess the Bird | Donderdag, 24 s. Quizvraag, aflopende klok, onthulling en uitnodiging. | IJsvogel. Geef één subtiele hint over hoe hij jaagt. |
| Photo of the Week | Zondag, 12 s. Eén communityfoto, een detail en de naam van de fotograaf. Standaard stil. | Week 51 van 2026. Geef voorrang aan een expressieve houding en een rustige achtergrond. |

Schrijf je opdracht gerust in het Nederlands. De drie series gebruiken standaard Engelse tekst en captions. Bij een nieuwe installatie gebruiken de quiz en het landenportret de lokale Engelse Piper-stem Lessac. Bestaande blueprints behouden hun stem. De vaste blueprintfuncties zorgen voor de beeldopbouw. In de quiz blijven de eerste twee scènes geheel vrij van vogelfoto’s. Als er geen geschikte opname is, geeft de quiz een aanwijzing zonder vogelgeluid. Een landschapsfoto op de aangegeven locatie kan in een landenportret een ontbrekend soortbeeld opvangen.

De fotoselectie gebruikt beschikbare beelden, soortnamen en audio uit de naastgelegen map `../InstaPipeline`, plus online bronnen voor natuurbeelden. Stel desgewenst `INSTAROCKET_FAUNA_ROOT` in op een ander pad. Studio voert geen scripts uit de oude applicatie uit. Voor de weekfoto leest Studio de bestaande `TOP_OBSERVATIONS_URL` uit de omgeving of de lokale configuratie van InstaPipeline en kan het terugvallen op gearchiveerde waarnemingen uit de gevraagde periode. Zonder weeknummer of prompt gebruikt Studio de laatste zeven dagen. Als er geen passende waarneming is, kun je een andere week kiezen. Er wordt geen communityfoto verzonnen. Vraag de maker toestemming vóór publicatie. Controleer altijd soort, bronvermelding en toepasselijke licenties.

## Een render wijzigen zonder de editor te openen

1. Klik op de postkaart op **Wijzig met prompt**. Kies het origineel of een specifieke versie. Vanuit de editor kun je ook de huidige montage als basis nemen.
2. Beschrijf concreet wat je anders wilt, bijvoorbeeld *Schuif de uitsnede in scène 2 iets naar rechts om de hele snavel te laten zien. Houd de overige scènes, de stem en de caption gelijk.* Klik op **Variant renderen**. De postprompt, blueprintinstructies en wijzigingen via tekst ondersteunen maximaal 32.000 tekens per instructie.
3. De nieuwe variant verschijnt in **Versies**. Klik daar op een versie om te kijken of wissel in de videospeler. **Kies definitief** bepaalt welke MP4 vanaf de postkaart opent. Je kunt later een andere keuze maken. Een nieuwe render verandert deze keuze en de publicatiestatus niet.
4. Met **Laden in montage** maak je in de editor een bewerkbare kopie van een eerdere versie. De oorspronkelijke render blijft beschikbaar. Tekstaanpassingen kunnen ook timing binnen de bestaande duur, uitsnede, camerabeweging of spreektekst betreffen. Voor de FaunaMap-series werkt een fotowissel vanuit de passende beelden van die post. De winnende communityfoto blijft bij haar maker. Begin een nieuwe post voor een ander onderwerp of een andere winnaar.

De wachtrij toont opdrachten en eventuele foutmeldingen. De versielijst bevat alleen voltooide video's. Een herhaalde, gelijke wijziging met dezelfde basis hergebruikt de bewaarde opdracht. Studio verwijdert geen eerdere versies automatisch.

## Eén wachtrij voor alle projecten

1. Kies **Nieuwe post**, vul je prompt in en klik op **Post in wachtrij**. Codex maakt het storyboard, de beelden en teksten volgens je instellingen. Studio verzorgt de eventuele voice-over en de MP4. Wil je eerst de beelden controleren, kies dan **Alleen storyboard** en open de post wanneer die taak klaar is.
2. Voeg meer posts toe en wissel gerust van project. Ook aangepaste montages via **Render Reel** en losse AI-opdrachten komen in dezelfde rij. Studio verwerkt één opdracht tegelijk, in volgorde van binnenkomst. Een fout houdt de volgende post niet tegen.
3. Open **Wachtrij** en kies **Dit project** of **Alle projecten**. Klik op **Bezig**, **In wachtrij**, **Geslaagd** of **Mislukt** om te filteren. Bij een fout zie je de reden. Open de post via de pijl om de prompt te corrigeren of de productie vanuit het bewaarde storyboard te hervatten. Bij een geslaagde montage open je via het montagesymbool de editor en vervolgens **Versies**.

Laat de lokale Streamlit-server draaien. Het tabblad mag dicht. Studio bewaart de wachtrij en de geschiedenis in `output/studio/queue.sqlite3`. Als je de server stopt, hervat Studio de wachtende opdrachten zodra je de Studio weer opent. Een onderbroken taak krijgt **Mislukt** zodat een kostbare stap niet automatisch opnieuw wordt uitgevoerd. Controleer in dat geval eerst wat al klaar is.

## Blueprints en videoformaten

1. Open je beste montage en kies **Blueprint**. Gebruik de huidige montage, het origineel of een specifieke render als uitgangspunt. Kies het posttype en geef de blueprint een naam, een vaste stijl en een rol per scène. Beschrijf bijvoorbeeld «toon een kenmerkende lokale vogelsoort» in plaats van een vaste soortnaam.
2. Kies beeldformaat, richtduur en stem. De richtduur is ook de lengte van de gerenderde video. Studio bewaart de scènevolgorde, timing, camerabewegingen, beeldbronnen, kleuren per scène, tekststructuur en muzieksfeer. Codex krijgt de rollen en stijl mee voor nieuwe inhoud bij de nieuwe prompt. Kleuren en taalgebruik zijn creatieve aanwijzingen. Timing, uitsnedeformaat en beweging worden door de renderer vastgelegd.
3. Kies **Blueprints → Gebruik blueprint** of kies bij **Nieuwe post** een posttype en een bijbehorende blueprint. De eerste blueprint van een posttype wordt automatisch de standaard. Een blueprint heeft eigen instellingen die voorrang krijgen op de vrije opbouw. **Bewerken** past de blueprint aan voor nieuwe posts. Een eerder opgeslagen idee behoudt zijn eigen kopie. Maak een variant om de nieuwste instellingen te gebruiken.

Onder **FalcoTravel → Vogelreizen** staan twee voorbeeldideeën met **Vogelen op reis**. Ze gebruiken de opbouw van de Japan-montage met acht nieuwe scènerollen voor vogelfotografie. Open **Vogelen in Colombia**, pas de prompt aan en kies **Alleen storyboard** om het plan eerst te bekijken.

| Keuze | Afmetingen |
| --- | --- |
| Instagram Reel | 1080 × 1920 (9:16) |
| Facebook-feed | 1080 × 1350 (4:5) |
| Vierkant | 1080 × 1080 (1:1) |
| YouTube-advertentie | 1920 × 1080 (16:9) |
| Eigen afmetingen | Even pixelwaarden van 360 t/m 2160, maximaal 4,2 megapixels en een verhouding van 1:2 tot 2:1 |

Dit zijn startformaten. De duur ligt tussen 12 en 60 hele seconden. Studio verdeelt de tijd proportioneel over de scènes met minimaal twee seconden per scène. Acht scènes vragen dus ten minste 16 seconden.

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

Alle stemvoorbeelden staan in `output/studio/voice-demos/`. Studio speelt ze direct af. De gesproken scèneteksten worden per stem en tekst bewaard in `output/studio/speech/`. Lokale spraaksynthese en afspelen gebruiken geen API-sleutel of tokens. Bewaar bij een verhuizing ook de mappen `models/` en `output/` buiten Git.

De Chatterbox-omgeving is afzonderlijk geïnstalleerd voor Windows met Python 3.12. De geteste versies van enkele CPU-pakketten wijken af van de pakketvereisten van Chatterbox. De installatie gebruikt daarom de volledige vastgelegde lijst zonder extra afhankelijkheden. Bij een nieuwe installatie met de lokale modelbestanden kun je de omgeving en ontbrekende voorbeelden als volgt opbouwen.

```powershell
py -3.12 -m venv .venv-chatterbox
.\.venv-chatterbox\Scripts\python.exe -m pip install --no-deps -r instarocket\voice\requirements-chatterbox.txt
.\.venv\Scripts\python.exe -m instarocket.voice --demos
```

Gebruik `--refresh` in plaats van `--demos` voor een nieuwe opname en tijdmeting. Voeg bijvoorbeeld `--voice en_voxcpm2-sophie` toe om alleen Sophie te meten.

## Montage en export

1. Kies **Alleen storyboard** en open het storyboard op de postkaart zodra het klaar is. In **Hybrid** zoekt InstaRocket webfoto's en genereert Codex beelden. Pas eventueel de zoektermen, beeldprompts en het aantal extra AI-beelden aan. **Post in wachtrij** start de productie zodra Studio aan de beurt is met deze post. Bij hervatten blijft je limiet voor extra AI-beelden behouden. Een limiet van 0 schakelt vervanging van ontbrekende webfoto's door AI uit. Al gemaakte beelden kun je na afloop in de montage veranderen.
2. Selecteer een scène in de lijst of op de tijdlijn. Verander titel en ondertitel, kies een andere uitsnede of camerabeweging en pas de duur aan. De totale lengte blijft gelijk. Sleep scènes om de volgorde te veranderen. Wijzigingen worden automatisch lokaal opgeslagen. Wacht op **Opgeslagen** voordat je het tabblad sluit.
3. Kies **Alle beelden** voor bestaande foto's, **Zoeken** voor nieuwe webfoto's of **AI-beeld** voor een nieuwe afbeelding via je lokale Codex-login. Uploaden is optioneel. **Tekst met AI** herschrijft alleen de geselecteerde scène. Gegenereerde foto's blijven in de bibliotheek, ook als je intussen de pagina sluit. Bij dezelfde beeldprompt of zoekopdracht voor dezelfde scène hergebruikt de editor het resultaat, tenzij je expliciet een nieuwe variant aanvraagt.
4. Bewerk in **Publicatie** je caption en hashtags. De credits volgen de geselecteerde beelden. Controleer voor plaatsing de bron en licentie van nieuwe webfoto's. De speler in de editor geeft een snel voorbeeld. Controleer de precieze overgang en tekstweergave in de uiteindelijke MP4.
5. Kies **Render Reel** en bekijk de MP4 via **Versies**. Het publicatiepakket bevat de MP4, een omslag en `post.txt`. Als er niets veranderd is, hergebruikt Studio de bestaande versie.

Het openen van een project, handmatig bewerken, zoeken in fotobanken en lokaal renderen kosten **0 Codex-tokens**. Alleen expliciete AI-opdrachten en de productie van een nieuwe Reel gebruiken Codex. **Verbruik** toont prompts, antwoorden, tokens en geschatte API-kosten per stap en in totaal. De schatting is geen afrekening van je abonnement.

Studio bewaart projecten, posttypes, postideeën, statussen en blueprints in `output/studio/workspace.json`. Bij de eerste omzetting zijn de oude projecten onder FalcoTravel opgenomen als posttypes. Het oorspronkelijke overzicht staat in `output/studio/workspace.v1.json`. Maak voor een back-up een kopie van de hele `output`-map en bewaar eventueel gebruikte eigen muziek. Studio leest afgeronde producties uit `output/<post-id>/`. Het originele project blijft intact. Onder `output/studio/<post-id>/` staan het concept in `draft.json`, toegevoegde foto's in `assets/`, losse opdrachten in `tasks/` en geëxporteerde versies in `renders/`. Elke uitgevoerde opdracht of render heeft een eigen map `debug/`. Bewaar die lokaal, want de logs bevatten je prompts. De opdracht `--resume` hieronder werkt op het oorspronkelijke CLI-project, onafhankelijk van je Studio-concept.

## Een Reel maken

Open PowerShell in de projectmap. De virtuele omgeving is op deze computer al ingericht.

```powershell
.\.venv\Scripts\python.exe main.py "Een avond in Lissabon, van de gele tram tot livemuziek aan de Taag"
```

De eerste regel toont de uitvoermap. Open na afloop `reel.mp4` en gebruik `post.txt` voor de volledige tekst inclusief hashtags en credits. `cover.jpg` is de omslag. Het [Japan-voorbeeld](output/japan/reel.mp4) heeft een [publicatietekst](output/japan/post.txt) en een [lokaal rapport](output/japan/debug/index.html).

| Instelling | Werking |
| --- | --- |
| `--duration 30` | Duur in hele seconden van 12 t/m 60. |
| `--mode hybrid` | Codex genereert de eerste en laatste foto. Voor de overige scènes zoekt Python webfoto's op basis van Codex-zoektermen. |
| `--mode web` | Alleen webfoto's. Codex schrijft het storyboard, kiest foto's en schrijft de teksten. |
| `--mode ai` | Eén Codex-beeldgeneratie per scène, bij 30 seconden acht beelden. |
| `--max-extra-ai 2` | Maximaal twee extra AI-foto's per hybride productie als webbeelden ontbreken. Gebruik 0 om dit uit te zetten. |
| `--music .\muziek.wav` | Gebruik een eigen lokaal audiobestand. Zonder bestand maakt InstaRocket zelf een instrumentale track. |
| `--output output\lissabon` | Gebruik een nieuwe map met een eigen naam. Standaard krijgt de map een tijdstempel. |
| `--model gpt-6.3-astra` | Standaardmodel. Andere geprijsde modellen staan in `--help`. Beschikbaarheid en beeldgeneratie hangen van het account af. |

## Onderbreken, aanpassen en hervatten

```powershell
.\.venv\Scripts\python.exe main.py --resume output\japan
```

Deze opdracht hergebruikt de productie in die map en rendert de video opnieuw. Een bestaande MP4 wordt pas vervangen na de controle. Bij ontbrekende stappen kan Codex nog worden aangeroepen. Hervat alleen eigen, vertrouwde projectmappen. Start nooit twee processen tegelijk op dezelfde map.

- `storyboard.json` bevat het oorspronkelijke plan en de zoektermen. Bij ontbrekende foto's kun je de mislukte zoekopdracht en de alternatieve zoekterm aanpassen. Bronservices kunnen tijdelijk een pauze vragen. InstaRocket onthoudt die in `~/.cache/instarocket`. Indien gewenst verhoog je de totale grens voor vervangende AI-foto's met `--resume output\jouwmap --max-extra-ai 4`.
- `debug/choices.jpg` geeft de opties per scène weer. In `edit.json` kun je de gekozen kolom (vanaf 1), uitsnede (percentages), titels, caption en hashtags wijzigen. `review.json` kan afzonderlijke subtitels en gecontroleerde brongegevens overschrijven. Zie het [Japan-voorbeeld](output/japan/review.json).
- `montage.json` toont de werkelijke volgorde, timing, beeldbron en tekst per scène. `sources.json` en `credits.txt` vermelden de gekozen bronnen. `caption.txt` en `hashtags.txt` bevatten de losse tekstonderdelen.

## Foto's en controle

InstaRocket gebruikt [Wikimedia Commons](https://commons.wikimedia.org/), de [WordPress Photo Directory](https://wordpress.org/photos/license/) en [Openverse](https://openverse.org/). Het filter kiest materiaal met vermelde CC0- of CC BY-licentie. Het downloadt alleen van geselecteerde fotohosts. Codex ontvangt een contactblad en de titels van de foto's voor de selectie.

Controleer voor publicatie de originele bronpagina's, naamsvermelding en [licenties](https://creativecommons.org/licenses/by/4.0/). De gegevens van een zoekdienst kunnen verouderd zijn. Bewaar de vereiste credits bij de post. Kies eigen muziek waarvoor je de juiste rechten hebt. De Japan-test bevat vier webfoto's en vier AI-beelden. De vier bronpagina's zijn voor dat voorbeeld apart gecontroleerd. De standaardworkflow voert geen aparte controle van iedere Flickr-pagina uit.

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
| `faunamap/` | De drie series, hun bronmateriaal, vormgeving en logo’s |
| `rendering/` | Videocompositie, geluid en FFmpeg |
| `voice/` | Lokale stemmen, spraaksynthese en audiomix |
| `diagnostics/` | Logboeken, rapportage en tarieven |

`instarocket/storage.py` bevat de gedeelde paden en bestandsfuncties. De browserinterface staat in `ui/`, met de kalender in `planner.js` en `planner.css`. De mappen `output/` en `models/` staan in de projectmap.

## Opnieuw installeren en testen

Getest op Windows met Python 3.13.12, FFmpeg en FFprobe in PATH en de desktopversie van Codex. Op Windows zoekt InstaRocket ook de gebundelde CLI van de geïnstalleerde Codex-app. Meld je met ChatGPT aan in Codex.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

De unit tests gebruiken geen netwerk of Codex-tegoed. De renderer controleert ieder eindresultaat met FFprobe en laat FFmpeg het hele bestand decoderen. De standaarduitvoer is 1080 × 1920, 30 fps, H.264 en AAC-stereo.

Met Node.js 20.20 of hoger kun je de browserinterface testen via `node --test tests/test_editor.mjs tests/test_planner.mjs tests/test_post_menu.mjs tests/test_trash.mjs`. Voor het gebruik van Studio zelf volstaat de Python-omgeving met de hierboven genoemde programma's.
