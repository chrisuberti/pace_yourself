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
This first slice is a local cache-import and replay workflow, **not an automatic
historical weather downloader**. No Strava calls, route uploads or external
weather requests are made. Provider download scheduling, credentials/billing,
rate-limit handling and consent/privacy review remain pending.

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
segment/whole-route maps. Selection uses baseline-error quartiles and the worst
weather regression/failure, not the best gains. Reports retain exact private
segment GPS and must remain local.

Limitations: 10 m grid wind is not rider-height wind, local shelter, cornering
or gust timing; grid surface pressure reflects provider elevation. Cache source
times/resolution must accompany any claim. This batch has synthetic end-to-end
validation only: **no measured improvement on the athlete archive is claimed**.
Calm-paved and high-wind-paved acceptance gates require real authorized weather
cache inputs, confirmed surface annotations and activity-level validation.
Do not fit universal parameters from the current single-rider archive.
