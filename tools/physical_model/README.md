# Physical Model Development Tools

These commands support local, consented activity-data research. They are tracked
for reproducibility but are not imported or exposed by the MVP Streamlit runtime.

Raw activity streams, manifests, replay results, and checksums must remain outside
the repository. Never commit athlete data.

## Workflow

1. Fetch and classify one consenting user's activity summaries. Pass the
   application user UUID explicitly; tools never infer the most recent user:

   ```bash
   .venv/bin/python tools/physical_model/build_activity_manifest.py \
     --user-id APPLICATION_USER_UUID \
     --days 365 \
     --output /local/path/activity_manifest.csv
   ```
2. Fetch eligible aligned streams in rate-limit-aware batches:

   ```bash
   .venv/bin/python tools/physical_model/fetch_activity_streams.py \
     --user-id APPLICATION_USER_UUID \
     --manifest /local/path/activity_manifest.csv \
     --output /local/path/raw_archive_manifest.csv \
     --raw-directory /local/path/activity_streams
   ```

   Raw archival is mandatory. The checkpoint manifest records each compressed
   file's path, byte count, and SHA-256 checksum so interrupted pulls can resume
   without discarding previously fetched streams.

3. Replay archived rides without further API calls:

   ```bash
   .venv/bin/python tools/physical_model/evaluate_activity_streams.py \
     --archive-manifest /local/path/raw_archive_manifest.csv \
     --output /local/path/replay_results.csv
   ```

4. Build stop-free analysis segments:

   ```bash
   .venv/bin/python tools/physical_model/build_activity_segments.py \
     --archive-manifest /local/path/raw_archive_manifest.csv \
     --output /local/path/clean_activity_segments.csv
   ```

The full-activity pull remains local development infrastructure for the MVP.

**Frozen earlier-year comparison v1:** Reference winds at nominal 10 m are
source data only. Compare calm to projected 2 m wind (neutral profile, 0.03 m
roughness) at fixed 1.225 kg/m³, identical recorded power, 40 m corrected grade
and unchanged research rider parameters. No tuning, density change, or missing
wind substitution. Select the first three chronological default clean segments
per eligible earlier-year ride, before weather matching or replay. First offline
batch: October 2025, the overlapping public station-cache month. Require full
wind coverage and identical modeled intervals, at least 90% observed time
coverage and no solver failures in both runs. Report exclusions. Primary score
is the sum of absolute speed error times measured interval duration (meters),
divided by included seconds for cross-segment comparison. Pool intervals
within ride, then weight rides equally. Also sum absolute *interval* timing
errors; signed finish error is diagnostic only. Split interval diagnostics by
grade (down below -1%, up above +1%) and 2 m longitudinal wind (head/tail
beyond ±1 m/s). Recorded power tests physics, not optimal strategy. A pacing
test must compare plans under identical realized wind and physiological limits;
neither rider behavior nor a lower replay error establishes optimality.

### Synthetic pacing-plan comparison

Run `.venv/bin/python -m tools.physical_model.plan_comparison` from the
repository root to print a JSON report for four artificial courses. The
out-and-back uses a 3 m/s headwind outbound and a 6 m/s tailwind inbound;
the field is intentionally spatially varying. No provider or ride data is
used. `compare_plans` also accepts per-segment distance (m), decimal gradient
and clockwise-from-north bearing, plus scalar or per-segment meteorological
wind-from direction and **2 m** wind speed (m/s) for forecast and realization.

Both plans use identical CP, W', rider physics, power bounds and minimum
finish reserve. A research-only SLSQP search minimizes segment-model time
using the existing optimizer's steady-state speed and W' kernels, without
the production optimizer's grade-monotonic pacing constraint. This is a
local numerical search, not proof of global optimality; no production defaults
change. Plans are optimized separately under calm and forecast conditions,
then replayed *unchanged* under realized wind. W' can be exhausted if the
forecast is wrong, or even in a headwind for the calm plan. The report shows
the raw time difference but sets `same_budget_gain_s` to null unless both
fixed plans meet the reserve and nonnegative W' throughout the realized ride.
Both plans share limits; they need not consume exactly equal W' or energy.

Movement bins use realized longitudinal wind (head below -1 m/s, tail above
1 m/s, otherwise cross/low longitudinal wind) and grade (climb above 1%,
descent below -1%, otherwise flat). Crosswind effects on CdA are not modeled.
Cue reversals compare the sign of forecast-plan minus calm-plan power with
the sign after **replanning** for each perturbed realized field; both changes
must exceed the report's watt threshold. Fixed powers cannot reverse on their
own. The same scenarios also replay the original fixed plans and report their
feasibility. The six cases vary wind speed by ±30%, direction by ±30°, and
two combinations; they are illustrative, not a probability distribution.

**Benchmark suitability:** The frozen stress windows are diagnostics, not
CdA/Crr calibration data. Run `screen_benchmarks.py --lock-dir LOCK
--weather-report REPORT --output NEW_PRIVATE_CSV` to audit development windows
before looking at residuals. The initial screen requires at least 120 moving
seconds; positive distance and uninterrupted measurements (no gap over 5 s);
time-weighted power CV <=15% and zero power <=1% of time; no 50 m average
grade below -4% or above +5%; net displacement >=95% of path length and no
turn over 30 degrees between adjacent roughly 25 m displacements. These are
provisional screening thresholds, not evidence of braking, pavement or wind
exposure. A pass **still requires independent surface and exposure review**.
Never use a mixed or sheltered example to set universal road defaults.

`--activity-id ID` additionally screens fixed 180 s windows on one locked
development ride, *not* Strava segments. For an exact effort, add
`--activity-detail LOCAL_JSON --segment-id ID`, or run the separate local-only
Streamlit utility in the configured development OAuth environment:

```bash
.venv/bin/python -m streamlit run tools/physical_model/compare_authenticated_effort.py \
  --server.address localhost --server.port 8501 -- \
  --lock-dir LOCK --weather-report REPORT --output NEW_PRIVATE_CSV \
  --activity-id ACTIVITY_ID --segment-id SEGMENT_ID
```

Use the port/host of your registered local callback. Sign in, then click
**Fetch my effort and compare**. No UUID or token needs to be copied. This
requests one activity's effort metadata, checks the connected athlete, exact
segment ID, stream indices and elapsed/start times, and replays *every* matching
effort even if it fails the screen. It does not refetch streams, overwrite the
lock, or infer intervals from GPS proximity. The local CSV keeps exclusions,
coverage and solver failures; compare accuracy only on identical nonempty
interval masks. A low-coverage result is not full TT elapsed time.

Its purpose is to improve and validate universal physics across consented rider
datasets. Rider-specific calibration should remain a separate overlay and must
not silently redefine universal defaults.

## Grade Quality and Locked Cohorts (Workstream A)

This batch is entirely offline. It adds no weather/surface provider, performs no
parameter fitting, and does not change CdA or Crr. New production `Course`
inputs now use the same validated 40 m elevation/interval-grade kernel as replay
(`app/grade.py`). Loaded `skip_processing=True` courses are preserved byte-for-byte;
they are not silently reprocessed. Use `grade_method="legacy"` for historical
point-count processing comparisons. `gradient_window_distance` remains a
half-width override, defaulting to 20 m for distance and 50 m for legacy.
The existing production gradient display clamp remains, with unclipped
interval grade retained as `gradient_unclipped`.

### Freeze before comparing windows

Verify the preserved archive/result/catalog checksum manifests first. The lock
command also verifies every completed raw stream against its SHA-256 manifest:

```bash
.venv/bin/python tools/physical_model/grade_cohorts.py lock \
  --segments /local/path/clean_activity_segments.csv \
  --moderate-cohort /local/path/moderate_mixed_cohort_60.csv \
  --stress-examples /local/path/mixed_segment_summary.csv \
  --archive-manifest /local/path/raw_archive_manifest.csv \
  --stream-checksums /local/path/strava_activity_stream_checksums.sha256 \
  --output-dir /local/path/grade_cohorts_locked
```

The supplied moderate membership and source CSV bytes are preserved, not
reselected. The disjoint sensor-stress cohort preserves the supplied extreme
examples and adds the top 60 segments by raw grade standard deviation (>6%,
at least 1,500 m and 180 s), breaking ties by activity/segment keys. Neither
selection uses candidate model outcomes.

`lock.json` hashes cohort membership, copied source CSVs, the archive manifest
and route groups. Raw streams are referenced, never copied, refetched or
overwritten. Existing lock and experiment directories cannot be overwritten.

Whole activities are grouped by coarse GPS footprints before a deterministic
60/20/20 training/validation/holdout split. Similar footprints and transitive
matches stay together (Jaccard >=0.75, or containment >=0.9 with size ratio
>=0.6, on 0.01-degree cells). This conservative heuristic needs review before
calibration: it is not map matching or proof of route independence. Supply
`--route-groups /local/path/route_groups.csv` with `activity_id,route_group` for
reviewed assignments covering every completed archived activity **before**
locking. Small group counts can make balanced splits impossible. Once frozen,
do not reshuffle to improve metrics.

### Manual local context

Edit the generated `annotations.csv`; it is intentionally outside the immutable
lock. Every locked `(activity_id, segment_number)` must appear exactly once.
Fields:

| Field | Allowed values / meaning |
|---|---|
| `weather_cohort` | `calm`, `moderate`, `adverse`, `unknown` |
| `surface_cohort` | `paved`, `rough_paved`, `gravel`, `trail`, `mixed`, `unknown` |
| `annotation_source` | Nonempty provenance, initially `unannotated` |
| `confidence` | `high`, `medium`, `low`, `unknown` |
| `notes` | Optional local explanation / uncertainty |

Known classifications require a source and explicit confidence. Surface
annotations are per clean segment; a road bike or ride title does not prove a
segment is paved. Leave uncertain segments `unknown`; use `mixed` for unresolved
known transitions. Unknown/mixed surfaces and adverse weather must not establish
universal paved-road constants. These classes are local annotations, not provider
inferences; future enrichment must preserve manual provenance and priority.

### Replay and inspect paired maps/plots

```bash
.venv/bin/python tools/physical_model/grade_cohorts.py evaluate \
  --lock-dir /local/path/grade_cohorts_locked \
  --annotations /local/path/grade_cohorts_locked/annotations.csv \
  --output-dir /local/path/grade_quality_report

cd /local/path/grade_quality_report
shasum -a 256 -c checksums.sha256
```

Evaluation rechecks locked files and selected raw streams, snapshots annotations,
and leaves holdout activities unopened. It evaluates raw Strava grade and
20/40/75/100 m candidate windows through both existing replay kernels. Assumptions
remain 88.5 kg, CdA 0.32, Crr 0.004, rotational mass 1.5 kg, integration step
0.25 s, zero wind, and existing density behavior.

Grade processing uses an evenly spaced distance grid (spacing <=1 m), a
centered half-window elevation median, a centered full-window quadratic
Savitzky-Golay elevation filter, and interval rise/run. Smoothing never bridges
stops, nonfinite elevation, nonpositive/>3 s time steps, negative/>100 m distance
steps or implied distance speed >40 m/s. Repeated distances are collapsed by
median elevation for smoothing; zero-distance samples use a local centered
grade and contribute no climbing work. Short blocks shorten the polynomial
window; blocks shorter than 2 m remain explicitly unavailable. Raw
`grade_smooth` is retained unchanged for diagnostics. No hard grade clipping or
physics fallback disguises failures.

Review flags identify:
- Implausible grade: raw magnitude >25% or raw/corrected disagreement >15 points.
- Excessive oscillation: at least three >5-point grade-change reversals within
  a centered 100 m neighbourhood.
- Altitude discontinuity: >10 m elevation change with >50% point rise/run.
- GPS/distance jump: negative/>100 m distance step or implied speed >40 m/s.

Flags are evidence for review, not automatic surface/weather classification.
`grade_diagnostics.csv` reports flags, corrected coverage and raw/corrected peaks.
`segment_metrics.csv` retains errors, coverage and failures for every window.
`stratified_metrics.csv` averages segments within activities, then weights
activities equally within split/weather/surface/cohort strata.
`window_comparisons.csv` applies predeclared research non-regression gates:
speed MAE increase <=max(2%, 0.02 m/s), absolute time error increase <=0.5
percentage points, coverage loss <=0.5 points, and no additional failures.
Stress improvement also requires lower speed MAE; passing non-regression alone
does not establish an accuracy improvement or permit universal-default changes.

The local HTML report leads with representative paired speed/power/grade/error
plots and maps; numerical tables are expandable. Selection uses baseline
powered-sample momentum-vs-steady improvement quartiles, the worst 40 m
regression (or worst case), and adverse-weather / mixed-or-unknown-surface
examples. The representative candidate is fixed at 40 m, not selected by best
outcome. Maps show the segment, start/finish, direction arrows, surrounding route
and a separate full-activity side panel. Notes and legends are outside map/line
axes. They use offline GPS traces with **no basemap, provider,
tile requests or external assets**. Full-route endpoint neighbourhoods are
masked, but evaluated segments remain exact: **reports are private and local,
not shareable exports**. Any future basemap needs attribution and explicit
privacy review.

`experiment.json` records the lock hash, annotation snapshot hash, assumptions,
dependency versions, code hashes and unopened holdout count.
`checksums.sha256` covers every report/output file. Preserve failed experiments
as evidence; never replace the locked cohort or open holdout to pick a window.

## Weather Evaluation Foundation (Workstream B)

Branch `agents/physical-model-weather-wind` starts **stacked on Workstream A**.
A must merge before B can be promoted; these changes do not merge either branch.
The weather import and replay workflows are offline; an explicit separate
public US station downloader is described below. No Strava calls or route
uploads are made. Provider licensing and privacy review remain prerequisites
for any other acquisition or deployed use.

### Provider contract and provenance

The initial supported response format is Open-Meteo's historical ERA5 product:
0.25-degree (~25 km) spatial resolution, hourly UTC, 10 m wind, 2 m temperature/
humidity, surface pressure, precipitation and optional gusts. ERA5 is explicitly
selected rather than a changing best-match model. Reviewed provider references:

- https://open-meteo.com/en/docs/historical-weather-api
- https://open-meteo.com/en/terms

The free endpoint is noncommercial only; as reviewed on 2026-12-01 it permits
<10,000 calls/day, 5,000/hour and 600/minute. Commercial use needs a suitable
subscription. Data attribution is CC BY 4.0: Open-Meteo and ECMWF/Copernicus
ERA5. Do not assume the deployed application's use qualifies as noncommercial.
No provider credentials are required or stored by the importer.

Import an **already downloaded, authorized** raw response and its request:

```bash
.venv/bin/python tools/physical_model/weather_cache.py \
  --response /local/path/response.json \
  --request /local/path/request.json \
  --retrieved-at 2026-12-01T16:00:00Z \
  --cache-dir /local/path/weather_cache
```

The local request JSON must specify `latitude`, `longitude`, ISO `start_date`/
`end_date`, `models: "era5"`, `timezone: "UTC"`, `timeformat: "unixtime"`,
`wind_speed_unit: "ms"` and the following comma-separated `hourly` variables:
`wind_speed_10m,wind_direction_10m,wind_gusts_10m,temperature_2m,surface_pressure,relative_humidity_2m,precipitation`.
Request enough hours to bracket every activity sample, including UTC date
boundaries. Responses must match that request and use expected units.

Cache entries are keyed by canonical-request SHA-256 and finalized atomically.
The exact raw response, request, normalized hourly CSV, retrieval time, source
time span, grid resolution, model, provider elevation, attribution and checksums
are retained outside the repository. Identical reimports resume without
rewriting; changed successful responses and corrupt caches are rejected.
Nonoverlapping time batches at one grid location can be combined; overlapping
duplicate timestamps must be resolved explicitly, not silently replaced.

### Direction-aware replay

```bash
.venv/bin/python tools/physical_model/evaluate_weather.py \
  --lock-dir /local/path/grade_cohorts_locked \
  --annotations /local/path/grade_cohorts_locked/annotations.csv \
  --cache-dir /local/path/weather_cache \
  --output-dir /local/path/weather_evaluation
```

- Rechecks locked cohorts, cached weather and raw streams; keeps holdout closed.
- Uses the same 40 m grade kernel, rider parameters and recorded power.
- Converts meteorological **wind-from** direction into east/north air-flow
  vectors before interpolation. Incoming GPS intervals determine rider bearing.
- Interpolates vectors/temperature/pressure/humidity in time and uses
  inverse-distance-squared blending across grid locations. It refuses temporal
  extrapolation or bracketing gaps >2 hours and ignores grid points >50 km away.
- Retains wind vectors, speed/from-direction, crosswind, relative along-course
  air speed and source IDs. Only the along-course component affects drag; there
  is no speculative yaw/CdA behavior.
- Treats precipitation as the provider hour's preceding-hour accumulation, not
  an instantaneous interpolated rate; gust context uses the bracketing maximum.
- Computes moist-air density from surface pressure in Pa, temperature and RH.
  Surface pressure is not altitude-corrected twice. Missing density remains
  unavailable unless `--fallback-density 1.225` is explicitly supplied; every
  fallback sample is marked. Missing wind never becomes zero wind.
- Calls replay with weather explicitly enabled. Default application/replay paths
  retain their previous zero-wind/fixed-density behavior. Both steady and dynamic
  kernels use signed longitudinal relative-air drag, including a tailwind faster
  than the rider.

Outputs distinguish `baseline_full`, `baseline_matched`, `wind_only` and
`weather`. **Compare weather against baseline_matched**: it resets state on the
same missing-weather intervals, so lower coverage cannot masquerade as better
model accuracy. Coverage/failures and weather gaps remain in every summary.
No matching weather at all is an explicit error, with segment diagnostics saved.

Activity-weighted summaries are stratified by locked cohort, split, manual
weather, derived weather and surface. Derived labels (`calm` <3 m/s, moderate,
`strong_or_gusty` >=8 m/s wind or >=10 m/s gust, wet, mixed, unavailable) do not
overwrite manual annotations or establish paved-road eligibility.
Reports pair speed/power/grade/time-error/headwind plots with the separate
segment/whole-route maps. The speed panel overlays recorded elevation (meters
on the right axis) along the same distance axis. Weather plots show rider speed and headwind in mph;
the weather report's HTML summary also uses mph for speed MAE. Replay inputs
and machine-readable CSVs keep SI units.
White arrows show rider travel; amber arrows show
the direction the air flows (not meteorological wind-from). Arrow length is
illustrative, not wind magnitude. Up to three appear where wind is at least
0.2 m/s; missing and near-calm wind have no arrow. Selection uses baseline-error quartiles and the worst
weather regression/failure, not the best gains. Reports retain exact private
segment GPS and must remain local.

The default rider-height conversion (`--wind-height-m 2
--wind-roughness-m 0.03`) uses a neutral logarithmic mean-wind profile that scales
both east and north components by `ln(2/0.03) / ln(10/0.03)`, approximately
0.723, before projecting onto rider direction. The assumed reference height
is a nominal 10 m; actual station exposure and sensor heights can vary.
Two meters is a general near-surface approximation, not an exact bicycle
aerodynamic height. Roughness 0.03 m approximates open grass, not urban,
wooded, mountainous or locally sheltered terrain. Atmospheric stability,
displacement height and terrain-specific shelter are not modeled; do not
treat the adjustment as measured wind. The reference vectors and speed remain
in sample CSVs, and provenance records the factor and assumptions. Gusts
remain unadjusted reference observations used for stratification, not replay;
reference observations are not rider-wind scenarios. Reference:
[University of Reading logarithmic profile](https://www.met.reading.ac.uk/~marc/it/wind/interp/log_prof/).

Limitations: 10 m grid wind is not rider-height wind, local shelter, cornering
or gust timing; grid surface pressure reflects provider elevation. Cache source
times/resolution must accompany any claim. A small January station pilot did
not establish a measured improvement on the athlete archive.
Calm-paved and high-wind-paved acceptance gates require real authorized weather
cache inputs, confirmed surface annotations and activity-level validation.
Do not fit universal parameters from the current single-rider archive.

### Offline acquisition planning and coverage audit

```bash
.venv/bin/python tools/physical_model/plan_weather_acquisition.py \
  --lock-dir /local/path/grade_cohorts_locked \
  --annotations /local/path/grade_cohorts_locked/annotations.csv \
  --output-dir /local/path/weather_acquisition_audit
```

Optionally add `--cache-dir /local/path/weather_cache` to audit an existing
authorized cache through the same direction-aware interpolation as replay.
A supplied empty/corrupt cache is an error, not a no-cache fallback.

The planner verifies lock/source hashes and development stream hashes before
writing. It rejects whole-activity split overlap and never loads holdout
streams. It preserves manual annotations in a separate snapshot. Incoming
direction and density must both be available for a sample to count as covered;
no density fallback or invented zero wind is used.

Nearest 0.25-degree query anchors and hourly UTC date brackets are deduplicated
by grid-day. Consecutive days are batched into at most 14-day requests with seven
variables; missing dates are not bridged. These anchors do not guarantee the
provider's returned grid or actual coverage. Canonical keys are shared with the
immutable importer. `request_plan.csv` records exact cached-entry inventory,
**not** coverage or permission to replace partial entries. Equivalent caches
with different date ranges may already cover samples: use `segment_coverage.csv`,
not exact-key absence, to assess remaining demand.

`acquisition.json` explicitly reports `acquisition_blocked`, input availability,
counts, unopened holdout, hashes and remaining provider/privacy/budget gates.
`checksums.sha256` covers the audit and request files. No downloader, credential
lookup, scheduler or network operation is enabled. All files stay outside the
repository. **Grid/date demand can reveal private routes; do not send this plan
to providers.** A future acquisition path must use an approved public regional
or station-year bulk scope independent of private routes, with local matching.
Segment sample counts include overlapping cohort segments and are not unique
activity samples or independent validation evidence.

### Least-cost provider review (2026-12-01)

| Candidate | Verified cost/access boundary | Implementation and accuracy tradeoff |
|---|---|---|
| Meteostat station-year bulk CSV | Public dumps need no account/key; redistributed data permits commercial use under CC BY 4.0 with provider attribution. Cache requests and respect service availability. | Recommended first low-cost wind pilot: acquire approved public station-years, match locally. Requires a new importer, km/h conversion and per-field source provenance; dumps can substitute modeled values for missing observations. Station coverage is not yet measured. |
| Visual Crossing Timeline | Official documentation supports free commercial access; pricing lists 1,000 records/day and 1,000 records/query on Free. Shared application limits apply, not separate allowances per user/device. | Easy JSON HTTP API, but needs a separate importer and public non-route-derived acquisition scope. Hourly records consume quota; station/blended data is not fixed ERA5 resolution. |
| Open-Meteo historical ERA5 | Free service is noncommercial only. Commercial historical access requires Professional or higher, not Standard; confirm live subscription price before purchasing. | Lowest integration effort with the existing importer and fixed hourly/0.25-degree model. Seven-variable, <=14-day batches stay within the documented ordinary single-location call size; request count is not a billing quote. |

Meteostat `pres` and Visual Crossing `pressure` are **sea-level pressure**, not
surface pressure. Neither can be renamed into the ERA5 density input. A
wind-only pilot must explicitly report its density assumption; full density
validation needs a separately reviewed pressure/elevation treatment. Do not mix
station observations, modeled substitutes and ERA5 as if they were the same
source or silently fill unavailable wind.

Official references:
- Meteostat [bulk access](https://dev.meteostat.net/data/timeseries),
  [hourly source fields](https://dev.meteostat.net/data/timeseries/hourly),
  [parameters](https://dev.meteostat.net/parameters?g=hourly&d=1),
  [license](https://dev.meteostat.net/license) and [terms](https://dev.meteostat.net/terms).
- Visual Crossing [free commercial access](https://www.visualcrossing.com/resources/documentation/weather-api/free-weather-api-no-key/),
  [pricing/record limits](https://www.visualcrossing.com/weather-data-pricing/) and
  [pressure/wind definitions](https://www.visualcrossing.com/resources/documentation/weather-data/weather-data-documentation/).
- Open-Meteo [plan eligibility and call accounting](https://open-meteo.com/en/pricing)
  and [commercial-use terms](https://open-meteo.com/en/terms).

This review is not a purchased subscription, owner acceptance of terms, privacy
approval or proof of archive coverage. No athlete-derived API query was sent.

### Public US ASOS pilot

The simpler first US pilot uses the Iowa Environmental Mesonet's public
ASOS archive, rather than a paid API or the much larger HRRR model files.
The [IEM service](https://mesonet.agron.iastate.edu/api/) permits lawful
commercial use; its [ASOS API](https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?help)
requests at most 24 hours without station IDs and requires at least one second
between requests per IP. An explicit local command downloads *all* routine
stations in the 50 US state networks for every day of a public calendar month:

```bash
.venv/bin/python tools/physical_model/fetch_asos_month.py \
  --month 2026-01 --output-dir /local/path/public_asos_january
.venv/bin/python tools/physical_model/import_asos.py \
  --response /local/path/public_asos_january/2026-01-01/response.csv \
  --date 2026-01-01 --retrieved-at 2026-02-01T00:00:00Z \
  --cache-dir /local/path/asos_weather_cache
```

Use the corresponding receipt's actual `retrieved_at` for each daily import;
the example timestamp is illustrative. Fetch the following month's first day
when samples near a UTC month boundary need a next-hour bracket. The downloader
accepts no coordinates, station IDs, athlete identities or credentials. Select
a broad public calendar month, not individual ride days. It makes one request
per day with a two-second delay, never concurrently; 429, 503 and other errors
stop the run explicitly. Complete daily responses and request receipts are
checksummed and immutable; reruns verify and resume them. Coordinate this
limit across other users/processes sharing an IP. Do not query IEM with private
route geometry, ride-specific times or athlete-derived station IDs.

The separate importer reads previously downloaded CSVs offline. It converts
knots and meteorological wind-from directions, derives humidity from dew point
when reported RH is missing, and retains missing wind. Ambiguous duplicate
coordinate/timestamp records are excluded and counted rather than selected.
Routine station reports can occur at irregular times; interpolation requires
two bracketing observations no more than two hours apart, and ignores stations
more than 50 km away. Missing gust is unknown, not calm. ASOS precipitation
reset periods vary, so precipitation remains unknown; the separate derived
wind stratum does not imply dry weather. Station winds are not corrected for
terrain, shelter or rider height.

ASOS sea-level pressure is **not** surface pressure. To use it explicitly,
pass `--estimate-density` to the weather evaluator or planner. At each rider
sample, a hypsometric approximation combines rider altitude, air temperature,
humidity and station sea-level pressure. If sea-level pressure is missing,
the opt-in approximation uses standard sea-level pressure instead. Each sample
records `estimated_sea_level_pressure` or `estimated_standard_pressure` in
`density_source`; missing altitude/temperature/humidity remains unavailable.
Direct surface-pressure density retains priority, and fixed density is a
separate opt-in. The result is a research approximation, not measured local
pressure; compare `wind_only` with matched baseline separately from `weather`.

```bash
.venv/bin/python tools/physical_model/evaluate_weather.py \
  --lock-dir /local/path/grade_cohorts_locked \
  --annotations /local/path/grade_cohorts_locked/annotations.csv \
  --cache-dir /local/path/asos_weather_cache \
  --output-dir /local/path/asos_weather_evaluation \
  --estimate-density
```

Reports select examples from covered segments while keeping all uncovered
segments in metrics, and retain matched baseline, coverage/failures, exact
private segment maps and unopened whole-activity holdout. These data are one
provider/one temporal pilot, not proof of calibration or universal constants.

### Broader public-month station batches

For broader local research, `fetch_asos_bulk.py` derives a fixed nationwide
catalog from all 31 checksummed public January 2026 daily responses. It selects
the station nearest the center of each occupied one-degree cell, independent
of athlete locations. Stations absent in that reference month are excluded.
It then downloads complete public months, in sequential batches of at most
500 catalog stations and with at least two seconds between requests:

```bash
.venv/bin/python tools/physical_model/fetch_asos_bulk.py \
  --public-dir /local/path/public_asos_january \
  --output-dir /local/path/public_asos_month_batches \
  --month 2025-10 --month 2025-12
.venv/bin/python tools/physical_model/build_asos_development_cache.py \
  --lock-dir /local/path/grade_cohorts_locked \
  --public-dir /local/path/public_asos_january \
  --batches-dir /local/path/public_asos_month_batches \
  --output-dir /local/path/development_asos_cache
```

Provide every public month needed to bracket development activities, including
UTC month boundaries. The importer locally selects development days plus two
hours of brackets, verifies all source receipts and lock/stream hashes, and
never opens holdout streams. January is filtered to the same fixed catalog.
Inputs, catalog and daily provenance are recorded; missing weather remains
missing. Coarser station spacing can reduce coverage and representativeness.
Coordinate requests with other users sharing the public IP; acquisition errors
are explicit and verified completed batches can be resumed.

Run the evaluator above using `development_asos_cache/cache` and
`--estimate-density`. `activity_metrics.csv` and `activity_comparisons.csv`
compare moving-interval replay over the entire development activity, with
activity-weighted matched timing summaries in the HTML. Comparisons exclude
different eligible masks or no eligible intervals; check coverage and failures.
These are not full elapsed-time predictions when intervals are excluded and
cannot represent stopping, braking or shelter.

### Exploratory temperature/CdA sensitivity

This local experiment tests an illustrative personal cold-weather CdA
adjustment without changing the application, rider defaults or holdout:

```bash
.venv/bin/python tools/physical_model/evaluate_temperature_cda.py \
  --lock-dir /local/path/grade_cohorts_locked \
  --weather-report /local/path/2m_weather_evaluation \
  --output-dir /local/path/temperature_cda_evaluation
```

The input must be a checksummed 2 m wind and estimated-density report from the
same lock and unchanged physics. Its annotated development segments and streams
are verified; no network calls or holdout streams are used. Each segment uses
the mean available temperature, a fixed baseline CdA and identical weather.
An uplift ramps linearly from zero at 20 C to its maximum at 0 C, and is
capped outside that range. Training-only candidate maximum uplifts are 0,
2.5, 5, 7.5 and 10%; selection minimizes activity-weighted segment speed MAE,
with lower uplift winning ties. Half the selected maximum is the illustrative
adjustment, so the tested increase cannot exceed 5%. If the search selects an
endpoint, the optimum was not identified beyond that bound.

All candidates must share identical eligible masks; only segments with at
least 95% sample weather and modeled-distance coverage enter the comparison.
The output includes excluded-segment diagnostics, candidate scores, separate
training/validation and temperature-stratified results, and private plots
pairing baseline and adjusted weather replay with exact segment maps. Time
errors describe modeled intervals, not full elapsed ride predictions.
Temperature does not prove what the rider wore, and unknown surface, posture,
wind, shelter and braking confound CdA. This is sensitivity analysis, not a
measured clothing effect, validated personal calibration or universal default.
