# CLAUDE.md

Werkhandleiding voor autonome agenten in deze repository. Normatief contract: `SPEC.md`.

## Project in één zin

Honkbal.net is een Python/uv static-site generator die MLB-wedstrijden in Nederlandse tijd rendert naar `docs/`; browser-side ES-modules verzorgen scores/standen live via de MLB Stats API, favorieten via `localStorage` en offline-gedrag via een service worker; CI bouwt en publiceert de statische output naar Vercel.

## Hoe het echt werkt

### Build-time pipeline

1. **Fetch** (`uv run honkbal fetch`): haalt de MLB-ticketingfeed op per team-ID (mapping in `honkbal/config/feeds.py`); schrijft gecachte JSON naar `.data/`. Vóór `season.windows.ps` (of zolang `ps` onbekend is) ook MLB-StatsAPI-standen (`fetch/standings.py` → `.data/standings.json`, voor enrichment, faalt zacht). Vanaf de bekende `season.windows.ps` ook ESPN-postseason-API. Binnen `showfrom..einde` (dus óók in de postseason) de tv-gids (`fetch/tv_guide.py` → `.data/tv_guide.json`, SPEC §3.3: ESPN watch-GraphQL-API primair, tvgids.nl-JSON fallback, faalt zacht; teamloze "Bases Covered"-airings krijgen hun hoofdwedstrijd-teampaar via één extra MLB.com-call, ook soft-fail).
2. **Parse**: `honkbal/parse/schedule.py` zet CSV om naar een lijst van getypte `Game`-objecten (NY→Amsterdam tijdzone-conversie; TBD-afhandeling; allowlist; dedup); `honkbal/parse/espn_postseason.py` levert `PostseasonData`.
3. **Enrich** (alleen reguliere seizoen): `honkbal/enrichment.py::enrich_games` kent elke wedstrijd een regelgebaseerde interessantheidsscore toe (`Enrichment{score,label,reasons,percentile}`) op basis van rivalry (`config/rivalries.py`), divisie/league (`config/teams.py`), standen (`.data/standings.json`) en optionele playoff-odds (`.data/playoff_odds.json`); daarna krijgt elke gescoorde game een percentiel binnen de build (basis voor het interessefilter). Labels bestaan pas vanaf score ≥ 18. Postseason wordt overgeslagen zodra `ps` bekend is en `clock.now() >= season.windows.ps`. Zie SPEC §11.
4. **Render** (`uv run honkbal render`): `honkbal/render/pages.py` filtert eerst op `start > nu − LIVE_GRACE_HOURS` (getimede games blijven 4u na start zichtbaar — vermoedelijk nog bezig; TBD datum-granulair, SPEC §3.2), koppelt tv-gids-airings aan de gefilterde games (`honkbal/tv_guide.py::build_tv_lookup`, SPEC §3.3: teampass ±75 min, daarna teamloze tijdpass alleen bij precies één kandidaat; gematchte rijen krijgen een `div.espn` met zenderlogo + evt. NL-badge via `render/logos.py::channel_logo_html`), bouwt Jinja2-context via `render/context.py` en rendert alle pagina's naar `docs/` met autoescape aan. De avond/index-pagina krijgt op `#live-container` een `data-live-windows`-attribuut (starttijden als epoch-seconden, 5u terug tot 48u vooruit, berekend over de óngefilterde gameslijst) voor de poll-gating van de live-sectie (SPEC §6.8). De eerste 250 wedstrijden staan inline in de HTML; de rest schrijft `render/tail.py` als HTML-fragmentblokken naar `<pagina>.tail.json` (SPEC §5.9). Daarna kopieert de CLI statische assets vanuit `frontend/` naar `docs/`. `cmd_render` draait stap 3 (enrich) vlak vóór het bouwen van de context; `enrichment_*` zit op `RowContext`; het **percentiel** wordt als `data-interest`-attribuut op schema-rijen gerenderd (interessefilter, SPEC §6.9) en getimede rijen dragen `data-start` (epoch-seconden, voor de doubleheader-dedup van de live-sectie én de client-side veroudering) en elk dagblok `<tbody data-date="YYYY-MM-DD">` (veroudering van TBD-rijen, SPEC §6.10); label/reasons worden nog niet getoond.
5. **Config-validatie**: `honkbal/season.py` valideert het actieve seizoensblok (Pydantic + `@model_validator`). Een ongeldige datum of ontbrekend verplicht veld → `ConfigError` → de build faalt **luid vóór publicatie**.
6. **`version.txt`**: in CI geschreven door de workflow (`${GITHUB_SHA::12}-${GITHUB_RUN_NUMBER}`); bij lokale builds valt de CLI terug op de mtime van `style.css`. Niet handmatig committen.

### Browser-side runtime

Logica-modules (geïmporteerd; exporteren `init`/functies, doen zelf geen self-init):

- `frontend/js/scores.js`: live scores via MLB Stats API (5-daags venster), gecached per dag in `localStorage`, sortering favorieten boven.
- `frontend/js/live.js`: "nu bezig"-sectie op de avond-tab (SPEC §6.8, staat voor iedereen aan — geen bèta meer): live wedstrijden + scores via MLB Stats API (2-daags NY-venster), verbergt dubbele statische schema-rijen, hernoemt de avond-tab client-side naar "nu + avond"; geen localStorage-cache. Pollt alleen binnen build-time meegegeven poll-vensters (`data-live-windows`, starttijd + 5u per game); daarbuiten geen API-calls.
- `frontend/js/interest.js`: interessefilter-slider op schemapagina's (SPEC §6.9, bètafeature `interest`): verbergt rijen met een `data-interest`-percentiel onder de gekozen drempel (class `interest-hidden`); rijen zonder attribuut (postseason/all-star) blijven altijd zichtbaar en zonder gescoorde rijen komt er geen slider.
- `frontend/js/stale.js`: laat het statische schema client-side verouderen (SPEC §6.10, staat voor iedereen aan): past het build-time filter van SPEC §3.2 opnieuw toe in de browser — getimede rijen op `data-start` (`nu >= start + 4u`), TBD-rijen op de `data-date` van hun `<tbody>` — en verbergt verouderde rijen met class `stale-hidden`. Rijen binnen dat 4u-venster krijgen daarnaast een status-check via de MLB Stats API (alleen als zulke rijen er zijn): al `Final` → class `final-hidden`. Nodig omdat de build-cadans een gat van 9 uur heeft (01:00 → 10:00): zonder dit staan de wedstrijden van gisteravond er 's ochtends nog.
- `frontend/js/espn.js`: tv-gids-instellingen (SPEC §6.11, staat voor iedereen aan): zet body-klassen `espn-off`/`espn-nl-only` op basis van `localStorage`-keys `honkbal-espn-logos` (afwezig/`"1"` = aan) en `honkbal-espn-nl-only` (afwezig/`"0"` = uit); checkboxes op de instellingenpagina (`name="tv"`, direct opgeslagen); cross-tab via `storage`-events. Body-klassen i.p.v. per-rij JS, dus tail-rijen doen automatisch mee.
- `frontend/js/series.js`: postseason-serie-stand in het statische schema (SPEC §6.12): één MLB-Stats-API-call over de `tr.ps-row`-rijen, zet label + stand `(x-y)` in de `.stp`-badge en verbergt (class `series-decided`) `*`-games van een al beslist serie. Label/stand-logica in `util/series.js` (gedeeld met de live-/scorerij in `scores.js`, die de badge boven de teams toont).
- `frontend/js/beta.js`: bètafeature-opslag (`honkbal-beta-features` in `localStorage`, SPEC §6.9); checkboxes op de instellingenpagina (`name="beta"`, direct opgeslagen).
- `frontend/js/standings.js`: standen via MLB Stats API met seizoenjaar dat server-side in de HTML is ingebakken.
- `frontend/js/loadmore.js`: haalt `<pagina>.tail.json` op (network-first) en plakt extra wedstrijdrijen aan de pagina.
- `frontend/js/favorites.js`: gedeelde module voor opslaan/lezen/highlighten favoriete teams.
- `frontend/js/settings.js`: beheert de favorieten-checkbox-grid.
- `frontend/js/nav.js`: navigeert naar `<team>.html` bij wijziging van de team-`<select>` in de nav.

Entry-modules (extern geladen via `<script type="module">`, **geen inline blob** — SPEC §6.1; self-init op `DOMContentLoaded`):

- `scores-entry.js`, `standings-entry.js`, `settings-entry.js`, `live-entry.js`, `interest-entry.js`, `stale-entry.js`, `espn-entry.js`, `series-entry.js`: importeren `init` uit de bijbehorende logica-module en starten die op (`live-entry.js` op pagina's met `page == 'avond'` én altijd op `index.html`, ook als de default-tab `alles` is; `interest-entry.js` alleen als de bètafeature `interest` aanstaat, SPEC §6.9; `stale-entry.js`, `espn-entry.js` en `series-entry.js` op elke schemapagina, incl. team-pagina's).
- `favorites-init.js`: past favoriet-highlights toe en luistert op cross-tab `storage`-events.
- `register-sw.js`: registreert `/sw.js` (scope `/`, `updateViaCache: "none"`) — vervangt de oude inline registratie (SPEC §6.5).

Service worker:

- `frontend/js/sw.js`: HTML en CSS **network-first**, afbeeldingen/fonts **cache-first**; PRECACHE-lijst bevat alle schedule- en team-pagina's. **Bump de `CACHE`-naam** bij elke wijziging van PRECACHE-inhoud of caching-strategie.

#### Versioned module-root (cachebusting voor ES-modules)

JS wordt bij render twee keer gekopieerd: naar `docs/js/` én naar `docs/js/v/<asset_version>/` (`cli.py` → `_copy_static_assets`). Templates verwijzen naar de versioned variant via `js_root = /js/v/<asset_version>` (geïnjecteerd in `render/pages.py`). Nieuwe build = nieuwe `asset_version` = nieuwe module-URL, dus de hele ES-modulegraph wordt vers opgehaald zonder dat de browser oude modules uit de HTTP-cache hergebruikt. `sw.js` is de uitzondering: die staat altijd op de root (`/sw.js`, scope `/`), niet versioned.

### Injecteerbare klok

Alle domeinlogica neemt een `Clock`-argument (protocol in `honkbal/clock.py`). Gebruik nooit kale `datetime.now()` in domeincode. Tests pinnen de klok via `FrozenClock`.

## Sleutelbevelen

```bash
# Installatie
uv sync                          # deps installeren (uv.lock is gecommit)
npm ci                           # frontend-devdeps (Playwright)

# Python-tests + lint
uv run pytest -q                 # alle Python-tests
uv run ruff check .              # lint

# Frontend-tests
npm run test:unit                # node:test (sortering, cache, DOM-stubs)
npm run test:e2e                 # Playwright headless (DOM, offline, SW)
npm test                         # beide

# Bouwen
uv run honkbal fetch             # data ophalen -> .data/
uv run honkbal render            # renderen -> docs/ (op bestaande .data/)
uv run honkbal build             # fetch + render in een stap

# Vlaggen
uv run honkbal --now 2026-04-01T20:00:00+02:00 render   # reproduceerbare klok
uv run honkbal render --out docs --data-dir .data        # expliciet paden
HONKBAL_NO_FETCH=1 uv run honkbal fetch                  # fetch overslaan (bestaande cache houden)
```

## Repo-structuur

```
pyproject.toml                 # uv-project, deps (jinja2, httpx, pydantic), ruff + pytest config
honkbal/
  clock.py                     # Clock protocol, SystemClock, FrozenClock
  season.py                    # select_active_season, load_windows, ConfigError (Pydantic-validatie)
  models.py                    # Game, ScheduleMeta, PostseasonGame, PostseasonData, Enrichment
  enrichment.py                # enrich_games/score_game: regelgebaseerde interessantheid (SPEC §11)
  tv_guide.py                  # TvAiring, load_tv_guide, build_tv_lookup: tv-gids-matching (SPEC §3.3)
  config/
    seasons.py                 # RAW_SEASONS: seizoensblokken per jaar
    feeds.py                   # TEAM_FEEDS: team_id <-> team mapping (30 MLB-teams + all-star)
    teams.py                   # teams_nl, teams_al, slugs, abbreviations, allowlist, TEAM_DIVISIONS/division_of
    rivalries.py               # handmatige rivalry-tiers (1..3) per teampaar (jaarlijks onderhoud)
    toggles.py                 # SHOW_GAMES=250, LOAD_MORE_BATCH=250, LIVE_GRACE_HOURS=4 etc.
    calendar_nl.py             # Nederlandse dag- en maandnamen
  fetch/
    schedule.py                # MLB ticketing-CSV ophalen per team-feed
    standings.py               # MLB-StatsAPI-standen -> .data/standings.json (enrichment-signaal)
    playoff_odds.py            # genormaliseerde playoff-odds lezen uit .data/playoff_odds.json (bron-adapter: zie SPEC §11.4)
    tv_guide.py                # ESPN watch-API + tvgids.nl -> .data/tv_guide.json (tv-gids, SPEC §3.3)
    espn_postseason.py         # ESPN-API ophalen -> cache in .data/
    discover_feeds.py          # Eenmalig diagnostisch: range 105..161 -> team_id-mapping
    http.py                    # httpx-client met throttle (geen retry; drempel + last-known-good vangt fouten)
  parse/
    schedule.py                # CSV -> list[Game] (tz, TBD, allowlist, dedup, sortering)
    espn_postseason.py         # ESPN-JSON -> PostseasonData
  render/
    pages.py                   # render_site: alle pagina's -> docs/
    context.py                 # bouwt Jinja2-templatecontext
    filters.py                 # tijdfilters per pagina (ochtend/avond/nacht/alles/team)
    labels.py                  # datumkoppen, postseason-fase-labels, countdown
    logos.py                   # team-slug, <picture>/dark-mode, all-star-mapping
    tail.py                    # rest-rijen -> <pagina>.tail.json
    env.py                     # Jinja2-omgeving (autoescape aan)
  templates/
    base.html  nav.html  schedule.html  scores.html  standings.html
    settings.html  debug.html  offline.html  _rows.html
  cli.py                       # argparse: honkbal fetch / render / build
  cli_fetch.py                 # cmd_fetch implementatie
  cli_version.py               # resolve_asset_version (version.txt of style.css mtime)
frontend/
  css/
    style.css                  # custom CSS
    bootstrap-grid.min.css     # grid-hulp
  js/
    favorites.js  scores.js  standings.js  settings.js  loadmore.js  nav.js  live.js  interest.js  beta.js  stale.js  espn.js  series.js  sw.js
    favorites-init.js  scores-entry.js  standings-entry.js  settings-entry.js  live-entry.js  interest-entry.js  stale-entry.js  espn-entry.js  series-entry.js  # entry-modules (self-init)
    register-sw.js                                                             # SW-registratie (geen inline blob)
    util/  diamond.js  dom.js  logo.js  series.js  teams.js  time.js
  static/
    favicon.ico  icon.png  manifest.json  404.html
    img/                       # team-logo's (PNG); img/espn/ = zenderlogo's tv-gids (licht + -dark)
  tools/
    discover-espn-watch.mjs    # zelfherstel ESPN watch-apiKey (Playwright, npm run discover:espn)
tests/
  conftest.py                  # FrozenClock-fixture
  fixtures/                    # vastgepinde CSV + ESPN-JSON-snapshots
  unit/                        # per module
  integration/                 # schone-checkout build
  golden/                      # DOM-fragment-snapshots
frontend/test/                 # node:test (favorites, scores, standings, loadmore, ...)
frontend/e2e/                  # Playwright (DOM, offline, SW)
.github/workflows/
  build.yml                    # volledige build + fetch + publicatie (cron + handmatig)
  rebuild.yml                  # render zonder fetch (handmatig, vereist data-cache)
  ci.yml                       # PR-gate: volledige suite (ruff + pytest + node:test + Playwright)
deploy/vercel/config.json      # Vercel Build Output API v3: routes/headers (geen account-gegevens)
```

## CI/CD

### `build.yml` — volledig (cron + `workflow_dispatch`)

Cron-cadans: in het seizoen 01:00, 10:00, 15:00 en 18:00 NL-tijd; offseason alleen 01:00. Handmatig triggeren: `gh workflow run build.yml --ref main`.

1. **gate-job** (lichte deploy-gate): `uv sync --frozen` -> `ruff check` -> `pytest -q`. Geen node:test/Playwright — die draaien op push/PR in `ci.yml`; een cron-deploy gebruikt dezelfde commit met alleen verse data, en de render-stap valideert config en faalt luid. Blokkeert de build-job.
2. **build-job**: data-cache herstellen -> zelfherstel ESPN watch-apiKey (alleen als de vorige fetch niet op bron `espn` draaide: `npm run discover:espn`, faalt zacht) -> `honkbal fetch` -> `version.txt` schrijven -> `honkbal render` -> data-cache opslaan -> publicatie-artifact.
3. **deploy-job** (GitHub-environment `production`, beperkt tot `main`): Vercel-productiedeploy -> bunny.net-cache purgen. Vercel bouwt zelf niets: de job zet `docs/` als Build Output API v3 in `.vercel/output/static` met routes/headers uit `deploy/vercel/config.json` (404-fallback, `immutable` op `/js/v/*`) en draait `vercel deploy --prebuilt --prod` (CLI-versie gepind). Secrets `VERCEL_TOKEN` + `VERCEL_ORG_ID` + `VERCEL_PROJECT_ID` (ontbreken ze → deploy faalt luid); CLI-output (deployment-URL's) gaat naar een logbestand en alleen bij een fout naar het publieke log. Het Vercel-project heeft bewust géén Git-koppeling (anders bouwt Vercel bij elke push/fork-PR zelf). honkbal.net draait achter een bunny-pull-zone met het Vercel-productiedomein als origin; purge via secrets `BUNNY_API_KEY` + `BUNNY_PULLZONE_ID`, faalt zacht met waarschuwing als ze ontbreken of de purge mislukt.

### `rebuild.yml` — geen fetch (handmatig)

Zelfde lichte gate-job. Build-job herstelt de data-cache (faalt luid als die ontbreekt) -> `honkbal render` -> publicatie-artifact; deploy-job deployt naar Vercel en purget daarna de bunny.net-cache (zelfde job als `build.yml`). Bedoeld voor layout-/template-fixes zonder nieuwe data.

### `ci.yml` — volledige PR-gate

Draait op push naar `main` en bij pull requests: `uv sync --frozen` -> `ruff check` -> `pytest -q` -> node:test -> Playwright headless. Dít is het handhavingspunt voor frontend-regressies (code verandert bij PR/push, niet bij een cron-deploy). Geen publicatie.

**`docs/` en `version.txt` worden door CI gegenereerd en staan in `.gitignore`. Nooit handmatig committen.**

## Publieke repo-hygiëne

Deze repository is publiek. Behandel alles in de tree — code, docs, workflows, tests, fixtures,
snapshots en agenthandleidingen — als openbaar materiaal.

Voorzorgsmaatregelen:

- Commit nooit secrets, tokens, accountconfig, lokale instellingen, privé-URL's, persoonlijke data
  of operationele infrastructuurdetails die niet nodig zijn om de code te begrijpen.
- Houd gegenereerde en lokale artefacten uit Git: `docs/`, `version.txt`, `.data/`,
  `.claude/settings.local.json`, `node_modules/`, `.venv/`, caches en test-output.
- Fixtures en snapshots mogen alleen publieke, minimale testdata bevatten. Strip headers,
  metadata en ruwe payloads die niet nodig zijn voor de test.
- Gebruik CI-secretbeheer voor echte waarden; documenteer configuratie met placeholders of
  generieke namen.
- Controleer vóór commit/publicatie minimaal `git status --short --ignored=matching`, gerichte
  `rg`/`git grep`-scans op secret- en opsec-termen, en bij imports of history-wijzigingen ook de
  te publiceren Git-history.

## Een nieuwe pagina of asset toevoegen

### Nieuwe HTML-pagina

1. Voeg een template toe aan `honkbal/templates/`.
2. Voeg de render-aanroep toe aan `render/pages.py` (en bijbehorende context in `render/context.py`).
3. Voeg de URL toe aan `PRECACHE` in `frontend/js/sw.js` als de pagina offline beschikbaar moet zijn.
4. **Bump de `CACHE`-naam** in `sw.js` zodat oude caches worden verlaten.

### Nieuw statisch bestand of asset

1. Zet het bestand in `frontend/css/`, `frontend/js/`, `frontend/static/` of `frontend/static/img/` — naargelang het type.
2. De CLI (`cli.py` -> `_copy_static_assets`) kopieert het automatisch naar `docs/` bij de eerstvolgende render.
3. Let op: `frontend/js/sw.js` wordt naar `docs/sw.js` (root) gekopieerd; andere JS naar zowel `docs/js/` als de versioned root `docs/js/v/<asset_version>/`. Een nieuwe JS-module die een pagina laadt, hoort via `js_root` (versioned) te worden gerefereerd, niet via een kaal `/js/`-pad.

## Jaarlijks onderhoud (verplicht)

Voeg elk nieuw seizoen toe in `honkbal/config/seasons.py`:

```python
2027: {
    "reg": "24-03-2027", "showfrom": "24-03-2027", "einde": "15-11-2027",
    "allstargame": "13-07-2027",
    # ps/wc/ds/cs/ws ontbreken tot MLB de playoffdatums bekendmaakt.
    "new": "01-01-2028", "hide": "01-02-2028",
    # "newreg": "...",    # bewust weglaten als 2028 opening day nog onbekend is
},
```

Verplichte velden: `reg`, `showfrom`, `einde`, `new`, `hide`. Optioneel: `ps`, `wc`, `ds`, `cs`, `ws`, `newreg`, `allstargame`, `uitzondering`.

Nog niet aangekondigde playoffdatums weglaten (intern `None`), nooit schatten. Zonder `ps` geen ESPN-postseason-fetch, postseason-rijmarkering of ronde-labels; standings/odds-fetch en enrichment blijven aan. Bekende rondedatums blijven gevalideerd. In 2027 zijn Opening Night (24 maart) en de All-Star Game (13 juli) ingevuld; playoffdatums ontbreken nog. `einde` (15 november) is een interne rollovergrens, geen MLB-datum.

`honkbal/season.py` valideert het blok bij elke build: ongeldige datumstring (bijv. `30-02-2027`), ontbrekend verplicht veld of geschonden invariant (bijv. `ps > einde`) -> `ConfigError` -> build mislukt.

Controleer daarna: default-tab op de frontpage, datumkoppen in `debug.html`, output van `docs/debug.html`.

Controleer ook (enrichment): `honkbal/config/teams.py::TEAM_DIVISIONS` bij divisiewijzigingen en `honkbal/config/rivalries.py` voor nieuwe/vervallen rivalries. Hervalideer de FanGraphs-odds-veldnamen (SPEC §11.4) als de odds-adapter actief is.

Controleer ook (tv-gids, SPEC §3.3): de ESPN watch-apiKey herstelt zichzelf (`build.yml` draait `npm run discover:espn` zodra de vorige fetch niet meer op bron `espn` draaide; `frontend/tools/discover-espn-watch.mjs` kijkt de key headless af en schrijft `.data/espn_watch_config.json`, dat voorrang krijgt op de fallback-constante `ESPN_WATCH_API_KEY`). Controleer alleen nog de tvgids.nl-kanaal-id's (`_TVGIDS_CHANNELS`) — en de discovery zelf — zodra de fetch structureel op de fallback of op niets draait. Controleer ook de "Bases Covered"-teambron (`BASES_COVERED_URL` + `_BC_SCHEDULE_LINE` in `fetch/tv_guide.py`): de MLB.com-pagina met de hoofdwedstrijd per uitzenddatum is seizoensgebonden content waarvan URL en regelformat kunnen wijzigen (faalt zacht: airing blijft dan teamloos en krijgt meestal geen logo).

## Bekende valkuilen

- **Kale `datetime.now()` in domeincode is verboden.** Gebruik altijd `clock.now()` — anders zijn tests niet deterministisch en is `--now` zinloos.
- **Config-validatie faalt de build hard.** Een seizoensblok met een typefout in een datum of een ontbrekend verplicht veld blokkeert render en publicatie. Dat is opzettelijk.
- **Service-worker cache-versie.** CSS en HTML worden **network-first** gehaald; toch moet de `CACHE`-naam in `sw.js` worden opgehoogd bij PRECACHE-wijzigingen, zodat verouderde pre-caches worden verwijderd.
- **`localStorage`-favorieten zijn browser-lokaal.** Testen in een andere browser of incognito geeft een andere uitkomst. Dat geldt ook voor bètafeatures (`honkbal-beta-features`) en de interessefilter-drempel (`honkbal-interest-threshold`): standaard staat alles uit — de slider zie je pas na opt-in via `/settings.html`. De "nu bezig"-sectie is géén bèta meer en staat voor iedereen aan.
- **`GRACE_MS` in `frontend/js/stale.js` moet gelijk blijven aan `LIVE_GRACE_HOURS` in `config/toggles.py`** (nu beide 4u): build-time bepaalt welke rijen in de HTML komen, client-side hoe lang ze blijven staan. Lopen ze uiteen, dan verdwijnen rijen te vroeg of blijven ze te lang hangen (SPEC §6.10).
- **`LIVE_WINDOW_MS` in `frontend/js/live.js` moet gelijk blijven aan `LIVE_WINDOW_HOURS` in `config/toggles.py`** (nu beide 5u): build-time bepaalt welke starttijden in `data-live-windows` meegaan, client-side hoe lang een venster na de start open blijft. Lopen ze uiteen, dan pollt de live-sectie te lang of mist hij games.
- **`localStorage`-score-cache is versiegebonden.** Bij wijzigingen in de datashape van `scores.js` de cacheversie in dat bestand ophogen, anders werken bestaande gebruikers met een incompatibele payload.
- **`config/feeds.py` (team-mapping + `ALLSTAR_FEED_ID`) is live gevalideerd op 2026-06-22** (30/30 teams + all-star, 0 mismatches). De feed-id's kunnen per seizoen veranderen; hervalideer met een live `discover_feeds`-run over range 105..161 bij twijfel of feed-wijzigingen.
- **`rebuild.yml` faalt luid** als er geen data-cache in Actions bestaat. Draai eerst `build.yml`.
- **Vercel-koppeling hoort niet in de repo.** `.vercel/` staat in `.gitignore`; org-/project-ID en token alleen als secrets in de `production`-environment. `deploy/vercel/config.json` bevat alleen routes/headers, geen account-gegevens.
- **`HONKBAL_NO_FETCH=1`** slaat fetch over en behoudt `.data/` ongewijzigd — handig bij lokale render-only iteraties.
- **`next_year` wordt legacy berekend** (voor de rollover, SPEC §4.3) — bewuste eigenaarsbeslissing, geen bug.
- **Enrichment faalt nooit de build.** Standings-fetch (`fetch/standings.py`) en odds-load (`fetch/playoff_odds.py`) falen zacht: ontbreken ze, dan dragen alleen de overige signalen bij en blijft `enrichment` evt. `None`. Enrichment draait vóór `season.windows.ps` en zolang `ps` onbekend is; vanaf een bekende postseason-start wordt het overgeslagen.
- **`config/rivalries.py` + `TEAM_DIVISIONS` zijn handmatig.** Divisie-indeling en rivalry-tiers staan hardcoded; controleer ze jaarlijks (her-/promotie-divisies, nieuwe rivalries) — zie "Jaarlijks onderhoud".
- **Tv-gids faalt nooit de build.** `fetch/tv_guide.py` faalt zacht (ESPN-API primair, tvgids.nl fallback, anders bestaande `.data/tv_guide.json` behouden); zonder bruikbare cache rendert het schema zonder zenderlogo's. De `apiKey` is een publieke espn.nl-paginaconstante — géén secret; bij rotatie herstelt CI hem zelf (`npm run discover:espn`, zie "Jaarlijks onderhoud"). Er is bewust géén categoryId: de adapter filtert client-side op subcategory/league == MLB. ESPN Extra is bewust uitgesloten. Alleen-tvgids betekent minder matches (meestal geen teamnamen, geen NL-badges). "MLB Bases Covered Live" (whip-around, zondagavond) heeft in de ESPN-feed géén teamvelden; het hoofdwedstrijd-teampaar komt per uitzenddatum van de MLB.com-pagina (`BASES_COVERED_URL`, soft-fail — zie "Jaarlijks onderhoud"). Bij velddiagnose: de watch-API is publiek te bevragen zonder speciale headers, óók met GraphQL-introspectie (`__type(name: "Airing")`), met de apiKey uit `.data/espn_watch_config.json`.
- **Playoff-odds-bron is nog niet bekabeld.** `load_playoff_odds` leest alleen `.data/playoff_odds.json` (genormaliseerd). Zolang geen adapter dat bestand schrijft, draagt het odds-signaal niets bij — enrichment werkt dan op rivalry/divisie/standen. FanGraphs-scrape-ontwerp: zie SPEC §11.4 en "Playoff-odds scrapen" hieronder.

## Wat je niet moet committen

- `docs/` (build-artifact, CI-verantwoordelijkheid)
- `version.txt` (CI-geschreven)
- `.data/` (fetch-cache; CI beheert via actions/cache)
- `node_modules/`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`
- `test-results/`, `playwright-report/`

## Playoff-odds scrapen — FanGraphs primair, Baseball-Reference fallback

Het odds-signaal in enrichment leest een **genormaliseerd** bestand; de scraper is een aparte
adapter die dit bestand schrijft. Die scheiding is bewust: zo breekt een bronwijziging alleen de
adapter, niet de enrichment-regels.

**Stabiel contract — `.data/playoff_odds.json`:**

```json
{
  "fetched_at": "2026-06-24T19:00:00+02:00",
  "season": 2026,
  "source": "fangraphs",
  "teams": [
    {"team": "dodgers", "make_playoffs": 0.98, "win_division": 0.72, "win_world_series": 0.18}
  ]
}
```

`team` is een honkbal-slug (door `normalize_team`); kansen zijn `0..1`. `load_playoff_odds`/
`parse_playoff_odds` accepteren dit al (ook `%`-strings en `0..100`).

**Bronketen:**

- Primair: FanGraphs playoff-odds-API
  `https://www.fangraphs.com/api/playoff-odds/odds?projmode=combo&standingsType=div&season=<jaar>&dateDelta=`.
  Browser-achtige `User-Agent` vereist; kale clients kunnen 403/Cloudflare krijgen.
- Fallback: Baseball-Reference
  `https://www.baseball-reference.com/leagues/majors/<jaar>-playoff-odds.shtml`.
  Dit is een HTML-tabel, geen JSON.

**Live gevalideerd op 2026-06-24:**

- FanGraphs: team-identiteit `TeamName`, playoff-kans `MakePlayoffs`, divisietitel `WinDiv`,
  World Series `WinWS` (`_FG_FIELD` in `honkbal/fetch/playoff_odds.py`). De publieke pagina toont
  dezelfde kolommen als `Team`, `Win Div`, `Make Playoffs`, `Win WS`; de lokale client kreeg 403,
  dus de parser blijft defensief voor casing/alias-wijzigingen.
- Baseball-Reference: pagina `/leagues/majors/<jaar>-playoff-odds.shtml`; kolommen
  `Team`, `Division Winner`, `Make Playoffs` (of bij schema-varianten afgeleid uit `Division Winner`
  + `Wild Card`) en `World Series` (`_BR_FIELD`).

**Implementatieplan (adapter `fetch_playoff_odds(clock, data_dir, client)`):**

1. GET via `fetch/http.py::build_client` met een browser-achtige `User-Agent`; respecteer de
   bestaande throttle/één-call-per-bron discipline, geen retry.
2. Probeer FanGraphs eerst; bij HTTP-fout, lege payload of schemafout probeer Baseball-Reference.
3. Map ruwe velden → genormaliseerde teams; schrijf alleen een niet-lege, gevalideerde set naar
   `.data/playoff_odds.json`, inclusief `source`.
3. **Faal zacht** (zelfde patroon als standings): bij HTTP-/parsefout een waarschuwing en de
   bestaande cache behouden; nooit de build blokkeren.
4. Wire in `cli_fetch.py` naast `fetch_standings`, óók alleen vóór `season.windows.ps`.
5. Test met **gepinde, minimale** fixtures voor beide bronnen (publieke, gestripte payloads — zie
   "Publieke repo-hygiëne"); geen live call in CI.

**Aandachtspunten:** FanGraphs- en Baseball-Reference-ToS/robots respecteren (lage frequentie, max.
één call per bron per build, caching); de bronvelden kunnen tussen seizoenen wijzigen → behandel de
veld-mapping als jaarlijks-onderhouditem (SPEC §11.4). MLB-StatsAPI heeft geen kant-en-klare
playoff-odds.

## Referenties

- **SPEC.md** — normatief contract voor alle gedrag
