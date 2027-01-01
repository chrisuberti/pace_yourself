# Architecture (Condensed)

## System Overview
Pace Yourself is a cycling course-optimization application with shared Python
domain logic. Streamlit is the production fallback; the React/Vite course
workspace is being delivered incrementally over the FastAPI boundary in
`app/api/`.

The approved interaction direction is the
[Map-First Build Spec](./MAP-FIRST-SPEC.md). Implementation order, child PR
ownership, and production acceptance are tracked in the
[Streamlit → React Transition Checklist](./REACT_TRANSITION_CHECKLIST.md).
`ui/course-workspace` is the coordinator/integration branch; Streamlit remains
deployable until the explicit cutover gate is approved.

## Runtime Flow
1. main.py starts the app and routes to Race Lab.
2. pages_vibe/01_Race_Lab.py initializes session state, authentication, the
   persistent Strava connection status/action, the top workflow navigator with
   embedded setup summaries, and the account footer.
3. Workflow modules handle feature domains:
- Course source/load and previews
- Segmentation preview/apply
- Rider profile setup
- Optimization execution and result visualization
4. Core domain logic in app/* performs course processing, physics simulation, optimization, persistence, and Strava integration.

The React course workspace runs independently:
1. `frontend/src/App.tsx` owns the guest course workspace and four-step shell.
2. Vite proxies `/api` to `app/api/main.py`.
3. `app/api/` validates browser contracts and calls the same `Course`, `Rider`,
   and `CourseOptimizer` domain services used by the fallback UI.
4. The frontend loads starter-course catalog/geometry, keeps the Leaflet route
   and elevation probe synchronized, previews all segmentation methods,
   validates a manual guest rider, and polls real optimization jobs.
5. Race results are distilled into duration-weighted category targets, then
   shown with power, cumulative-time, and W' charts plus CSV export. Private
   course access and account actions stay behind the authenticated boundary.

## Active Module Boundaries
### UI
- pages_vibe/01_Race_Lab.py
- pages_vibe/tabs/state.py
- pages_vibe/tabs/tab_course.py
- pages_vibe/tabs/tab_segmentation.py
- pages_vibe/tabs/tab_rider.py
- pages_vibe/tabs/tab_optimization.py
- frontend/src/App.tsx
- frontend/src/CourseMap.tsx
- frontend/src/ElevationDock.tsx

### HTTP Boundary
- app/api/main.py
- app/api/schemas.py
- app/api/services.py
- app/api/jobs.py

### Domain/Core
- app/course.py
- app/optimization.py
- app/cycling_physics.py
- app/physical_model_evaluation.py
- app/rider.py
- app/database.py
- app/auth.py
- app/strava_calls.py

## Data Contracts (High-Level)
- Course processing outputs normalized segment data used by optimization.
- Course point grades (including `gradient_smoothed`) are percentages. Canonical
  optimizer segments use decimal grades and meter distances; aggregated aliases
  `gradient_mean` and `distance_sum` use percentages and kilometers. Conversion
  follows the input schema, never a value's magnitude.
- Optimization supports both constant power and variable pacing paths.
- `CourseOptimizer` owns the canonical steady-state speed, dynamic longitudinal,
  and W' transition kernels. Segment optimization uses steady-state speed;
  detailed result simulation carries speed continuously with bounded low-speed
  drive force and rotational-equivalent mass.
- Variable pacing uses a deterministic global-to-local search: differential
  evolution seeds low-dimensional terrain zones and constrained SLSQP refines
  all cluster powers. W' feasibility, a granular-simulation reserve, and
  nondecreasing power by average gradient are explicit constraints.
- The canonical UI passes total system mass (rider plus bike), CdA, and Crr into
	`CourseOptimizer`; legacy callers retain documented constructor defaults.
- Segment and detailed simulations intentionally differ in motion treatment:
  segment optimization uses equilibrium speed while detailed simulation includes
  acceleration and momentum. Both use the same rider mass, CdA, Crr, power, and
  exponential W' recovery inputs.
- Exact elapsed-time equality is not required when point-resolution and
  segment-average inputs use different discretizations. Kernel and rider-input
  parity are the contract; detailed simulation is the canonical final comparison
  layer.
- Detailed simulation is the common comparison layer for final strategy
	visualization.
- Recorded-activity evaluation fetches one aligned set of Strava streams,
  excludes non-device-power and matched group rides from primary calibration,
  and reports modeled coverage and failures rather than silently filling invalid
  samples.
- Full-history activity ingestion, archival, replay, and segmentation live under
  `tools/physical_model/`. They are tracked local-development utilities and are
  not imported or exposed by the MVP Streamlit runtime. Athlete data and derived
  datasets remain outside the repository.
- Consented rider datasets may improve and validate the universal physical
  model. Rider- or bike-specific calibration remains a separate overlay and
  never silently changes universal defaults.
- Offline grade evaluation derives interval rise/run from distance-smoothed
  elevation, retaining raw Strava grade and explicit sensor-quality flags.
  Smoothing uses a truly uniform <=1 m grid, centered elevation filters, and
  independent contiguous moving blocks; interval grades conserve smoothed
  elevation work. The shared `app/grade.py` kernel now also processes new
  `Course` inputs with a 40 m full window. Stored preprocessed courses are
  unchanged; `grade_method="legacy"` retains the historical point-count path
  for reproducible comparisons. The evaluation layer does not modify CdA/Crr
  or the optimizer force kernels; it calls the production kernels as they
  exist on master, including the signed-drag fix landed in Slice 1.
- `tools/physical_model/grade_cohorts.py` freezes checksummed moderate/stress
  membership and whole-activity route-group splits before comparing 20/40/75/100 m
  windows. Manual per-segment weather/surface annotations have source/confidence
  and immutable per-experiment snapshots. Missing context stays unknown, not
  assumed calm/paved; the holdout remains unopened.
- Evaluation weights activities equally within split/weather/surface strata.
  Representative local reports pair distance-axis line plots with offline GPS
  maps, highlighted segments, direction and a separate full-route side panel.
  Notes and legends have their own panel rather than overlapping plots. They fetch no
  map tiles and remain private; masks on full-route endpoints do not make exact
  segment maps safe to publish. Weather/surface APIs remain separate subsequent
  workstreams, and a single-rider result cannot establish universal constants.
- Workstream B begins as local-only weather-cache import and replay tooling.
  `app/weather.py` normalizes wind vectors and interpolates conditions in space/
  time, projects incoming GPS bearings, and computes moist-air density from
  surface pressure without an extra altitude correction. Replay uses per-step
  wind/density only with explicit `use_weather=True`; no UI network path or
  default rider parameter changes are introduced.
- `weather_cache.py` imports authorized, already-downloaded Open-Meteo ERA5
  hourly responses into immutable, checksummed local entries with model,
  resolution, retrieval/source timestamps and attribution. It sends no requests
  or athlete locations. The weather evaluator keeps holdout closed and compares
  against a zero-wind baseline with identical missing-weather resets, reporting
  coverage/failures separately. A small public-station pilot has been measured;
  archive-level acceptance remains pending.
- `plan_weather_acquisition.py` verifies frozen sources and development streams,
  deduplicates private ERA5 grid/day demand into <=14-day batches and optionally
  audits real cache coverage with the shared direction/density interpolator.
  It rejects whole-activity holdout overlap and preserves manual annotations.
  Its checksummed output always marks acquisition blocked; private grid/date
  demand is not an uploadable request schedule. Provider acquisition must use
  approved public regional/station bulk inputs and local matching. There is no
  application network path. Sea-level pressure cannot stand in for surface pressure.
- The US research pilot may explicitly download a complete public calendar
  month of all 50 state ASOS networks, without athlete/station/route queries.
  The rate-limited downloader preserves checksummed raw daily responses and
  receipts; the offline importer preserves provider and missing-data provenance.
  Optional density estimation uses sample elevation and reported sea-level
  pressure, or explicitly labeled standard sea-level pressure when absent.
  These approximations never silently replace direct surface pressure, default
  runtime behavior or missing wind. IEM precipitation is intentionally unknown.
- For broader public months, a fixed nationwide one-degree station catalog is
  derived independently of routes from the verified public January reference.
  Full-month station batches are rate-limited and checksummed; a separate
  offline builder selects development dates, verifies provenance and keeps
  holdout closed. The evaluator reports equal-activity matched timing only for
  identical eligible intervals, with coverage and failures; this is not full
  elapsed time. Local maps use white travel arrows and amber air-flow arrows.
- Weather enrichment scales nominal 10 m mean wind vectors to 2 m before
  projecting them onto travel direction. Unadjusted wind is not a replay arm.
  The frozen earlier-year comparison holds density fixed and uses absolute
  interval speed error integrated over observed time, normalized per ride.
  Reference wind and gusts remain available for provenance/stratification;
  no shelter, atmospheric-stability or station-exposure correction is implied.
  Runtime defaults and universal parameters remain unchanged.
- A separate offline temperature/CdA sensitivity uses segment-mean
  temperature, a bounded training-only candidate grid and half the selected
  uplift. It checks matching masks and coverage, reports validation separately
  and retains exact-GPS plots locally. Unknown clothing, surface and wind
  confound the estimate; it is not deployed calibration or a universal default.

### Recurring Terrain Clustering
- `Course.preview_clustering_segmentation()` and `Course.auto_segmentation()`
	use the same deterministic clustering path.
- Features are robustly scaled smoothed gradient plus circular bearing
	(`sin`/`cos`), with user-controlled weighting and distance-based smoothing.
- Requested cluster types reuse the same `segment` ID wherever similar terrain
	recurs along the route; IDs are ordered from descending to climbing terrain.
- Minimum-run cleanup may absorb repeated short fragments but must not delete a
	requested terrain type. GPS gradient spikes are capped before fitting.

## State and Orchestration
- `pages_vibe/tabs/state.py` owns Streamlit session defaults and state access.
- `pages_vibe/tabs/_workflow.py` owns workflow transitions and prerequisite checks.
- `pages_vibe/tabs/_charts.py` contains pure Plotly figure builders with no
	Streamlit calls.
- The navigator renders exactly one workflow module per rerun. Forward navigation
  fills only missing local starter-course, segmentation, and rider defaults.
  Optimize navigation creates a one-shot explicit run request.
- Course, segmentation, rider, and optimization revisions define whether the
  last successful result is current or stale. Stale results retain their rider
  and course display context until a successful replacement or explicit reset.
- Network calls require explicit user actions. Optimization starts only from an
  explicit Optimize/Re-optimize navigation or workspace action.

## Persistence
- PostgreSQL is the runtime store. `app/auth_store.py` owns `users` and
  `strava_tokens`; `app/db.py` provides per-operation connections for
  `app/database.py` and `app/rider.py`.
- PostgreSQL conversion and application-user ownership are implemented. The
  supported initial deployment uses a fresh PostgreSQL database.
- `courses` stores raw and processed route data plus summary metadata.
- `course_segmentations` stores named segmentation methods, parameters, and
	segment data associated with a course.
- `optimization_results` caches rider inputs, optimization parameters, results,
	and execution timing for a course/segmentation pair.
- Rider power efforts and profile data are managed separately by `app/rider.py`.
- Non-Strava courses and their terrain segmentations may be shared. Every
  Strava-derived course is private to `courses.owner_user_id`; its segmentations
  inherit privacy through course access checks. Rider caches and optimization
  results are also private. All private rows use application `user_id`
  ownership backed by `users` foreign keys. Legacy ownerless Strava courses and
  ownerless private rows are not returned by application queries.

### PostgreSQL Migration Order
1. Authentication: `users` and encrypted `strava_tokens` (implemented).
2. PostgreSQL rider/course/segmentation/result storage (implemented).
3. Enforce rider ownership by application user and define explicit shared/private
   course and segmentation policy (implemented).
4. Enforce result ownership and auth relationships at the schema boundary
   (implemented).
5. External legacy SQLite import remains unsupported for the initial launch.

## Strava Identity and Authentication Boundary
- PostgreSQL backs authentication and the rider/course/optimization stores.
  Ownership hardening and legacy data backfill remain separate work.
- `users` owns application identity and `strava_tokens.user_id` is a cascading
	foreign key. Access and refresh tokens are encrypted with
	`TOKEN_ENCRYPTION_KEY`; raw tokens are never stored in `.env` or logs.
- `pages_vibe/auth_ui.py` performs the authorize/callback flow, validates OAuth
  state, binds the returned `user_id` to the Streamlit session, explains
  requested scopes, and keeps logout separate from destructive disconnection.
- Issued OAuth states are single-use, expire after ten minutes, and are stored in
  process memory so they survive the Streamlit redirect/session boundary. Until
  that store becomes shared and durable, production must use one non-sleeping web
  instance; horizontal callback routing is unsupported.
- `app/auth.py` exchanges authorization codes, records accepted scopes,
  refreshes tokens per user, deauthorizes Strava, and deletes the local user.
  Cascading foreign keys remove tokens, rider caches, private courses and
  segmentations, and private results. `app/strava_calls.py` requires the user ID
  and converts scope/authentication and rate-limit responses into typed errors.
- `Verify Strava Account` calls `/athlete` only, then stores the athlete ID,
	name, optional profile weight, and profile-check time. It does not refresh PBs.
- `Refresh My Strava Data` is the explicit activity/power operation. It bypasses
	the local cache and stores best efforts, source, lookback, and a separate PB
	refresh timestamp. Ordinary reruns only read cached identity and efforts.
- Persisted rider profiles, best efforts, Strava courses, and optimization
  results use enforced application-user ownership. Only non-Strava courses and
  their terrain segmentations use the shared-library policy described above.
- Strava authentication is optional for the core Race Lab flow. Guest sessions
  may read the shared course/segmentation library, upload CSV data, and use
  prefilled or manually calculated rider profiles. Guest sessions cannot fetch
  Strava segments, verify an athlete, or import Strava power data.

## Legacy/Reference Areas
- archive/* and older page paths are reference-only and not canonical runtime.
- app/visualizations.py and app/visualizations_granular.py are retained for compatibility and reference, not active page rendering.

## Notebooks
- notebooks/* are retained for experimentation and validation.
- Production behavior must be implemented in app/* and pages_vibe/*.
