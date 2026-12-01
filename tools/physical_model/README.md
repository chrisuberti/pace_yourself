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
