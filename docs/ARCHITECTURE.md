# Architecture (Condensed)

## Frontend Rebuild (Initialized Real-Data Slice)
The owner selected React + TypeScript with Vite for a genuine custom frontend,
not a Streamlit reskin. `frontend/` contains three working Atelier + Contour
layout studies: Route Studio, Field Notes, and Course Room. The product root is a
single Course Room/Field Notes composition; the three studies are retained under
`?design=1#...` routes. React owns draft course/rider state and selected
course-context markers.

FastAPI under `app/api/` now exposes real starter-catalog geometry and explicit
manual-rider validation, explicit segmentation previews, and guest-scoped
optimization jobs. Vite proxies same-origin `/api` calls to port 8000 in
development. The map/elevation SVGs consume processed GPS coordinates rather
than synthetic route shapes. Optimization uses the existing `CourseOptimizer`
and detailed simulation, then serializes the recommended immutable snapshot.
A cookie marks the current guest session; jobs are held by a bounded single-worker
in-process executor and are lost on API restart. No durable guest workspace is
persisted yet.

Strava, PostgreSQL-backed workspace/job storage, production course ingestion,
and authenticated persistence are not connected. Design routes remain synthetic
and explicitly labeled. Vite builds a static bundle. The real product map uses
Leaflet with muted OpenStreetMap.DE tiles, required attribution, automatic route
fitting, grade-colored route overlays, and selected-interval highlighting. The
tile pane is intentionally desaturated/low-contrast beneath the route. If
tiles fail, the actual route remains visible against a neutral surface.
Production tile-provider terms remain a deployment review item.
Deployment/auth/job-state contracts and the durable worker remain to be
implemented. The Streamlit runtime below remains the functional workflow reference.

## System Overview
Pace Yourself's working reference is a Streamlit application for cycling course
optimization. The new React frontend is being built alongside it through a
typed FastAPI boundary; it does not yet replace the complete reference workflow.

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

## Active Module Boundaries
### UI
- `frontend/src/ProductApp.tsx`
- `frontend/src/realGraphics.tsx`
- `frontend/src/api/client.ts`
- pages_vibe/01_Race_Lab.py
- pages_vibe/tabs/state.py
- pages_vibe/tabs/tab_course.py
- pages_vibe/tabs/tab_segmentation.py
- pages_vibe/tabs/tab_rider.py
- pages_vibe/tabs/tab_optimization.py

### Domain/Core
- `app/api/main.py`
- `app/api/services.py`
- `app/api/schemas.py`
- `app/api/jobs.py`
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
- `pages_vibe/tabs/_pacing.py` derives the rider-facing story from successful
	detailed simulation results. Detailed grades are decimal; highlighted moments
	are contiguous course occurrences, not merged recurring terrain IDs. It
	recommends the faster detailed strategy and does not fabricate time savings
	or energy recovery.
- Result map, power/elevation profile, and coaching share the chosen detailed
	simulation. Course name and virtual-map status are snapshotted with the rider;
	a successful-result revision resets the display-only moment selector.
	Selection does not commit inputs or trigger network/optimization work.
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
