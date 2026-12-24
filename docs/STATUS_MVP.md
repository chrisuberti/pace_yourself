# MVP Status (Operational Source of Truth)

Last updated: 2026-10-25

## Goal
Deliver an MVP in 3-4 weeks with one canonical app path and staged legacy deprecation.

## Document Role
This is the **master operational workplan** for the active MVP. Current scope,
priorities, acceptance criteria, blockers, and execution updates belong here.

- `README.md`: setup and quick start.
- `docs/ARCHITECTURE.md`: current system structure and contracts.
- `PROJECT_ROADMAP.md`: long-range strategy after the MVP.
- `.github/copilot-instructions.md`: repository rules for AI coding agents.

## Canonical Runtime Path
- Entry: main.py
- App shell: pages_vibe/01_Race_Lab.py
- Active UI modules:
  - pages_vibe/tabs/tab_course.py
  - pages_vibe/tabs/tab_segmentation.py
  - pages_vibe/tabs/tab_rider.py
  - pages_vibe/tabs/tab_optimization.py

## MVP Scope (In)
- Course load/import and segmentation
- Rider setup
- Constant and variable pacing comparison
- Database persistence and course library
- Strava OAuth/API flow

## MVP Scope (Out for now)
- Broader advanced analytics expansion
- Legacy page parity beyond required migrations
- Notebook-to-app full parity work (notebooks remain for experimentation)

## Workstreams
### A. Canonical Development
- pages_vibe and app modules used by pages_vibe
- All new feature work lands here

### B. Legacy Reference (Read-Only)
- archive/* and prior page implementations
- Used for migration reference only
- Scheduled for deletion in staged cleanup sprints

## Current Decisions
- Continue development in pages_vibe path
- Keep all notebooks
- Keep Streamlit through the MVP and reevaluate the UI framework afterward
- Use this file as the only active implementation workplan

## Active Priority
**Next implementation phase:** MVP Streamlit UX Workplan, Phase 5 - MVP
Validation and Migration Decision. Complete the remaining production and
external-user checks below unless a blocking defect takes priority.

| Phase | Status |
|---|---|
| Documentation consolidation | Complete |
| 1. Guided App Shell | Complete |
| 2. Explicit Commit and Action Boundaries | Complete |
| 3. Durable Results and Stale-State Model | Complete |
| 4. Feedback and Layout Polish | Complete |
| 5. MVP Validation and Migration Decision | Next |

Phases 1 and 2 completed 2026-08-08: the canonical runtime now renders one
workflow step at a time from a persistent workflow navigator, shows the active setup,
provides contextual Continue actions, and requires explicit Load, Process,
Fetch, Apply, Calculate, Import, and Optimize actions before committing work.
Integrated AppTest coverage verified the Course -> Segment -> Rider -> Optimize
path and confirmed that opening a step or changing a draft control does not
implicitly load a course, apply segmentation, fetch API data, or optimize.

Layout refinement completed 2026-10-25: the workflow navigator and setup summary
are consolidated into four interactive status cards. Any step can be opened;
missing local course, terrain-segmentation, and rider defaults are prepared on
forward navigation. Clicking Optimize is the explicit action that immediately
starts a one-shot optimization. Course dropdown choices load in place so the map
and elevation profile remain visible, primary Continue actions sit above long
forms, and privacy/account controls now live in the page footer with no sidebar.

Blocking defect completed 2026-08-08: recurring terrain clustering now uses
robust gradient/circular-bearing features, preserves requested types during
spatial cleanup, and exposes live tuning controls and diagnostics in Segment.

Simulation alignment completed 2026-08-09: segment optimization and granular
results now share total system mass (rider plus editable bike mass), CdA/Crr
physics, and the same exponential W' transition model. Bike-type defaults
differentiate Road, TT/Tri, Gravel, and MTB setups. The separate granular
acceleration approximation and the Climb Aggression UI control were removed.
Synthetic contracts enforce model parity without coupling optimization behavior
to a specific route.

Strava rider provenance completed 2026-08-10: Rider now names the authenticated
athlete, shows cached 1/5/20/60-minute PBs and refresh age, distinguishes a
lightweight account verification from an explicit PB refresh, and records
source, lookback, profile-check time, PB-refresh time, and optional Strava
weight. PB refresh bypasses the local cache. Rider, course, and result stores
remain transitional until their PostgreSQL schemas enforce `user_id` ownership.

PostgreSQL authentication slice completed 2026-08-10: the application now has a
Strava authorize/callback boundary, OAuth state validation, session-bound users,
logout isolation, PostgreSQL `users`, and encrypted FK-backed `strava_tokens`.
Token refresh is per user and no longer reads athlete grants from or rewrites
`.env`. The persistence decision is now PostgreSQL for the entire application.
Remaining migration order: rider profiles/PBs, courses/segmentations, then
optimization results; each table must carry `user_id` ownership before the
deployment is considered multi-user safe.

Branch consolidation completed 2026-10-15: rider profiles/PBs, courses,
segmentations, and results now use PostgreSQL through per-operation connections.
Private rider and result ownership was subsequently hardened with
application-user keys and auth foreign keys.

Consolidation also fixes Strava course persistence against the PostgreSQL API,
stages imported profile weight before Streamlit widget creation, and locks short
meter distances and gentle percentage grades to their schema-defined units.
Regression coverage runs in GitHub Actions with an isolated PostgreSQL service.
Local databases, OS metadata, secrets, and conversation exports are excluded from
application commits/container context. Docker/Render configuration is scaffolding,
not confirmation that the remaining deployment gates are complete.

Historical context reconciliation completed 2026-10-16: the imported rider,
terrain/optimizer, workflow, authentication, and PostgreSQL work is already
represented on current master by the 2026-10-15 consolidation. There is no
remaining branch-recovery or re-integration task. Historical test counts are
evidence from their original worktrees, not current validation results.

### Physical Model Accuracy Workstream

Started 2026-10-25. The immediate objective is to measure and improve course-time
accuracy using the authenticated rider's solo road activities with direct power
data. Evaluation replays recorded power so physical-model errors remain separate
from CP/W', pacing optimization, and rider-compliance errors.

Current scope:
- Fetch aligned activity streams for time, distance, location, altitude, speed,
  power, moving state, grade, and optional cadence/heart rate.
- Require device-recorded power and classify candidate road rides as solo,
  likely group, or uncertain. `athlete_count > 1` excludes an activity from
  primary calibration; secondary title and power/speed signals remain review
  flags rather than definitive evidence.
- Establish a steady-state recorded-power replay baseline with explicit data
  quality and exclusion reasons.
- Replace point-count-weighted segment grade with contiguous-occurrence
  rise/run grade while retaining diagnostic grade statistics.
- Add a time-domain acceleration/momentum simulation with continuous speed,
  coasting, bounded low-speed traction, and configurable rotational-equivalent
  mass. Keep the steady-state segment solver for optimization until the dynamic
  path is validated.
- Compare complete-ride time, signed bias, speed error, cumulative-time error,
  terrain-band error, and transition error on activity-level calibration,
  development, and holdout splits.

Deferred as separate later work:
- Weather, wind, and air density, which must be evaluated together.
- Drivetrain efficiency. Applying efficiency would lengthen current predictions
  and cannot explain the observed slow prediction bias.
- Cornering, braking, and technical-descent speed constraints.

Delivery batches:
1. Evaluation foundation and gradient correction: aligned Strava streams,
   eligibility manifest, steady-state replay, rise/run grade, and focused tests.
2. Dynamic momentum kernel: force-based state transition, integration,
   coasting/low-speed behavior, and numerical convergence tests.
3. Activity-scale validation: whole-ride and terrain-transition residuals,
   activity-level holdouts, and a documented default-parameter recommendation.
4. Rider/setup calibration: only after momentum validation, evaluate CdA and Crr
   from suitable solo intervals while retaining onboarding defaults.

Acceptance gates:
- No estimated-power or likely group activity enters primary calibration.
- Every exclusion and stream-quality failure has an explicit reason.
- Gradient aggregation conserves elevation change for each contiguous segment
  occurrence, including irregularly spaced route points.
- Dynamic flat constant-power simulation approaches the steady-state solution;
  coasting and uphill decay remain finite and non-negative; smaller time steps
  converge to stable course time.
- Model changes must improve held-out activities, not only fitted rides, and
  solver fallbacks or invalid samples must be visible in evaluation output.

Progress 2026-10-25, Batch 1 foundation:
- Added a single aligned Strava activity-stream boundary with explicit missing
  and misaligned-stream failures. Optional streams retain index alignment.
- Added auditable activity eligibility decisions. Primary calibration requires
  a road ride, device-recorded power, minimum duration/distance, and exactly one
  matched athlete; title-based group signals require review but do not claim
  drafting as fact.
- Added steady-state recorded-power replay with distance/time coverage, speed
  error, signed modeled-time error, and per-sample status. Zero-power coasting
  is explicitly reserved for the dynamic model rather than given a fabricated
  equilibrium speed.
- Segment grades now use net smoothed elevation change divided by traveled
  distance for each aggregate/contiguous occurrence. The prior point mean is
  retained as `gradient_point_mean` for diagnosis.
- Targeted Batch 1 validation: 62 tests passed. Environment setup required a
  local `.venv`; the available Python 3.9 cannot install the repository's
  Streamlit 1.52 requirement, so only the non-UI dependencies needed by these
  domain tests were installed.

Progress 2026-10-25, Batch 2 momentum kernel:
- Added a longitudinal force kernel for drive, aerodynamic, gravity, and rolling
  forces. Rotational-equivalent mass affects acceleration without changing
  climbing or rolling forces.
- Detailed course simulation now integrates speed through distance with a
  configurable maximum time step, bounded low-speed drive force, continuous
  momentum across point boundaries, and explicit stall/integration failures.
- Added dynamic recorded-power replay. It supports zero-power coasting, retains
  speed within continuous moving-data blocks, reinitializes state after data or
  stop gaps, and reports failed samples rather than substituting fallback speed.
- Segment optimization remains on the existing steady-state solver; detailed
  dynamic simulation remains the final strategy-comparison layer.
- Focused physical-model validation: 73 tests passed, including equilibrium,
  downhill coasting, uphill deceleration, rotational inertia, integration
  convergence, momentum continuity, W' transition, stream alignment, activity
  eligibility, and gradient conservation.

Validation checkpoint 2026-10-25:
- Canonical unit suite: 168 passed, 4 skipped.
- Full available suite: 192 passed, 12 skipped. PostgreSQL-dependent checks
  remain skipped without an isolated `PACE_TEST_DATABASE_URL`.
- Final evaluation/API subset after adding the activity manifest: 30 passed.
- The next operational step is an explicit authenticated activity-list fetch,
  review of the generated eligibility manifest, and stream replay for selected
  eligible rides. No Strava request runs implicitly during page rendering.

Progress 2026-10-26, local authenticated activity discovery:
- Confirmed this workstream is rebased on the latest `origin/master`; no
  conflicts were required, so the current Race Lab UI remains intact.
- Added local development tooling for activity summary classification, aligned
  stream archival, replay, and clean-segment generation. Full-history ingestion
  is intentionally not exposed by the MVP Streamlit runtime.
- Primary eligibility currently requires a road `Ride`, device-recorded power,
  minimum 5 km/15 minutes, and exactly one Strava-matched athlete. Missing
  athlete count and group-like titles require review rather than being treated
  as proof of drafting.
- Activity manifests and all raw or derived athlete datasets remain local and
  outside the repository.

Progress 2026-10-29, archived-activity replay:
- Retained complete aligned streams for all 243 eligible rides as checksummed,
  compressed local files plus a second immutable tar archive. The archive
  contains 1,236,875 samples and is independent of future Strava API access.
- Replayed all 243 rides with zero activity-level failures using a baseline
  88.5 kg system mass, CdA 0.32, Crr 0.004, 1.5 kg rotational-equivalent mass,
  and a 0.25-second integration step.
- Median speed MAE improved from 2.006 m/s for steady state to 1.137 m/s for
  dynamic simulation (43.3% improvement); dynamic MAE was lower on 231/243
  rides.
- Median modeled-time bias changed from +10.11% (steady-state predictions slow)
  to -6.74% (dynamic predictions fast). Dynamic absolute time error improved on
  145/243 rides, indicating momentum is valuable but the current dynamic model
  overcorrects and needs calibration rather than immediate production tuning.
- Replay results and raw archives have SHA-256 manifests. Subsequent experiments
  must use the local archive and must not refetch or overwrite raw streams.
- Built 5,057 stop-free analysis segments across all 243 rides. Segments split
  on stopped/non-moving samples, missing data, time/GPS gaps, and speed below
  1 m/s, then cap at 2 km or 5 minutes with minimum 500 m/60 seconds.
  The catalog retains 8,857.6 km (95.9% of eligible ride distance) and 291.8
  hours. Every ride contributes at least one segment. Terrain distribution is
  2,511 flat, 998 gentle climb, 500 climb, 281 steep climb, 511 gentle descent,
  and 256 descent segments.
- Product strategy: use additional consented full-activity datasets to test and
  improve universal physics across riders. Weight riders and activities so one
  high-volume athlete cannot dominate defaults. Keep personalized rider/bike
  calibration as an optional overlay with its own confidence and holdout tests.

Progress 2026-10-29, PR-ready local tooling boundary:
- Moved the resumable manifest, raw-stream archival, replay, and segmentation
  commands into tracked `tools/physical_model/` utilities. Raw stream archival
  is mandatory and each file receives a SHA-256 value in the checkpoint.
- Removed full-history activity discovery from the deployable Rider workspace.
  The production UI and ordinary reruns cannot initiate this research workflow.
- Reverified the preserved local stream backup, replay results, and clean
  segment catalog checksums.
- Validation passed with 54 focused tests and 208 full-suite tests against a
  disposable PostgreSQL database.

Progress 2026-12-01, Workstream A grade quality and cohorts:
- Started a fresh `agents/physical-model-grade-cohorts` worktree from fetched
  `origin/master` after confirming PR #7 merged. Reverified preserved backup,
  replay and clean-segment checksums; checked all 243 raw stream hashes without
  refetching or overwriting athlete data.
- Added offline distance-based grade preprocessing, retaining raw Strava grade
  and explicit spike, oscillation, altitude-discontinuity and distance-jump
  flags. Uniform distance resampling and interval rise/run conserve smoothed
  elevation work; centered filters preserve synthetic transition midpoint
  location within 5 m at all four candidate windows.
- Preserved the exact 60-segment moderate cohort and original source bytes.
  Locked a separate 60-segment sensor-stress cohort, including the previous
  extreme examples, without candidate-outcome selection. Checksummed local
  manifests freeze membership, raw inputs and whole-activity route-group splits.
- Replayed 45 moderate and 50 stress development segments at 20/40/75/100 m.
  Fifteen moderate and ten stress holdout segments remain unopened. Similar
  coarse GPS route footprints are grouped across all 243 activities; automatic
  grouping is auditable but requires manual review before calibration.
- Manual per-segment weather/surface annotations now require provenance and
  confidence. The known adverse-weather ride is labeled from the handoff;
  uncertain gravel/trail segment surfaces remain unknown, not assumed paved.
  Each experiment snapshots these annotations and reports separate context strata.
- Final 40 m candidate: all six development split/weather/surface strata pass
  declared non-regression gates, with no dynamic failures or coverage loss.
  Across development segments, median peak grade falls from 18.1% to 16.7%;
  maximum peak falls from 48.5% to 38.7%. Activity-weighted speed MAE is essentially
  unchanged: moderate 1.2840 -> 1.2834 m/s, stress 2.0835 -> 2.0829 m/s.
  Stress validation absolute time error improves 17.38% -> 16.95%, but stress
  training time error slightly worsens. This is grade-quality infrastructure,
  **not** a material course-time accuracy breakthrough or calibration proof.
- Retained rejected experiments. Centered point-grade applied at interval
  endpoints blurred climbing work and introduced coasting stalls; interval
  rise/run fixed that problem at 20/40 m. Final 75/100 m windows still introduce
  dynamic stalls in the stress cohort and are not accepted as replacements.
- Every representative report pairs distance-based speed/power/raw-and-corrected
  grade/cumulative-error plots with an offline route map, exact highlighted
  segment, distinct start/finish, direction arrows and full-route inset.
  Selection includes baseline improvement quartiles, regressions, adverse
  weather and unknown-surface examples; no cherry-picking the best candidate.
  Reports remain local/private and request no external map tiles.
- Validation: 39 focused tests passed; full available suite 233 passed, 12
  skipped (no isolated PostgreSQL configured). Universal CdA/Crr, production
  course processing and optimization behavior are unchanged. No weather or
  road-data dependency was added.
- Next gates: review automatic route groups and add confirmed calm/paved manual
  annotations before calibration. Keep holdout closed and obtain multi-rider
  evidence before any universal changes. Weather/wind (B) and surface-provider
  context (C) remain separate branches after A merges.

Progress 2026-12-01, production grade integration and plot layout:
- Promoted the validated distance/elevation kernel into shared `app/grade.py`.
  Newly ingested `Course` inputs use its 40 m full window by default; archived
  replay calls the same implementation. Stored processed courses are not
  silently changed; explicit `grade_method="legacy"` keeps historical
  point-count smoothing available for comparisons.
- This is now a production input-processing change, not only an experiment.
  Existing production gradient clipping remains and unclipped interval grades
  are retained. CdA/Crr, force kernels and search algorithms are unchanged.
- Updated rounded starter elevation gains to match the new canonical processing
  (source track bytes unchanged). The historical 352 W/16 kJ pacing benchmark
  still requires >=15 s gain in legacy mode; corrected terrain retains a
  >=10 s measurable-gain gate (observed ~11.6 s). Power ordering, spread and
  nonnegative W' checks apply to both rather than tuning search to recover an
  old terrain-dependent number.
- Moved the full-course overview into a dedicated side column, and moved notes
  and map legends outside plot axes. Regenerated all ten representative
  reports, including the sensor-stress median example, with explicit padding.
- All 950 steady/dynamic replay rows preserve prior errors, coverage and
  failure counts to <1e-8 after kernel extraction. Validation: 236 passed,
  12 database-dependent tests skipped; layout checks assert map/text/legend
  bounds do not overlap.

Progress 2026-12-01, Workstream B local weather foundation:
- Workstream A is published as `agents/physical-model-grade-cohorts` at
  `7342314`. Weather work is on a separate stacked
  `agents/physical-model-weather-wind` branch; neither has been auto-merged.
  Promotion of B still depends on A merging.
- Added local immutable Open-Meteo ERA5 response import with canonical request
  keys, raw/normalized checksums, model/provider resolution, retrieval/source
  times and attribution. Imports are atomic and resumable without replacing
  successful responses. No network downloader or athlete-location transmission
  is enabled; provider billing/usage and privacy gates remain open.
- Added wind-from -> east/north conversion, temporal vector interpolation,
  distance-weighted spatial interpolation, incoming-interval rider bearings,
  headwind/tailwind/crosswind context, and surface-pressure/temperature/RH air
  density. Missing data is explicit; fixed density requires a reported opt-in.
- Steady and dynamic replay can explicitly apply per-step weather inputs.
  Signed relative-air drag handles even a tailwind faster than the rider.
  Ordinary replay/application defaults remain unchanged; no yaw/shelter CdA,
  resistance fitting or universal parameter updates.
- Added cached-weather development-cohort comparison with matched zero-wind
  coverage/state resets, activity-weighted context strata, immutable snapshots,
  reproducibility hashes and paired headwind/physics/map reports. Holdout
  activities remain unopened; no coverage is an explicit failed experiment.
- Validation: 64 focused weather/grade/momentum tests and 250 full-suite tests
  pass; 12 database-dependent tests skipped. End-to-end weather reports are
  validated with synthetic data only. **No real-ride weather improvement is
  claimed** until authorized local historical responses and confirmed paved
  annotations exist.
- Remaining B work: reviewed provider acquisition/batching and rate limits,
  authorized weather-cache population, empirical high-wind versus calm paved
  comparisons, coverage/failure acceptance and provider-elevation uncertainty.
  Full-history enrichment remains local-only, never an MVP rerun operation.

Progress 2026-12-01, Workstream B acquisition planning and provider review:
- Verified the clean `agents/physical-model-weather-wind` worktree at `abfd899`,
  stacked on `7342314`; no merge, branch rewrite or separate grade/layout edits.
- Implemented offline, development-only acquisition planning: shared canonical
  request keys, 0.25-degree query anchors, UTC hourly bracketing, grid-day
  deduplication and <=14-day consecutive batches. Immutable audits optionally
  measure cache coverage through the existing direction/density interpolation.
  Exact-entry inventory is not coverage or authorization to re-download.
- Reverified frozen lock files, all five referenced source hashes, 45 selected
  development raw-stream hashes and the preserved tar backup checksum. No
  Strava refetch or raw overwrite; 25 holdout segments remain unopened.
- Real local demand audit: 95 development segments, 72 unique grid-days and
  58 planned ERA5 batches; 27,031 per-segment samples (overlap included).
  No local historical weather inputs were supplied, so available weather samples
  are zero, **not a measured weather-model accuracy result**. All 95 surfaces
  remain unknown; four segments retain manual adverse-weather labels and the
  other 91 retain unknown weather. No annotations were overwritten.
- Reviewed official low-cost options in `tools/physical_model/README.md`:
  Meteostat public station-year dumps are the recommended zero-data-cost wind
  pilot; Visual Crossing offers limited free commercial access; Open-Meteo
  remains the simplest ERA5 integration but commercial history needs Professional
  or higher. No account, subscription, provider terms acceptance or credential
  authorization was established. Station/blended providers need separate
  adapters and cannot pass sea-level pressure as surface-pressure density input.
- The private grid/date plan must not be transmitted. Approve a public regional
  or station-year bulk scope independent of athlete routes before acquisition;
  enforce shared quotas/caching and match locally. Licensing/privacy, cache
  population, real direction-aware matched accuracy and confirmed paved strata
  remain explicit gates. No real weather improvement or universal fitting.
- Validation: 50 focused weather/cohort/momentum tests passed; full available
  suite 255 passed, 12 database-dependent skips. Persistent audit checksums pass.
  Grade report layout and all existing representative map/line plots are unchanged.

Progress 2026-12-01, public US station pilot:
- Added an explicit, rate-limited public-month downloader and offline immutable
  IEM ASOS importer. The pilot acquired all available routine observations in
  the 50 US state networks for every UTC day of January 2026, not ride-specific
  stations, coordinates, identifiers or days. All 31 raw public responses and
  normalized cache entries are checksummed; actual retrieval timestamps and
  public request scope are recorded outside the repository. No API credentials,
  Strava refetches or athlete data were transmitted.
- Added opt-in density estimation from temperature, humidity/dew point and
  rider altitude using reported sea-level pressure, or labeled standard
  sea-level pressure if unavailable. Direct surface pressure takes priority.
  Missing wind is never silently replaced; ambiguous station observations are
  discarded and counted. ASOS precipitation remains unknown because its
  accumulation windows differ. Wind-only strata remain separate from manual
  weather/surface annotations; low measured wind does not establish dry or
  locally sheltered conditions.
- Reverified the lock, its five source hashes and all 45 development raw streams;
  25 holdout segments remain unopened. On this single public month, 5 of 45
  development activities and 9 of 95 segments have matched weather. These nine
  have 100% sample weather availability and 99.54% mean modeled-distance
  coverage; all 2,680 per-segment density samples use the sea-level-pressure
  estimate, with none using the standard-pressure fallback. All nine surfaces
  are unknown. Seven wind strata are calm and two moderate; four retain manual
  adverse-weather annotations despite the station-derived wind labels.
- Across the five covered activities, weighting activities equally after
  averaging their covered segments, speed MAE is 1.3695 m/s for matched
  zero-wind and 1.4468 m/s with weather; absolute time error is 10.9601% and
  10.8215%, respectively. Wind-only MAE is 1.4611 m/s. All variants have zero
  mean failed samples and the same mean distance coverage. This small,
  unknown-surface, mostly low-wind pilot does **not** establish overall
  improvement, paved-road calibration, provider suitability or universal
  parameter changes. Uncovered segments are retained in diagnostics.
- Private offline reports preserve speed, power, grade, headwind and exact
  direction-marked segment maps. Source/report checksums verified. Next:
  broader non-route-derived public months, station coverage and representativeness,
  manual paved review, and development-only high-wind matched comparisons.
- Final validation: 261 full-suite tests passed, with 12 database-dependent
  skips. The private report's recorded code hashes match the final implementation.

Progress 2026-12-01, broad development weather and near-surface sensitivity:
- Downloaded 11 additional complete public calendar months in sequential
  nationwide station batches; reused the verified public January month.
  The fixed 923-station catalog selects one January-observed station near
  each occupied one-degree cell center independently of athlete routes.
  All 70 required development UTC days, including two-hour brackets, were
  selected locally and imported; public source checksums and receipts, frozen
  lock/source hashes and 45 development streams were verified. No Strava
  refetch, route upload or credentials. All 25 holdout segments remain closed.
- Added an opt-in neutral logarithmic mean-wind height approximation, preserving
  reference vectors and gust-based strata. A nominal 10 m reference, 2 m
  target and 0.03 m open-grass roughness produce a 0.72295 multiplier. This is
  not measured rider-level wind or a local shelter/stability model, and does
  not change application defaults. Private maps show white rider-travel and
  amber air-flow direction arrows, alongside speed/power/grade/headwind lines.
- Weather was available for some modeled intervals on 43/45 development
  activities and 73/95 segments; average activity sample availability was
  82.02%. All 95 manual surface labels remain unknown; 91 manual weather
  labels remain unknown and four adverse. Station coverage and exposure
  remain limitations, and no paved-road calibration follows.
- Whole-activity timing compares only identical eligible masks. For full
  weather, 30 covered activities had mismatched solver-failure masks at 10 m
  (28 at 2 m); two activities had no eligible weather. On the common 13
  comparable activities (nine training, four validation), equal-activity
  mean absolute modeled-interval timing error was 10.0176% for matched zero
  wind, 8.6383% for nominal 10 m weather, and 9.3252% for 2 m weather.
  Mean modeled moving-distance coverage was 76.32%; this is not full elapsed
  time. Nine of 13 improved with either weather variant. For wind-only, the
  separate common 14-activity subset gave 9.6426%, 7.8632% and 8.5510%,
  respectively; these 14 are not the same cohort as the 13 full-weather rides.
- On the common 70 comparable segments across 36 activities, equal-activity
  speed MAE was 1.6274 m/s at matched zero wind, 1.6890 m/s at nominal 10 m,
  and 1.6264 m/s at 2 m. The strong-or-gusty stratum (seven segments, four
  activities) worsened from 1.1295 to 1.8533 and 1.5115 m/s, respectively.
  These selected, single-rider results show sensitivity, not a general
  improvement or a safe universal correction. Next gates are synchronized
  failure-aware activity comparison, better representative weather coverage,
  independently confirmed paved surfaces, and untouched holdout validation.
- Both private reports, maps and their recorded implementation hashes were
  checksum-verified; they retain exact GPS and must not be shared. Full
  available test suite: 268 passed, 12 database-dependent skips.
- On the 12 activities comparable across both wind heights and both density
  variants, mean absolute modeled-interval timing error was 10.06% without
  wind, 8.13% at 10 m wind-only, 8.67% at 10 m with density, 8.87% at 2 m
  wind-only, and 9.40% at 2 m with density. Mean moving-time coverage was
  74.65%. Across 70 common segments, 10 m full weather worsened speed MAE
  from 3.64 to 3.78 mph; 2 m full weather was effectively unchanged at
  3.64 mph. Aggregate timing gains do not imply better local speed predictions.

Follow-up, frozen earlier-year wind comparison (2026-12-20):
- No unadjusted wind arm. Fixed-density calm vs 2 m wind, identical measured
  intervals and rider parameters; net finish error is secondary. Selection,
  exclusions and metrics are specified in `tools/physical_model/README.md`.
- The prior-year archive yielded 678 preselected windows across 226 rides.
  The cached October pilot matched 38 of 54 windows across 15 of 18 rides.
  Equal-ride duration-weighted absolute speed error increased from 2.75 to
  3.11 mph; only 4/15 rides improved. Tailwind bins regressed across all
  three grades. These are replay diagnostics on one rider, not optimal power
  targets or grounds to tune a universal wind or CdA correction.

Progress 2026-12-01, exploratory personal temperature/CdA sensitivity:
- Added an offline, opt-in segment replay using the checksummed 2 m-wind
  weather experiment. Segment-mean temperature scales CdA linearly from no
  uplift at 20 C to a capped cold uplift at 0 C. A training-only grid selects
  at most 10% at 0 C by equal-activity segment speed MAE; the applied
  illustrative adjustment is half the selected value, capped at 5%.
  Temperatures do not establish clothing or a measured personal CdA.
- All compared candidates use the same eligible interval masks, at least
  95% sample weather and modeled-distance coverage. The search used 61
  training segments from 30 activities; eight validation segments from six
  activities were kept separate. Twenty-six development segments lacked the
  required weather coverage. The 25 holdout segments remain closed.
- The training search reached its 10% upper boundary, so an optimum was not
  identified. Its halved illustrative curve is +5% at 0 C, +2.5% at 10 C,
  and zero at or above 20 C. Training speed MAE changed from 1.8551 to
  1.8347 m/s, and validation speed MAE from 0.8144 to 0.8123 m/s. Mean
  absolute modeled-interval time error changed from 11.7032% to 11.4198%
  for training and 5.8921% to 5.8575% for validation. These are averages of
  segment errors within each equally weighted activity, not full-ride timing.
- The five coldest-band validation segments (0 to <10 C, three activities)
  worsened slightly: speed MAE 0.8877 to 0.8904 m/s. All surfaces are unknown;
  wind, shelter, position, braking and surface confound the sensitivity.
  The tiny aggregate validation change does not establish a clothing effect
  or a safe rider calibration. No universal/default or runtime behavior changed.
- The private report records source/implementation hashes and shows baseline
  and adjusted speed/time plots with grade, power, headwind and directional
  wind/segment maps, including the worst regression. Keep its exact GPS local.
- Validation: 66 focused tests and 271 full-suite tests passed; 12
  database-dependent tests skipped.

### Outstanding Deployment Requirements and Decisions

Requirements before a multi-user deployment:
- Provision the production PostgreSQL and web service, configure
  `TOKEN_ENCRYPTION_KEY`, Strava credentials, and the registered production
  callback, then run the authenticated Course -> Segment -> Rider -> Optimize
  smoke test.

Completed 2026-10-16:
- Rider cache writes and reads use authenticated application `user_id`; the
  schema adds `users` and rider-row foreign keys, and guest sessions never read
  cached athlete data.
- Persisted optimization results require an owner and carry a `users` foreign
  key. Ownerless legacy rows are inaccessible through the application API.
- A UI boundary regression proves committed rider mass plus bike mass, CdA, and
  Crr construct `CourseOptimizer`.
- The supported MVP launch path is a fresh PostgreSQL database. No legacy SQLite
  database is present in the repository to migrate. Importing external legacy
  SQLite data remains unsupported until its orphan and non-finite JSON handling
  is validated separately; do not attach legacy data to the initial deployment.

Product/deployment decisions that require owner input before changing direction:
- **Course visibility (revised for Strava policy compliance):** Strava-derived
  courses are private to the importing application user and deduplicate only
  within that user's library. Shared demo, sample, and uploaded non-Strava
  courses may remain ownerless. Legacy ownerless Strava rows are hidden.
- **OAuth scaling (MVP decision):** use one non-sleeping web instance. Issued
  OAuth states live in process memory, so horizontal callback routing remains
  unsupported until shared durable state is added after MVP.

### Strava Public-Beta Readiness

Implemented compliance controls:
- The pre-OAuth screen explains the requested `read`,
  `activity:read_all`, and optional `profile:read_all` scopes; accepted scopes
  are persisted and incomplete grants show a reconnect action.
- Privacy/data-use, support, logout, and disconnect controls remain available
  from the page footer.
- **Log out** remains non-destructive. **Disconnect Strava and delete my data**
  requires an explicit confirmation, calls Strava deauthorization, then deletes
  the local user and all cascading private data. If Strava is unavailable,
  local deletion still completes and the user is directed to Strava's connected
  apps page.
- Strava-derived courses and segmentations are owner-private. Shared non-Strava
  courses remain available to guests.
- API calls interpret authentication/scope failures and Strava's overall/read
  rate-limit headers. HTTP 429 responses show current usage when supplied,
  quarter-hour retry guidance, and a cached/manual-data recovery path.
- The authorization action uses the required **Connect with Strava** wording.
  Its unmodified orange SVG is sourced from Strava's official Connect with
  Strava button package. Do not replace it with a custom or altered logo.

Deployment and new-user checklist:
1. Create the Render service and fresh PostgreSQL database from `render.yaml`;
   enable backups and keep exactly one non-sleeping web instance.
2. Generate a production `TOKEN_ENCRYPTION_KEY`. Configure it with production
   Strava credentials, the final HTTPS `STRAVA_REDIRECT_URI`, and a monitored
   `APP_SUPPORT_URL`.
3. In Strava API settings, register the deployed hostname as the Authorization
   Callback Domain. Verify that the redirect URI resolves to the canonical app
   and that OAuth state survives the round trip.
4. Confirm Strava athlete capacity before invitations. New apps begin at one
   connected athlete; complete Strava's self-service steps for capacity ten and
   submit the app for Strava review before athlete eleven.
5. Budget and monitor application-wide quotas. The self-service upgraded limits
   are 200 read requests per 15 minutes and 2,000 per day, plus 400 overall
   requests per 15 minutes and 4,000 per day. Keep profile verification and PB
   refresh explicit and separate; ordinary reruns must use cached data.
6. Run guest and authenticated Course -> Segment -> Rider -> Optimize smoke
   tests. With two accounts, verify that each sees only their own Strava course
   for the same segment ID while both can see a shared sample course.
7. Exercise denied-scope, expired-token, and mocked/controlled 429 paths. Verify
   reconnect and retry guidance without exposing credentials or tracebacks.
8. Exercise destructive disconnection once with Strava reachable and once with
   deauthorization unavailable. Confirm private rows are deleted in both cases.
9. Verify the public privacy notice, monitored support destination, Strava
   policy links, and mobile-width layout before inviting beta users.
10. Start with a small invited beta below the approved athlete capacity. Monitor
    Render health, PostgreSQL storage/backups, Strava quota headers, disconnect
    failures, and support reports before expanding.

Current official references:
- Strava getting started and athlete capacity:
  <https://developers.strava.com/docs/getting-started/>
- Authentication and accepted scopes:
  <https://developers.strava.com/docs/authentication/>
- Rate limits: <https://developers.strava.com/docs/rate-limits/>
- API policy: <https://www.strava.com/legal/api_policy>
- Brand guidelines: <https://developers.strava.com/guidelines/>

## Exit Criteria for MVP
- End-to-end app path works from Course -> Segment -> Rider -> Optimize
- Strava auth and data ingestion happy path succeeds
- DB load/save/reload works for courses and rider settings
- Core optimization comparison renders without manual patching

## MVP Streamlit UX Workplan

### Platform Decision
Keep Streamlit for the MVP. It remains the fastest way to deliver the current
Python-heavy workflow without introducing a separate frontend and API contract.
Re-evaluate NiceGUI, Dash, or FastAPI + React after the MVP based on observed
UX limits, deployment needs, and whether the app becomes multi-user.

Streamlit's constraints are understood:
- Each interaction reruns the script from top to bottom.
- Widget state and domain state can become entangled.
- Fine-grained layouts, transitions, routing, modals, responsive behavior, and
  asynchronous work are limited.
- Broad tabs tend to feel like notebook controls instead of a guided workflow.

The MVP response is to design around those constraints rather than migrate the
UI framework now.

### Target Experience
- A persistent top workflow navigator for Course -> Segment -> Rider -> Optimize.
- One focused workspace at a time instead of four simultaneously rendered tabs.
- A persistent course/rider summary visible throughout the workflow.
- Forms that commit related values together and distinguish draft inputs from
  applied domain state.
- Explicit buttons for every API call and expensive calculation: Fetch,
  Process, Calculate, Apply, Optimize, and Re-optimize.
- Clear empty, loading, success, stale-result, and failure states with an
  actionable recovery message.
- Existing optimization results remain visible while parameters are edited;
  edits mark results stale and replacement occurs only after an explicit run.

### Implementation Principles
- Keep physics, course, rider, optimization, and chart builders independent of
  Streamlit. Streamlit modules orchestrate them but do not own domain logic.
- Route workflow state transitions through `pages_vibe/tabs/_workflow.py`.
- Store only committed values in canonical `vibe_*` state; use widget/form keys
  for drafts.
- Never trigger Strava, database writes, curve fitting, segmentation, or
  optimization from an ordinary widget rerun.
- Preserve the last valid result when a new operation fails.
- Optimize desktop first for the MVP, while ensuring controls stack cleanly on
  narrow screens and no information depends on hover alone.

### Phase 1 - Guided App Shell (Must Have)
Target: `pages_vibe/01_Race_Lab.py`, `pages_vibe/tabs/state.py`, and
`pages_vibe/tabs/_workflow.py`.

- Replace the four top-level `st.tabs` with a tab-styled workflow navigator
  backed by a single `vibe_active_step` value.
- Render only the active step's module.
- Show completion, current, blocked, and stale states in the rail.
- Allow revisiting completed steps; block forward navigation only when a true
  prerequisite is missing.
- Add a compact persistent summary containing course, distance, segmentation,
  rider CP/W', CdA, Crr, and result status.

Acceptance criteria:
- Only one workflow module renders per rerun.
- Refreshing the page preserves the current step for the session.
- A user can always see what is complete, what is required next, and which
  course/rider configuration is active.

### Phase 2 - Explicit Commit and Action Boundaries (Must Have)
Targets: all four modules under `pages_vibe/tabs/`.

- Group related editable controls in `st.form` where live preview is not needed.
- Course: require explicit buttons for CSV processing, database loading when
  appropriate, and Strava segment fetch. Entering or changing an ID must not
  call the API.
- Segmentation: keep draft strategy/parameters separate from the applied
  segmentation; apply only on button click.
- Rider: retain immediate local CdA preview for height/bike/position changes,
  but require explicit Calculate or Import actions for all power methods and
  Strava calls.
- Optimize: remove first-visit auto-run. Require Optimize/Re-optimize and retain
  the previous results while controls are edited.
- Disable duplicate submissions while an operation is running where Streamlit
  supports it.

Acceptance criteria:
- No API call or expensive calculation occurs from changing a regular widget.
- Every operation has an unambiguous primary action.
- Cancelling or abandoning draft edits cannot silently mutate applied results.

### Phase 3 - Durable Results and Stale-State Model (Must Have)
Targets: `pages_vibe/tabs/_workflow.py`, `pages_vibe/tabs/state.py`, and
`pages_vibe/tabs/tab_optimization.py`.

- Track a lightweight input signature or revision for course, segmentation,
  rider, and optimization settings.
- Mark results stale when committed upstream inputs change instead of clearing
  the result immediately.
- Display the previous result with a visible "Inputs changed" status and a
  Re-optimize action.
- Replace stored results atomically only after a successful optimization.
- Provide an explicit reset/new-analysis action rather than relying on implicit
  downstream state deletion.

State and navigation contract:
- Navigation-only actions update `vibe_active_step` and never revise committed
  inputs, stale a result, call an API, or start computation.
- Committed course, segmentation, rider/physics, and optimization settings own
  separate revisions. A successful result stores the revisions and lightweight
  rider/course display context that produced it.
- Upstream commits invalidate current prerequisites where necessary but retain
  the last result. The Optimize workspace remains reachable to inspect stale
  output, and replacement occurs only after a complete successful rerun.
- New analysis is the explicit clearing boundary for course, segmentation, and
  results; authentication and the rider profile remain available.

Acceptance criteria:
- Parameter edits never make a valid result disappear unexpectedly.
- Failed recalculation leaves the last valid result available.
- Export clearly identifies whether it represents current or stale inputs.

Completed 2026-10-16: the canonical Race Lab combines a status-aware top
navigator with single-workspace rendering. Result signatures now distinguish
navigation from committed state changes, preserve stale results and their chart
context, label exports, and keep the prior result after failed recalculation.

### Phase 4 - Feedback and Layout Polish (Should Have)
- Standardize operation feedback: pending spinner/status, success confirmation,
  concise failure summary, expandable technical detail, and recovery action.
- Replace passive gating messages with a direct action such as "Go to Course"
  or "Apply Segmentation".
- Use consistent button labels and hierarchy across steps.
- Keep key charts and summary metrics above detailed tables.
- Use compact expanders for advanced parameters and diagnostics.
- Verify narrow-screen stacking, label wrapping, chart sizing, keyboard focus,
  and color contrast.
- Preserve an explicit guest path: shared stored courses, CSV upload, default
  segmentation controls, and prefilled/manual rider setup work without Strava
  authentication. Strava fetch, verification, and athlete import remain
  authenticated-only actions.

Acceptance criteria:
- Course -> Segment -> Rider -> Optimize can be completed without guessing the
  next action.
- Errors explain what the user can do next without exposing a traceback by
  default.
- The primary workflow remains usable at desktop and narrow browser widths.

Completed 2026-10-16: guest and authenticated-only actions are clearly
separated, shared-course database failure preserves the CSV workflow with an
actionable error, and the developer deployment toolbar is removed. A live
desktop and 390px-wide walkthrough verified no horizontal overflow and completed
CSV Course -> default Segment -> default Rider -> Optimize without guidance.
Public starter courses now exclude schematic Zwift approximations; verified
real-world routes use OSM geometry with explicit normalized or open-DEM
elevation provenance.

### Phase 5 - MVP Validation and Migration Decision
- Add focused tests for workflow transitions, stale-result behavior, and action
  boundaries around Strava and optimization calls.
- Add a UI-to-optimizer integration regression proving committed rider mass plus
  bike mass, CdA, and Crr reach `CourseOptimizer`.
- Run the canonical test suite and a manual happy-path/error-path walkthrough.
- Record rough timings for course processing, Strava fetch, segmentation, and
  optimization so slow operations are visible and cancellable where practical.
- Conduct a short usability pass with at least one rider unfamiliar with the
  implementation.
- After MVP feedback, prototype one representative screen in the leading
  alternative framework before deciding on migration.

MVP UX exit criteria:
- A first-time user completes the core flow without developer guidance.
- No network or compute-heavy work starts without an explicit action.
- Current inputs, applied inputs, and stale results are visibly distinguishable.
- The last valid optimization remains inspectable during parameter refinement.
- The canonical Course -> Segment -> Rider -> Optimize path passes smoke tests.

### Deferred Companion Output
An interactive Plotly HTML race report remains a valuable post-MVP companion,
not a replacement for the application. It can provide portable maps, charts,
hover details, pacing tables, and summary metrics, but new segmentation,
optimization, Strava access, and database writes still require a Python runtime.

## Notes
- PROJECT_ROADMAP.md is strategic/long-range.
- This file is the operational status source for near-term execution.

## Validation Commands
- Full unit suite: `.venv/bin/python -m pytest tests/tests/`
- Optimization boundary contract:
  `.venv/bin/python -m pytest tests/tests/test_optimization_boundary_contract.py -v`
- App smoke test: `.venv/bin/python -m streamlit run main.py`
