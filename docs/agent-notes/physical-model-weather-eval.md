# Decision record: rider-height wind and pacing evaluation

**Status: frozen research comparison; not merge-ready.** The question is not
whether wind can make a finish-time prediction look right. It is whether the
model predicts local changes in speed well enough to recommend *where* a
rider should spend limited effort when wind direction interacts with grade.
Recorded-power replay tests the physics; it does not validate a pacing plan.

## Lineage and scope

The parent physical-model work established a consented, local stream archive,
eligibility filtering, stop-free segmentation, and stateful momentum replay.
Workstream A (`agents/physical-model-grade-cohorts`, `7342314`) added locked
route-group cohorts, grade processing and mapped diagnostics. Workstream B
(`agents/physical-model-weather-wind`, weather foundation `abfd899`) is stacked
on that commit. A diff against `master` therefore includes grade as well as
weather. No merge of the parent or import of its later uncommitted layout
work is part of this handoff. Weather remains opt-in research; historical
ingestion, personal calibration and route maps are not public app features.

## Decisions and evidence

- **Fix grade before attributing errors to wind.** Use smoothed elevation
  change over distance with a 40 m window, not grade evaluated at interval
  endpoints. Of 120 frozen segments (60 moderate, 60 sensor-stress), 95 were
  development and 25 remain closed. The 40 m candidate passed all six
  development non-regression strata; median peak grade fell from 18.1% to
  16.7%, without a material speed-accuracy gain. Wider 75/100 m windows
  produced dynamic stalls. Preserve legacy processed courses.
- **Use calm versus 2 m wind.** Convert meteorological wind-from observations
  to vectors, interpolate vectors rather than compass angles, then project
  onto incoming GPS bearings. Adjust nominal 10 m source wind to 2 m before
  replay (neutral profile, roughness 0.03 m). Do not run an unadjusted
  rider scenario. Station winds are not roadside measurements. Do not infer
  shelter, crosswind-dependent CdA, or calm conditions from missing values.
- **Do not select a model by finish-time cancellation.** On 12 comparable
  development activities, equal-activity mean absolute modeled-interval timing
  error was 10.06% calm, 8.87% with 2 m wind alone (9/12 improved), and 9.40%
  with 2 m wind plus estimated density. Mean moving-time coverage was 74.65%;
  these are not full elapsed times. On 70 common segments, calm and 2 m full
  weather both had about 3.64 mph mean absolute speed error. Better aggregate
  timing did not establish better local physics.
- **Freeze the earlier-year comparison before scoring.** Keep density at
  1.225 kg/m³, the same recorded power, rider parameters, grade and eligible
  intervals. Primary score: sum `abs(predicted_speed - observed_speed) *
  observed_interval_seconds` (meters); normalize by included seconds per
  ride, then average rides equally. This weights irregular samples by duration
  and prevents opposite local misses from canceling. Retain summed absolute
  interval-time miss and signed total error as diagnostics.
- **First earlier-year batch:** 678 windows preselected across 226 rides.
  In the overlapping public-cache month, 38/54 windows qualified (15/18
  rides); 10 lacked complete directional wind and 6 failed the matched-replay
  or coverage gate. Equal-ride normalized miss **worsened from 2.75 to
  3.11 mph; 4/15 rides improved**. Flat headwind intervals improved from
  3.36 to 3.13 mph; flat tailwind intervals worsened from 3.69 to 4.88 mph.
  Tailwind bins regressed across all three grade bands. Do not combine these
  denominators with the 12-activity development timing comparison.
- **No universal CdA/Crr or clothing fit.** Wind, posture, surface, drafting
  and equipment can explain the same timing discrepancy. On 59 wind-covered
  steady windows, lower CdA did not reduce median absolute interval-duration
  error (10.1 vs 10.7 s). The exploratory cold-weather CdA fit reached its
  search bound; the halved illustrative adjustment moved validation timing
  error only from 5.89% to 5.86% (8 segments, 6 activities). Temperature does
  not establish clothing. Neither result changes defaults.

## Reproduction boundary

A cloud checkout contains code, synthetic tests and aggregate findings, **not
the underlying rides, weather cache, lock, annotations, receipts or maps**.
Run the public regression checks from the repo root in the project venv:

```sh
source .venv/bin/activate
.venv/bin/python -m pytest -q tests/tests/test_weather_evaluation.py tests/tests/test_physical_model_grade_cohorts.py
.venv/bin/python -m pytest tests/ -q
```

For an authorized **local** reproduction, use the [physical-model workflow](../../tools/physical_model/README.md)
to verify the raw-stream checksums and cohort lock, snapshot annotations, and
import checksummed IEM ASOS observations. Acquire public nationwide batches
independently of routes; do geographic/time matching offline. Never upload
ride-derived grid/time requests. Open-Meteo's free noncommercial terms are not
a production license. Use a fresh output directory outside the checkout:

```sh
.venv/bin/python tools/physical_model/evaluate_weather.py \
  --lock-dir "$LOCK" --annotations "$LOCK/annotations.csv" \
  --cache-dir "$CACHE" --output-dir "$NEW_OUTPUT" \
  --wind-height-m 2 --estimate-density
```

For the historical development numbers use the original locked members and
the identical common activity/segment sets across archived variants, not all
rows of a new report. `baseline_matched` vs `wind_only` isolates wind;
`weather` is the density sensitivity. Never substitute `baseline_full` when
weather gaps change modeled intervals.

The earlier-year pilot was a separate local orchestration, **not** an output
of that CLI. To reproduce it without moving private data:

1. Verify the earlier archive against its stream checksums and confirm no
   activity overlap with the original archive. For each earlier activity,
   use the first three chronological `build_clean_activity_segments` windows
   with default thresholds. Save membership and checksum *before* matching.
2. For the October 2025 pilot, import the original checksummed public station
   batches for the relevant UTC days (include two-hour bracketing context).
   Preprocess the activity before slicing; retain the preceding GPS sample
   for the incoming bearing. Use the same interpolation and fixed model
   assumptions as the evaluator.
3. Replay each window twice using `replay_recorded_power_dynamic`: zero vs
   projected 2 m tailwind, fixed density in both. Require complete wind,
   identical eligible masks, at least 90% observed time coverage and no solver
   failures in either arm. Use `interval_miss` on eligible rows, pool area and
   seconds within activity, then average normalized scores across activities.
   Report exclusions. For directional diagnostics split at grade ±1% and
   longitudinal wind ±1 m/s; use the same bins for both arms.

## What the cloud session should do next

1. Turn the earlier-year orchestration into a tested generic CLI with a
   synthetic fixture and an immutable selection/receipt contract. Keep
   original private inputs, per-activity metrics, and exact-GPS visualizations
   outside Git. Keep the original holdout closed while designing the test.
2. Compare a grade-only power plan to a grade-plus-wind plan **under the same
   realized rider-height wind**, with identical CP, W', power constraints and
   finish reserve. Report where power moves, time gained for the same budget,
   and whether a cue reverses under plausible wind uncertainty.
3. Validate on independent riders and routes before promoting a default.
   Stratify by head/tailwind and grade; confirm surface, solo status and
   exposure independently. More windows from one rider are not independent
   riders. Station distance, missing observations, local shelter, route-group
   overlap and selection of only early windows all limit generalization.
4. Review the parent grade changes and branch ordering separately before any
   merge. No universal parameter, wind-based product cue or production weather
   provider is approved by this freeze.
