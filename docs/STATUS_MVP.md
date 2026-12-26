# MVP Status (Operational Source of Truth)

Last updated: 2026-12-01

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
- Keep Streamlit as the functioning reference while the custom frontend is
  reviewed and rebuilt
- Revised 2026-12-01: proceed toward a genuine React + TypeScript + Vite
  frontend with a FastAPI integration boundary. Review working React design
  mockups first; keep Streamlit as the functional reference during migration.
- Use this file as the only active implementation workplan

## Active Priority
**Next review gate:** compare the three working React + TypeScript + Vite
mockups, select/refine the Atelier + Contour composition, then proceed to the
FastAPI integration work. The Streamlit result slice is already implemented as
a functional reference. Production gates and external-user checks remain
required; the mockups do not establish backend feature parity.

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
Detailed execution and model handoff:
[Frontend Rebuild Workplan](./FRONTEND_REBUILD_WORKPLAN.md).
This explicitly requested document contains the current branch/runtime facts,
Atelier + Contour design brief, proposed API/state/job contracts, phase gates,
validation matrix, and a copy-paste MAI Code continuation brief. This status
document remains the master operational index.

**Revised by owner direction, 2026-12-01:** rebuild the frontend with React +
TypeScript + Vite, using Atelier's approachable coaching and Contour's map-first
workspace. The previous Streamlit-native result slice is a functioning reference,
not completion of the requested frontend rebuild.

**Review progress:** working React mockups were delivered and positively received.
The next working direction is Course Room's map-first shell with Field Notes'
coaching tone. The owner selected that blend for initialization, direct
starter-plan entry, and a Phase 0 + real-starter-course/manual-rider slice.
The product root now uses actual geometry through FastAPI and keeps the design
studies behind `?design=1#...`. It supports explicit terrain tuning, real
constant/variable optimization jobs, target-watt results and stale
recalculation. Jobs are bounded and in-process, so API-restart persistence,
Strava, authenticated storage, uploads, and production jobs remain pending.
The active course is now a primary header control. Its drawer makes the three
course-source paths explicit: real starter courses, a visibly gated Strava
segment flow, and a visibly gated CSV upload flow. Opening or switching a source
does not make a Strava or upload request.
The default product view contains no pre-result "steepest climb/descent" or
effort selectors: after selecting a course and reviewing rider/terrain setup,
the prominent action is Optimize plan. Target-effort selectors appear only
after a successful result.

`frontend/` provides three distinct compositions:
- **Route Studio:** a compact navigation rail, prominent map with section cards,
  a coordinated coaching panel, and a pacing timeline.
- **Field Notes:** an editorial rider briefing, arched course illustration,
  memorable riding rules, and a supporting profile.
- **Course Room:** an immersive map workspace with a floating briefing,
  selected-section callout, docked profile, and explicit mobile map/briefing views.

The three design-reference routes share synthetic data and interactive
map/profile/card selection. The product root separately uses real starter geometry.
Course/rider dialogs preserve draft versus applied inputs, explicit preview
updates, previous-plan warnings, and synthetic CSV provenance. No real API,
Strava, account, persistence, or optimization connection is implied. Their timing
figures remain illustrative after edits; mock target scaling is not physics.

The intended backend is FastAPI around existing Python
domain code, with explicit job status, server-side user/session ownership, and
validated persistence/OAuth behavior. Do not port Streamlit session orchestration
into API routes or call the mockups production-ready. No backend migration is
part of the design-mode routes.

Mockup validation: TypeScript checks and the Vite production build pass; seven
focused fixture/snapshot/export tests passed in the original prototype. The
initialized product slice adds real-domain/API-boundary coverage for 15 total
frontend tests and an eight-test FastAPI contract set. Real-browser checks covered all
three layouts at 1440px, 768px, and 390px, including pointer-linked map/profile
selection with no horizontal page overflow. Keyboard navigation, native dialog
focus, draft cancellation, stale snapshots, explicit updates, actual demo CSV
download, and the mobile map/briefing switch passed. No external runtime
requests or browser exceptions were observed. This is prototype validation,
not an accessibility certification or production-readiness claim.

The motivation for replacing Streamlit's UI layer:
- Each interaction reruns the script from top to bottom.
- Widget state and domain state can become entangled.
- Fine-grained layouts, transitions, routing, modals, responsive behavior, and
  asynchronous work are limited.
- Broad tabs tend to feel like notebook controls instead of a guided workflow.

The existing Streamlit workflow remains available while the new design is
evaluated. Earlier Streamlit phases and validation below describe that reference
implementation; they do not establish React/API feature parity.

### Selected Design Direction: Atelier + Contour (2026-11-30)

**Product priority:** clear rider takeaways, graphical pacing explanations, and
course maps come before dense metrics. The main screen must answer "how should
I ride this course?" rather than present a wall of numbers.

**Owner-selected blend:** Atelier supplies approachable coaching, editorial
hierarchy, and calm styling; Contour supplies the map-first workspace and
coordinated route/profile exploration. The map is the main explanation surface,
not decoration beside a metrics dashboard.

This workplan began as a Phase 5 Streamlit refinement. The owner subsequently
approved a custom frontend rebuild, then requested working React examples before
implementation proceeds further. The concepts use synthetic data, not optimizer
output or completed user research. Backend integration and a final workflow
navigation choice remain pending approval of the new frontend direction.

Required information hierarchy:
1. **What to do:** two or three concise, course-specific takeaways, for example
   "hold back on the descent; spend your effort on the ridge climb".
2. **Where:** a prominent course map and elevation story with matching numbered
   landmarks and terrain colors. Use schematic labeling for virtual courses;
   never imply geographic accuracy for a schematic.
3. **How hard:** a stepped/line pacing illustration, clearly labeled target watts,
   distance, and CP reference. Pair above/below-CP effort with a plain-language
   explanation of spending/recovering energy; do not make a rider decode W'.
4. **Why it matters:** one outcome comparison with a named constant-power
   baseline and visible model assumptions. Report no gain or a slower strategy
   honestly; predicted savings are not a performance guarantee.
5. **Details on demand:** detailed W' balance, rider/physics values, segment
   tables, and diagnostics remain available without dominating the first view.

Public design references, interpreted rather than copied:
- [Strava route planning](https://support.strava.com/en-us/articles/15401971-how-do-i-create-and-manage-routes-on-the-strava-website):
  use familiar activity/course hierarchy, generous map space, and restrained
  high-contrast accents. Preserve our own identity and official Strava
  connection/attribution assets; do not imitate their logo or copy screens.
- [myWindsock](https://surface.mywindsock.com/): make the relationship between
  course location, physical demands, and the pacing decision visible through
  coordinated maps and timelines. This is an interaction cue, not scope for
  adding weather ingestion, wind forecasts, or unsupported modeled claims.
- [VeloViewer](https://veloviewer.com/): borrow memorable course silhouettes and
  climb landmarks, not its entire analytical density.

### Atelier + Contour UI Workplan (Streamlit Reference Slice)

#### Screen Composition

Desktop results:
1. A compact header retains Course -> Segment -> Rider -> Optimize navigation,
   the active course/profile context, and a visible current/stale result status.
2. One course-specific headline explains the riding strategy, for example
   "Save your effort for the ridge." A compact predicted-finish comparison names
   the constant-power baseline; do not lead with a row of unrelated metrics.
3. A wide course map sits beside a concise coaching panel. Numbered course
   moments identify where to push, settle, or recover. The panel explains the
   selected moment's location, target watts relative to CP, and riding action.
4. An elevation and stepped-power timeline spans the workspace below, using the
   same distance axis, numbered moments, and terrain colors as the map.
5. Two or three takeaway cards summarize the plan where the course supports
   them. Detailed W' balance, segment tables, assumptions, and CSV export remain
   reachable below; export must retain current/stale labeling.

Mobile results:
- Put the headline, comparison, and concise riding rules first, then the map,
  selected-moment explanation, and pacing profile. Do not copy the desktop
  side-by-side layout or hide essential guidance in a bottom sheet.
- Keep target watts and course locations readable without hover. Keep the
  page free of horizontal overflow; a detailed chart may scroll within a
  clearly labeled, keyboard-accessible region rather than shrink into a thumbnail.
- Use an explicit card/section selector as the common touch and keyboard path;
  map picking is an enhancement, not the only way to explore the plan.

Visual language:
- Atelier's warm neutral surfaces, evergreen text, generous space, and restrained
  editorial headings; Contour's prominent cartography and terrain annotations.
- One restrained warm accent for primary actions; route/terrain colors carry
  stable meaning across map, profile, and guidance rather than decoration.
- Reuse canonical terrain colors and labels rather than introduce a competing
  palette. Use numbers, text, and shape/dash cues as well as color, and preserve
  dark-theme readability and visible keyboard focus.
- Use familiar cycling-app hierarchy without copying Strava or myWindsock
  screens, logos, or proprietary graphics.

#### Delivery Sequence

| Slice | Dependency | Deliverable and completion gate |
|---|---|---|
| A. Riding story and display contract | Existing successful result snapshots | Implemented on `ui/atelier-contour`: deterministic contiguous moments and truthful detailed-time recommendations. |
| B. Map-first results slice | A | Implemented for review: real-data result map, numbered profile, takeaways, and coaching panel. Unfamiliar-rider validation remains pending. |
| C. Coordinated exploration | B | Explicit selector implemented; map/profile picking deferred in favor of a standard keyboard/touch control. |
| D. Workflow consistency and release validation | B; a recorded ship/defer decision for C | Apply the visual hierarchy to setup screens, validate desktop/mobile and regression cases, then revisit the framework decision with observed limitations. Deployment gates remain separate. |

**A - Riding story and display contract**
- [x] Use the same successful-result snapshot for the headline, map, advice,
  profile, and baseline. Editing the current rider/course must not mix new
  inputs into previous-result guidance.
- [x] Identify a small number of useful contiguous course moments using existing
  grade, distance, target power, CP, and W' outputs. Distinguish a recurring
  terrain-type ID from an individual occurrence; a highlighted climb must map
  to its actual course interval, not every occurrence of that terrain type.
- [x] Derive all labels and comparisons from the data. Use neutral location
  labels such as "Climb at 8.0 km" when landmarks are unavailable. Do not invent
  place names, recovery opportunities, gains, or a fixed three-rule story for
  flat/short courses.
- [x] Reuse existing domain calculations. Any extracted presentation helpers
  must be deterministic and independent of Streamlit; this work does not
  change optimizer physics, pacing constraints, or model defaults.

**B - Map-first results slice**
- [x] In `pages_vibe/tabs/tab_optimization.py`, replace the metrics-first result
  hierarchy with the composition above, retaining Optimize/Re-optimize,
  failure recovery, assumptions, and detailed export.
- [x] In `pages_vibe/tabs/_charts.py`, build pure result-map and pacing/profile
  figures from the same course intervals. Preserve a clear CP reference and
  explicit elevation/power units; do not imply elevation uses the power axis.
- [x] Show route direction/start and numbered moments consistently. If GPS is
  unavailable, explain that the map is unavailable and use the distance/profile
  view; clearly label virtual geometry as schematic.
- [x] Make the first view explain the plan with graphics and short instructions,
  not merely reskin the existing metric cards.

**C - Coordinated exploration**
- [x] Selecting a moment updates the advice and corresponding map/profile
  highlight, not committed inputs. Keep selection display-only and bound to the
  displayed result; navigation/selection must not fetch Strava, optimize, write
  to the database, or stale an otherwise current result.
- [x] Clear or remap selection when a successful replacement result arrives;
  retain prior-result context while a rerun is pending or fails.
- [x] Verify explicit selection before attempting linked chart events. Do not
  introduce fragile CSS/DOM overrides, a new UI framework, or dependency upgrades
  simply to imitate the prototype.

**D - Workflow consistency and release validation**
- [ ] Keep the current Course -> Segment -> Rider -> Optimize navigation,
  default preparation, and explicit commit/run
  actions. On Course, emphasize the selected route; on Segment, explain terrain
  choices in riding terms; on Rider, retain the power curve and cached-data
  provenance while grouping advanced physics details.
- [ ] Limit the shell update in `pages_vibe/01_Race_Lab.py` to layout and visual
  hierarchy. Preserve guest access, official Strava connection assets, privacy
  actions, and the persistent setup/result-status context.
- [x] Test focused presentation and AppTest behavior cases: course-interval
  alignment, current/stale snapshots, failed rerun, no/slower improvement,
  flat terrain, missing GPS, virtual courses, and selector action boundaries.
- [ ] Walk through guest and authenticated flows at desktop and 390px mobile
  width. Check keyboard focus, non-hover labels, dark/light contrast, and chart
  inspection. Record unfamiliar-rider feedback before broadening the redesign.

Acceptance checks for the rider usability pass:
- [ ] From the first results view, a rider can explain where to ease off, where
  to push, and why, without opening a technical table.
- [ ] A rider can locate a highlighted climb on both the map and elevation/pacing
  view and find its target watts relative to CP without relying on hover.
- [ ] A rider can name the comparison baseline, distinguish prediction from
  guarantee, and identify whether the displayed plan uses current or old inputs.
- [ ] Mobile takeaway text and target labels are readable without horizontal
  page scrolling; detailed plots remain inspectable.
- [ ] Non-improving strategies and courses without meaningful terrain changes
  receive truthful explanations, not fabricated positive coaching.

Out of scope for the Streamlit reference slice: weather ingestion/forecasting, new wind modeling,
route editing, social feeds, saved-plan-library expansion, new export formats,
and framework migration. Real course data replaces prototype fixtures during
implementation; a selected visual direction is not evidence of deployment or
model validation.

Implementation note (2026-11-30): this branch starts from upstream's October 25
layout refinement, including default preparation on forward navigation and the
one-shot Optimize navigation action. Those behaviors are preserved rather than
reverting to the earlier blocked-step concept. Selection of a course moment is
display-only and never requests optimization. Result metadata now snapshots the
course name, schematic-map status, and a successful-result revision so stale
guidance cannot adopt an edited course or rider and new results reset selection.
The map uses the chosen detailed simulation's GPS, not the current course frame.
The slower variable strategy is never presented as the recommended faster plan;
CSV export follows the recommendation and identifies both strategy and input status.

Completed reference scope: Streamlit-native result composition and supported light/dark theme
settings; no custom DOM/CSS overrides, new dependencies, physics changes, or
Strava requests. The existing detailed comparison, assumptions, and labeled CSV
export remain available. Direct map clicking, broader setup-screen restructuring,
authenticated browser checks, and unfamiliar-rider usability checks remain
deferred/pending; this is not a claim that every workplan checkbox is complete.

Validation on `ui/atelier-contour`:
- Full suite: **241 passed**, using the isolated disposable PostgreSQL database
  `pace_yourself_ui_test_96d9f530`. Ten warnings are existing test-return and
  pandas deprecation warnings; no test was skipped in this run.
- Live guest walkthroughs optimized Box Hill and Central Park Full Loop using
  the real starter-course pipeline. Geographic maps rendered successfully with
  WebGL enabled; keyboard selection updated the matching map/profile interval
  without staling results or starting another optimization.
- Browser checks at 1440px, 768px, and 390px found no horizontal page overflow or
  runtime exceptions. Both configured light and dark themes rendered. Real
  authenticated OAuth/API interaction and unfamiliar-rider usability remain
  unverified, not implied by the guest and mocked/integration coverage.
- React/FastAPI connected slice: **249 Python tests** pass with disposable
  PostgreSQL; the Vite production build and **15 frontend tests** pass. Live
  Central Park constant/variable jobs produced real target watts and completion
  comparisons. Changing terrain to 10 equal sections correctly marked the prior
  result stale, preserved it, and completed a replacement job. The responsive
  result rendered at 390px without page overflow. Applying Alpe d'Huez immediately
  refit the Leaflet/OpenStreetMap.DE basemap to the new 700-point route while the
  Central Park result remained visibly stale. A dedicated constant-vs-variable
  elapsed-time comparison chart now follows the power/elevation plot and calls
  out CP, constant target power, variable outcome, and final time gain.
  Result charts now have compact/expanded map modes, guarded map exploration,
  sticky Map/Analysis/Time navigation, direct analysis jumps, and smart
  post-completion scrolling when the rider remains idle during computation.
  Current jobs are process-local.

### Target Experience
- Lead with actionable rider guidance and a graphical course/pacing story;
  numeric summaries support the explanation rather than replace it.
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
  implementation, using the rider-first acceptance checks above.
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
