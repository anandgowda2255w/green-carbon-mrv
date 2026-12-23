# Green Carbon | 水田の衛星観測と中干しの記録

Review a rice grower’s drainage declaration alongside radar observations, rain and photos. A reviewer can inspect the evidence behind a methane estimate and sign off on a cited draft. The app does not determine official J-Credit eligibility, issue credits or measure methane directly.

**Try it locally.** Set `DEMO_AUTH=1` in a private `.env` and run `docker compose up --build`. This is a disposable demo with fictional fields and no sign-in, so use it on your own computer only. Open [Reports](http://127.0.0.1:8080) from the sidebar as aggregator. The default dashboard is Japanese. No model, API key or training download is required for the reports demo.

![Regional benchmark and radar observations](docs/screenshots/radar.png)

## What the data supports

The operational rule compares a field’s median VV with −16 dB within one orbit. The research benchmark applies the same cut-off to **pixels**. Flood-event GRD images, agricultural RTC time series and declared drainage windows have different targets. The field workflow retains its original threshold and coverage checks. A learned model can only be promoted after separate validation against field records.

```mermaid
flowchart LR
    A[40 labelled Sen1Floods11 chips] --> B[Locked regional split]
    B --> C[Threshold, RF, LightGBM, U-Net]
    C --> D[MLflow and TreeSHAP]
    E[117 public Niigata RTC readings] --> F[Next VV forecast]
    F --> G[Reports benchmark]
    D --> G
    H[Field evidence and declarations] --> I[Orbit rule and educational estimate]
    I --> J[LangGraph review]
    K[Local PDF excerpts] --> J
    J --> L[Aggregator decision and audit]
```

### Water detection on held-out locations

[Sen1Floods11 v1.1](https://github.com/cloudtostreet/Sen1Floods11), Bonafilia et al., CVPR Workshops 2020. Contains modified Copernicus Sentinel data. We used the first four sorted chip IDs per location from the upstream hand-labelled training CSV. This custom split is independent of the official benchmark. The [manifest](research/split.json) assigns six regions to training, Pakistan and Spain to validation, and Mekong and Sri Lanka to testing. [SHA-256 checks](research/sha256.json) cover the split and 80 input files. Download raw images from the publisher under its terms. The demo shows a downsampled crop and derived maps for Mekong_1248200, the test example with the most water pixels.

Each 512×512 chip is sampled every fourth pixel along both axes. Features are VV, VH, their dB difference, two 9×9 means and local VV standard deviation. Ignore invalid labels. The two tree models trained on up to 80,000 sampled pixels. Validation F1 was 0.5806 for LightGBM and 0.5799 for Random Forest. We selected LightGBM for the research CLI and its built-in TreeSHAP support. This small difference does not establish statistical superiority.

| 117,314 valid test pixels | Precision | Recall | F1 | IoU | Prediction seconds |
|---|---:|---:|---:|---:|---:|
| VV < −16 dB | .9396 | .5851 | .7211 | .5639 | .00033 |
| Random Forest | .9583 | .6286 | .7592 | .6118 | .504 |
| LightGBM | .9542 | .6321 | .7604 | .6135 | .378 |
| Small U-Net | .1569 | 1.0000 | .2713 | .1569 | .561 |

[Tree and threshold results](results/test.json) · [U-Net](results/unet.json) · [Validation](results/validation.json). Times are individual CPU runs on all eight test chips after feature extraction. The tiny U-Net predicted water everywhere, so it was rejected. LightGBM’s pooled score hides a major weakness. F1 was **.8725 in Mekong and .1262 in Sri Lanka**. Select each region in Reports before interpreting the aggregate. Neighbouring pixels are correlated. Eight chips do not represent Japan.

The [explanations](results/explain.json) use native LightGBM TreeSHAP on every twentieth valid test pixel. The local example has the largest sum of absolute effects in this subsample. Effects are in log odds. Local mean VH was most influential globally. Standardized shifts are differences from training means divided by training standard deviations. They flag distribution changes without establishing their cause. The CLI reports an illustrative review band of 0.4–0.6. Scores are uncalibrated.

### Niigata time series

[Public observations](results/japan.json) were obtained through the [Planetary Computer Sentinel-1 RTC collection](https://planetarycomputer.microsoft.com/dataset/sentinel-1-rtc) (CC BY 4.0, contains modified Copernicus Sentinel data 2024). Nine fixed longitude points at 37.805° N, 13 acquisitions per point on relative orbit 119, May–September 2024. These points have no crop or drainage labels. Use four acquisitions to predict VV in dB at the next pass. Split west to east into five training, two validation and two test points. This tests spatial transfer during one season. It does not establish performance in future seasons.

| Model | MAE in dB on 18 test windows |
|---|---:|
| Last observation | 2.075 |
| Lagged ridge regression | 1.840 |
| Temporal CNN | 2.236 |

[Recorded metrics](results/temporal.json). No test observation crossed below −16 dB. Binary proxy scores are uninformative here. The simpler regression had the lowest observed error. We did not obtain independent rice labels. No crop-classification claim is made.

## Review a report

![Cited draft](docs/screenshots/review.png)

In Reports, select **Prepare cited draft**. LangGraph retrieves an optional local PDF passage, chooses a review action, composes report text in the selected language and verifies it against the stored facts. Evidence includes season IDs, scene references, statuses, estimate source and the methodology version. Missing PDF evidence is explicit. The optional excerpt needs human review. The numeric lines are constructed locally from the workspace. A reviewer can approve or reject once. A changed evidence revision blocks approval. The approved text download is a historical draft. Existing PDF and Excel exports remain independently available as unapproved working drafts.

### Model settings and privacy

For the optional synthetic planner and supported demo chat questions, use an ignored .env file.

```dotenv
LLM_API_KEY=
LLM_MODEL=
```

Groq, Gemini, OpenRouter and OpenAI project-key prefixes are recognized. Set LLM_PROVIDER explicitly for ambiguous keys (openai, deepseek, groq, gemini, openrouter) or LLM_BASE_URL for a trusted OpenAI-compatible endpoint including /v1. Recreate the containers after changing these settings. Hosted requests can incur charges. No hosted model calls were made for this benchmark.

The gateway only sends fixed [bilingual cases and allowlisted prompts](greencarbon/planner.py) in the synthetic demo. Try 今年の削減量は？ or What are the monthly reductions? Model output is restricted to an action name. Invalid replies fall back to a rule. Tool results, private questions, photos, speech, coordinates and documents stay outside this gateway. Original open-ended private chat, embeddings, voice and vision require trusted local Ollama. Keep tracing services disabled for private workspaces. Local [Qwen3.5-0.8B](https://huggingface.co/Qwen/Qwen3.5-0.8B) Q4_K_M supplied one accepted action in [five trials](results/planner.json). Four required fallback, including errors or invalid responses. Rules are the default. No hosted comparison was performed.

## Reproduce the experiments

Use a separate Python 3.12 environment with curl, libgomp and libexpat. Install a CPU PyTorch wheel first on Linux to avoid GPU packages. The app itself does not require training dependencies. Specialist libraries include scikit-learn (BSD), LightGBM (MIT), PyTorch (BSD-style) and MLflow (Apache 2.0).

```sh
pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt -r requirements-research.txt
python -m research.fetch
python -m research.bench
python -m research.deep
python -m research.temporal
python -m research.publish
python -m research.predict Mekong_1248200
python -m research.track
```

Keep the checked-in split frozen. Replaying writes new timings and model files. Use a separate branch for new experiments. The temporal task uses the frozen JSON. Running `python -m research.japan` refreshes the network sample and may change its checksum. The [registry](results/registry.json) pins LightGBM weights. Set WATER_MODEL=threshold to force the fallback. MLflow replays seven saved experiments into experiments.db. Install full MLflow for the optional UI and run `mlflow ui --backend-store-uri sqlite:///experiments.db`. The [five notebooks](notebooks/) target free Colab or Kaggle sessions with internet enabled. They have not been run on those hosted services.

[Two-minute demo and interview preparation](docs/interview.md) · [Checkpoint log](PROGRESS.md)

## 日本語概要

水田の中干し申告と衛星観測、降雨、写真を照合し、根拠を示した草案を担当者が確認できるシステムです。公開洪水データの水域判定では、F1 が固定しきい値の0.721からLightGBMの0.760に向上しましたが、地域差が大きく、日本の水田での中干し精度は未検証です。新潟の実測値は後方散乱の予測に使用しました。排出削減量は教育用の推計で、公式なJ-クレジット認証ではありません。

**Demo scope.** The seed creates one fictional Niigata Plain project, four farmers, twenty synthetic footprints and two seasons (2025 and 2026). Satellite and weather readings for these fields come from labelled fixtures. The default educational model estimates emissions. Actual credit issuance requires the approved methodology, monitoring evidence and independent review.

## Quick start

With Docker Engine and Compose v2 installed, copy `.env.example` to `.env` in this directory, then choose one:

- **Demo:** set `DEMO_AUTH=1`. Fictional fields are added and there is no sign-in.
- **Real use:** keep `DEMO_AUTH=0`, set `AUTH_SECRET` (at least 32 random characters) and change `POSTGRES_PASSWORD`, also inside `DATABASE_URL`. The API refuses to start without them, and no fictional fields are added.

```sh
docker compose up --build
```

Open [the dashboard](http://127.0.0.1:8080) or [the mobile farmer view](http://127.0.0.1:8080/farmer). PostgreSQL is the application database. Compose waits for database health before starting the API. PostgreSQL applies `POSTGRES_PASSWORD` only when its volume is first created. The frontend proxies requests to FastAPI. Only the frontend port is published, on loopback. Stop with `docker compose down`. Named volumes preserve records and photographs.

**Sign-in.** Every API route needs a signed-in account. Create one (passwords: at least 10 characters):

```sh
docker compose exec api python -m greencarbon.auth add aggregator --role aggregator
docker compose exec api python -m greencarbon.auth add farmer-1 --role farmer   # farmer-1 … farmer-4
```

A farmer account's name must be a seeded farmer id; it sees only that farmer's fields. Create at least two aggregator accounts: the person who prepares a report cannot approve it. For real use, put an HTTPS proxy in front of port 8080 and back up the `postgres_data` and `photos` volumes.

The demo opens in Japanese for the 2026 season. Select **EN** for English. Try **Field detail → N-02** for a declaration contradicted by synthetic flooded observations. In the farmer role, select a date within the May–September season when exercising historical examples. The default editable action date is today in Japan.

### Local development (PostgreSQL in Docker, API and frontend on your machine)

Use **Python 3.12**, **Node 20.19+** and npm. PowerShell:

```powershell
docker compose up -d db                 # only PostgreSQL, on 127.0.0.1:5432
Copy-Item .env.example .env             # .env is gitignored; DATABASE_URL matches the db service
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m greencarbon.seed
python -m greencarbon.auth add aggregator --role aggregator   # asks for a password
npm --prefix frontend ci
python tasks.py dev                     # API on :8000 and Vite on :5173
```

On Linux/macOS use `cp .env.example .env`, `python3.12 -m venv .venv` and `source .venv/bin/activate`. If port 5432 is taken by another PostgreSQL, set `POSTGRES_PORT` and the port in `DATABASE_URL` in `.env`. The app reads `.env` itself; real environment variables win. Open [Vite](http://127.0.0.1:5173) and [the API schema](http://127.0.0.1:8000/openapi.json). The frontend calls the same origin under `/api`; Vite proxies to `API_URL` (default loopback port 8000).

Satellite and weather data are always fetched before a database transaction opens (from the disk cache when possible); each write is one short transaction. **Board → Recheck satellite evidence** runs as a background job with one transaction per field; `POST /mrv/recheck` returns a job id and `GET /mrv/jobs/{id}` reports `done`, `failed` and `total`.

### Models, documents and migration

Start host Ollama with existing `qwen3` and `bge-m3` models for chat and embeddings. Set `GREEN_CARBON_CHAT_MODEL=qwen3:4b` to select that tag. Set `OLLAMA_HOST` to the locally reachable model service, defaulting to loopback for native runs and `host.docker.internal` in Compose. For container access, the host Ollama service must accept connections from the container network. Optional photo classification requires `ENABLE_PHOTO_VISION=1` and an installed vision model (`VISION_MODEL=qwen2.5vl` by default). The app does not pull models.

Place text-bearing methodology PDFs in `data/docs/` and polygon files in `data/polygons/` yourself. Empty directories are supported. Document filenames and one-based page numbers accompany extracted passages. RAG vectors are stored in PostgreSQL. For local retrieval calibration, create a UTF-8 CSV with columns `question,file,page` and run `python -m scripts.eval_rag labels.csv --thresholds 0.4 0.55 0.7`. Each row supplies your expected file and page. The evaluation needs local PDFs and Ollama.

```sh
python -m greencarbon.migrate path/to/old/fields.db
python -m greencarbon.polygons data/polygons/local.geojson
python -m greencarbon.seed
python -m greencarbon.weather
```

Migration opens the original SQLite store read-only and inserts missing field-season records into the configured PostgreSQL database in one transaction. Repeating migration or seeding preserves existing declarations and avoids duplicates. Legacy CSV input remains usable through **Reports → Field data import**. These records belong to the `imports` project. Manually supplied GeoJSON or zipped shapefile layers must use WGS84 longitude/latitude. Supply one layer per archive, including .shp, .shx and .dbf. The importer tries the exact field ID, then unambiguous point containment. A point-only field gets a flagged approximate square. Live satellite verification requires a supplied boundary for a non-synthetic field.

A changed boundary withdraws the field's inclusion in every season, marks its evidence for a new check and blocks reports prepared before the change. The old boundary stays in the audit log. Run **Re-check**, then include the field again. Importing an identical boundary changes nothing.

The daily advisor runs inside the API at **06:00 Asia/Tokyo** (APScheduler), on by default; set `ADVISOR_SCHEDULE=0` to switch it off. With several API workers, a PostgreSQL advisory lock (`pg_try_advisory_lock`) plus a per-day job record make it run once. `python -m greencarbon.weather` runs it by hand. An optional `ADVISOR_WEBHOOK_URL` accepts `https` hosts listed in `ADVISOR_WEBHOOK_ALLOWLIST` (comma-separated) and localhost. Delivery uses a 10 s timeout and one retry, logs failures without stopping the advisor, and records each attempt in the audit log (scheme and host only, since webhook paths often hold secrets). Delivery is off by default. The weather API provides modeled recent precipitation and forecasts, not field-gauge measurements.

## Architecture

```mermaid
flowchart LR
    A[Farmer and aggregator React views] -->|typed API / Bearer token| B[FastAPI]
    A -->|pale tiles| G[GSI]
    B --> P[(PostgreSQL)]
    B --> C[Project methodology and shared-factor simulation]
    B --> S[Satellite and weather adapters]
    S --> F[Synthetic fixtures or disk cache]
    S --> M[Planetary Computer / Open-Meteo]
    B --> E[EXIF and thumbnail processing]
    E --> L[Private photo volume]
    B --> O[Local Ollama tools and PDF search]
    O --> P
    B --> R[Excel and PDF drafts on demand]
```

SQLAlchemy Core defines projects, farmers, fields, seasons, drainage declarations, evidence, verification results, alerts, audit events and document chunks. Declaration/evidence/status changes record actor, UTC timestamp and before/after payload in the same transaction. Geometry is GeoJSON in PostgreSQL JSON columns. Shapely handles footprint checks without requiring a PostGIS installation.

## Working with the evidence

| View | Review workflow | Screenshot |
| --- | --- | --- |
| Overview | Portfolio estimate and interval, field count, verification percentage, open alerts, monthly allocation and ranking | ![Overview](docs/screenshots/overview.png) |
| Map | GSI pale tiles, status polygons with a legend, filters and a field summary panel | ![Map](docs/screenshots/map.png) |
| Field detail | Declaration and detected windows, orbit used, VV/VH, rain, photo markers, evidence, formula and audit history | ![Field detail](docs/screenshots/field-detail.png) |
| Advisor | Rain/refill warnings, approaching starts, short plans, target dates and acknowledgement | ![Advisor](docs/screenshots/advisor.png) |
| Review board | Pipeline columns per status, filters, background re-check with progress, inclusion decisions and the project audit | ![Board](docs/screenshots/board.png) |
| Reports | Project-season draft, all-project annual calculation export and validated field entry | ![Reports](docs/screenshots/reports.png) |
| Assistant | Tool calls and citation chips with filename and page | ![Assistant](docs/screenshots/assistant.png) |
| Farmer | Owned plots, editable start/end dates, photo upload, voice preview and explicit confirmation | ![Farmer](docs/screenshots/farmer.png) ![Farmer on mobile](docs/screenshots/farmer-mobile.png) |

Regenerate the images with `npm --prefix frontend run screenshots` (seeds the offline demo, light mode, installed Chrome).

### Satellite verification

The live adapter spatially and temporally filters the Planetary Computer **sentinel-1-rtc** collection, signs its own returned collection assets, transforms the field geometry into the raster CRS, masks VV/VH, keeps jointly valid positive pixels and computes median backscatter in dB. It stores scene IDs, days, medians, valid counts, provenance and skip reasons. Acquisition windows and field geometry key a disk cache of scene summaries. Delete the relevant cache entry to refresh an ongoing season. Synthetic cases never query STAC.

Scenes are grouped by orbit direction and relative orbit (`sat:orbit_state`, `sat:relative_orbit`); detection uses the orbit with the most valid scenes, the orbit is stored with each scene, and Field detail shows which orbit was used. VV below the provisional threshold is classified as flooded. The detector looks for flooded → consecutive dry observations → flooded. The first and last dry observations bound the observed dry portion. The adjacent wet observations provide separate uncertainty brackets for the declared start and end. A supported pair of transitions gives **verified**. Contradictory wet observations inside a bracketed declaration give **suspicious**. Enough valid scenes with no contradiction, but declared dates outside every detected window, give **unconfirmed**, with the gap in the reason (for example `Detected dry window 06-20 to 06-29; declared 06-18 to 07-03`). **insufficient** means only too few valid scenes. Method eligibility is evaluated separately; a short extension appears as **ineligible** in the board.

Observations typically arrive about **6–12 days** apart. **10 m** pixels are noisy for small fields. Canopy growth can raise backscatter independently of drainage. This is supporting evidence, not proof. Cached/fixture tests exercise shape masking and dB conversion without downloading imagery.

### Photo, farmer and aggregator decisions

Original JPEG/PNG content stays in the private photo volume. DateTaken and EXIF GPS are checked against declared dates and a footprint buffered in a local metric UTM projection. GPS-free thumbnails can be viewed by the owning farmer or aggregator. Missing metadata yields **unverifiable**. A GPS/date conflict flags the combined record as suspicious. A consistent photo corroborates the satellite result and cannot independently promote an insufficient record. Optional structured vision output is advisory.

Farmer actions are scoped to the signed-in farmer's own fields. A new start clears the old end and reopens the declaration. Dates cannot be in the future, and a farmer may correct a declaration once; after that an aggregator must change it. Farmers do not see the satellite result, so they cannot adjust dates to fit it. Date edits trigger re-evaluation, including existing photo metadata, and invalidate prior inclusion. Voice uses Japanese on-device Web Speech when available; text entry handles other browsers. A local model proposes a schema-validated field, action and date. A separate confirmation writes the declaration. Sign-in (`greencarbon/auth.py`): passwords are stored as bcrypt hashes; a login returns a JWT that holds only the account id and expires after 8 hours; the role is read from the `users` table on every request, so removing an account ends its access at once. Changing a password signs out existing sessions. Five wrong passwords from one address lock that account for that address for 15 minutes, and the error never says whether the name or the password was wrong. The browser keeps the token for the tab only (`sessionStorage`). Field uploads, results, reports, the audit log and the assistant are aggregator-only. `DEMO_AUTH=1` restores the old demo role switcher for local demos, screenshots and tests.

Rain may refill a field. The advisor recommends checking outlets and shows how many days a short plan lacks. It avoids an invented conversion between rainfall and extra drain days. Synthetic weather is a historical scenario viewed as of June 17 in each seeded season. The daily CLI uses the current Japan date. Acknowledgements persist for unchanged warnings. Report inclusion is a separate aggregator action for eligible verified fields. Draft rows include the full register and each inclusion stage so excluded fields remain inspectable.

### Methods and uncertainty

`projects.methodology` selects the implementation. **simplified_ipcc / educational-1.0** is active. **jcredit_nakaboshi** has an explicit unavailable implementation and empty source-dependent parameters. `POST /mrv/projects/{id}/methodology` refuses it with HTTP 409 until the implementation exists; a project already set to it still loads, with no estimate and the label “J-Credit methodology: pending source PDF”. The official methodology PDF was absent during development. Adding a PDF enables local document retrieval; activating an official calculation still requires reviewed page-cited implementation, ranges and worked examples.

```text
daily_EF = EF_c × SF_w × SF_o
baseline_days = mean(previous two drainage durations)
baseline_CH4 = daily_EF × area_ha × (season_days − baseline_days)
project_CH4  = daily_EF × area_ha × (season_days − declared_drainage_days)
eligible reduction_tCO2e = (baseline_CH4 − project_CH4) × GWP_CH4 / 1,000
```

The worked test fixture uses 2 ha, a 100-day season, historical drainage of 7 days, project drainage of 14 days, EF_c of 1.30, both scaling factors of 1 and GWP of 28. Baseline emissions are 241.8 kg CH₄, project emissions are 223.6 kg CH₄, and the reduction is **18.2 kg CH₄ or 0.5096 t CO₂e**. Inclusive dates and the tail of the drainage period determine monthly allocation. Half-day baselines keep their fractional day. Ineligible declarations receive zero reduction. An optional maximum-of-two baseline is a sensitivity scenario.

The deterministic value is central. With the shipped configuration **only EF_c varies**. Each of 1,000 seeded runs uses the same triangular factor draw across all fields, preserving shared uncertainty in the total. SF_w stays fixed at one. The interval uses the 2.5th and 97.5th percentiles. The exports identify varying factors, methodology/version and source assumptions. The provisional factors estimate an educational scenario; they do not establish credit eligibility.

### Assistant decisions

The model chooses among six data tools and document search. Unsupported numeric answers fall back to readable tool-derived text. Numbers are compared by value: an answer number passes if it equals a tool number rounded to the decimals shown (11.893 matches 11.8932408); years from the question and ranking positions are also accepted. Invalid tool arguments go back to the model as “Invalid arguments: <field>, retry”. Only connection or Ollama errors report the local AI as unavailable; any other failure is logged and answered with a neutral “could not answer this question”. Methodology answers request short extractive claims with a citation per claim. Unsupported summaries fall back to quoted passages. Empty retrieval returns “not found in the documents”. Chunking uses Japanese-compatible character windows with page provenance and content-hash invalidation. The grounding checks do not establish scientific validity.

## Data sources and attribution

- Sentinel-1 data are distributed under the Copernicus Sentinel data terms. Identify the acquisition year and acknowledge Copernicus Sentinel data and the Planetary Computer RTC product when using actual assets. The synthetic seed has no satellite acquisitions. [Planetary Computer Sentinel-1 RTC](https://planetarycomputer.microsoft.com/dataset/sentinel-1-rtc)
- Attribute Open-Meteo and applicable underlying providers for precipitation data. Data attribution and API access terms are separate; review the applicable plan for commercial aggregator use. [Open-Meteo terms and attribution](https://open-meteo.com/en/terms)
- The map displays **地理院タイル** attribution for GSI pale tiles. Review GSI usage conditions, including any source-specific restrictions, before redistributing map imagery. [GSI tile list and conditions](https://maps.gsi.go.jp/development/ichiran.html)
- Attribute the Ministry of Agriculture, Forestry and Fisheries for manually supplied **筆ポリゴン** and retain the licence and edition metadata accompanying your download. No MAFF polygons are bundled. [MAFF field polygon information](https://www.maff.go.jp/j/tokei/porigon/)

## Testing and reproducibility

```sh
python -m pytest -q
npm --prefix frontend run lint
npm --prefix frontend test
python tasks.py build
python tasks.py test
```

The browser test uses an already installed Chrome (or set `CHROME_CHANNEL=msedge`), a disposable seeded backend, mocked Ollama and blocked external browser requests. Vitest (Testing Library, API mocked) covers Overview KPIs and empty state, Map filtering and map-failure fallback, Field detail, Board re-check progress, Farmer start/end and voice confirmation, Assistant citation chips and the ja/en switch. The default pytest and browser fixtures use temporary SQLite files for offline portability. Tests marked `postgres` repeat the store, workflow, API, advisor and transaction tests against `DATABASE_URL` when it is set; they drop and recreate all tables, so they only run against a database whose name contains `test` (for example `.../green_carbon_test`). To exercise PostgreSQL in the browser test, set **MRV_TEST_DATABASE_URL** to a dedicated expendable PostgreSQL database. This test seeds its target. Application project data and document vectors default to PostgreSQL. Annual exports, report text, number grounding, EXIF, polygon matching, transactional audits, local raster masks, provider caching and ownership have offline tests. The official worked-example test is explicitly skipped pending the PDF.

## Limitations and verification register

Three things rest on trust and need a site visit or documents: past drainage days are self-reported, photo EXIF time and location can be forged, and a re-encoded copy of a photo is not recognised as a reuse. One installation serves one organisation: every aggregator sees every project.

Synthetic demo data, a single threshold classifier, modeled precipitation, approximate coordinate-only boundaries and incomplete EXIF limit inference. The status describes consistency with available evidence. Sign-in has no password reset, sign-up page or multi-factor step; accounts are created on the command line, and the login lockout is kept in memory per API process. Monitoring reports say **draft, not an official submission**. Official ranges, monitoring requirements and worked examples need independent source review. The application does not issue or sell credits.

The full register below mirrors `config/constants.yaml`. Each provisional item is marked **VERIFY**. Empty official parameters deliberately have no numeric substitute.

| Setting | Default | Unit | Low / high | Source |
| --- | --- | --- | --- | --- |
| `ef_c` | 1.19 | kg CH4/ha/day | 0.8 / 1.76 | VERIFY: IPCC 2019 Refinement Vol. 4 Ch. 5 Table 5.11 global default and bounds; check regional applicability. |
| `sf_w` | 1 | ratio | 1 / 1 | VERIFY: IPCC reference continuously flooded regime; fixed reference multiplier for this flooded-day model. Check regime and range. |
| `sf_o` | 1 | ratio | 1 / 1 | User specification: default reference case without organic amendments. |
| `gwp_ch4` | 28 | kg CO2e/kg CH4 | 28 / 28 | VERIFY: IPCC AR5 WG I Table 8.7, 100-year GWP without climate-carbon feedback; confirm accounting convention. |
| `kg_per_t` | 1000 | kg/t | 1000 / 1000 | SI metric tonne definition. |
| `eligibility_days` | 7 | days | 7 / 7 | VERIFY against J-Credit methodology: demonstration threshold, eligibility conditions and applicable methodology version. |
| `baseline_method` | average | method | average / average | User specification: mean of the two previous seasons; optional maximum is a sensitivity scenario. |
| `max_area` | 100 | ha | 100 / 100 | Demo input policy; maximum area per field. |
| `season_open` | 03-01 | MM-DD | 03-01 / 03-01 | Demo input policy for a single Japanese rice season. |
| `season_close` | 11-30 | MM-DD | 11-30 / 11-30 | Demo input policy for a single Japanese rice season. |
| `latitude` | 33 | degrees north | 20 / 46 | Approximate Japan bounding rectangle for input screening; low and high are enforced. |
| `longitude` | 138 | degrees east | 122 / 154 | Approximate Japan bounding rectangle for input screening; low and high are enforced. |
| `runs` | 1000 | draws | 1000 / 1000 | User specification. |
| `seed` | 42 | integer | 42 / 42 | Reproducible demonstration seed. |
| `interval_low_pct` | 2.5 | percent | 2.5 / 2.5 | Requested interval |
| `interval_high_pct` | 97.5 | percent | 97.5 / 97.5 | Requested interval |
| `rag_threshold` | 0.55 | cosine | 0.55 / 0.55 | VERIFY: tune on local labelled PDF questions |
| `rag_top_k` | 3 | chunks | 3 / 3 | Retrieval display choice |
| `point_buffer_deg` | 0.0004 | degrees | 0.0004 / 0.0004 | Display fallback only. Approximate square around a point. |
| `vv_threshold_db` | -16 | dB | -16 / -16 | VERIFY: synthetic demo split only. Calibrate locally with labelled scenes. |
| `min_pixels` | 5 | pixels | 5 / 5 | VERIFY: demonstration minimum paired valid pixels; evaluate for field size. |
| `min_scenes` | 3 | scenes | 3 / 3 | VERIFY: demonstration coverage guard; calibrate with field observations. |
| `heavy_rain_mm` | 20 | mm/day | 20 / 20 | VERIFY: illustrative refill warning threshold, not agronomic guidance. |
| `start_reminder_days` | 3 | days | 3 / 3 | Demo reminder preference |
| `weather_cache_hours` | 1 | hours | 1 / 1 | Requested cache lifetime |
| `jcredit_method_id` | pending | pending source | pending / pending | VERIFY: supply methodology PDF and cite exact page for method_id |
| `jcredit_version` | pending | pending source | pending / pending | VERIFY: supply methodology PDF and cite exact page for version |
| `jcredit_regional_factors` | pending | pending source | pending / pending | VERIFY: supply methodology PDF and cite exact page for regional_factors |
| `jcredit_baseline_rule` | pending | pending source | pending / pending | VERIFY: supply methodology PDF and cite exact page for baseline_rule |
| `jcredit_eligibility_rule` | pending | pending source | pending / pending | VERIFY: supply methodology PDF and cite exact page for eligibility_rule |
| `jcredit_monitoring` | pending | pending source | pending / pending | VERIFY: supply methodology PDF and cite exact page for monitoring |
| `jcredit_official_ranges` | pending | pending source | pending / pending | VERIFY: supply methodology PDF and cite exact page for official_ranges |
| `photo_buffer_m` | 15 | m | 15 / 15 | VERIFY: demo GPS tolerance, evaluate against device precision and boundary accuracy. |

## Review notes

Intentional test updates cover the split percentile keys, readable numeric fallbacks, model-selected document retrieval, explicit empty retrieval and source-to-target migration. The original 15-field CSV remains available as a legacy import fixture; the advanced seed is separate. The browser uses local Japanese font assets, a typed OpenAPI workspace client, a portable WebAssembly Rollup parser, role-scoped queries and on-demand exports. Technical dependency warnings and bundle-size notices do not change the model output.
