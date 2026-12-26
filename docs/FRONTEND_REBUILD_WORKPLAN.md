# Pace Yourself: Frontend Rebuild and Model Handoff

Updated: 2026-12-01
Purpose: self-contained implementation handoff from the current session to MAI Code.
Status: React product shell connected to real starter-course, terrain and rider
inputs plus local optimization jobs. Durable jobs, Strava, authentication and
persistence remain pending.

## 1. Executive Brief

Build a genuine custom cycling-planning application using **React + TypeScript +
Vite**, backed by **FastAPI around the existing Python engine**. Blend
**Contour's map-first workspace** with **Atelier's warm styling and clear rider
coaching**. Preserve the science and useful workflow behavior, not Streamlit's
buttons, stacked forms, or script-rerun interaction model.

The primary product question is:

> How should I ride this course, where should I change my effort, and why?

Show the riding takeaway, course location, and graphical pacing explanation
before detailed metrics. Do not build another screen of numbers.

The owner selected **Course Room's spatial layout with Field Notes' coaching
voice**, borrowing Route Studio's accessible controls. The product opens
directly into a starter-course workspace. Proceed with this blend; do not block
normal implementation on cosmetic details.

The default workspace is Optimize-first. It shows the route, setup facts and
course/rider/terrain entry points, but no "steepest climb", "strongest descent",
or effort selectors until the optimizer returns a result. Successful results
then expose one selector per target-power level and highlight every occurrence.

This detailed workplan was explicitly requested for model handoff.
[STATUS_MVP.md](./STATUS_MVP.md) remains the master operational status document;
record slice progress there and keep this document's contracts/current-state
notes accurate. Do not create additional overlapping workplans.

## 2. Start Here: Verified Repository State

### Active implementation checkout

```text
Repository: chrisuberti/pace_yourself
Implementation branch: ui/atelier-contour
Worktree: /Users/chris/code/pace_yourself-atelier-contour
Branch base: 7616def (upstream master when the branch was created)
Streamlit reference improvement: 2d3c968
React design prototypes: bf18632
```

At handoff preparation, the branch was clean at `bf18632` before these
documentation edits. Neither implementation commit has been pushed in this
session. This new handoff and its index updates are uncommitted unless a later
agent/user commits them. Verify status rather than assume it.

**Do not develop in the original checkout by accident.**
`/Users/chris/code/pace_yourself` remains on local `master`, behind its
remote-tracking branch, with existing edits in the instructions, status document,
and two skill files. Those edits were not discarded. Other worktrees also exist.
Do not overwrite, stash, reset, merge, or commit those unrelated changes.

The isolated worktree's ignored `.venv` and `.env` are links to the canonical local
configuration. They are not tracked or portable dependencies. Never expose their
contents, generate a replacement encryption key, or use the development database
for destructive tests.

### Existing previews

- React product: <http://127.0.0.1:5173/>
  - Route Studio reference: <http://127.0.0.1:5173/?design=1#studio>
  - Field Notes reference: <http://127.0.0.1:5173/?design=1#fieldnotes>
  - Course Room reference: <http://127.0.0.1:5173/?design=1#courseroom>
- Streamlit reference: <http://127.0.0.1:8502/>

Both returned HTTP 200 when preparing this handoff. Availability is local and
temporary, not a deployment guarantee. The 8502 process was deliberately started
guest-only to avoid sending OAuth callbacks to the separate canonical 8501 app.
Do not infer that Strava is broken from that review preview.

Do not kill an existing service by name or occupy its port without checking.
Start new review services on explicit free ports, verify readiness, and preserve
services the owner is using.

### Useful session artifacts, not runtime dependencies

```text
/Users/chris/.copilot/session-state/96d9f530-4314-40a7-becc-93de9acbd092/files/
  react-studio-desktop.png
  react-studio-mobile.png
  react-fieldnotes-desktop.png
  react-fieldnotes-mobile.png
  react-courseroom-desktop.png
  react-courseroom-mobile.png
  pace-yourself-design-directions.html
```

These are visual references. The real editable React app lives in the repository.
The earlier HTML presentation and Streamlit screenshots are not the new frontend.

## 3. What Exists, and What Does Not

| Area | Implemented now | Remaining |
|---|---|---|
| React application | Canonical Course Room/Field Notes product shell plus three design routes | Broader workflow parity |
| Map | Real GPS route projection, grade colors and course-context markers; schematic demo maps retained | Basemap policy and result pacing intervals |
| Pacing profile | Actual elevation geometry and course markers; synthetic demo profile retained | Actual simulation power and energy samples |
| Rider/course panels | Real starter picker and explicit manual-rider API validation | Full rider methods, library/imports and persistence |
| Results | Synthetic fixtures and fixed example timings | Python optimization, job state, real comparisons and recovery |
| Stale behavior | Local demo snapshot retained until explicit update | Server input identity, persisted snapshots, concurrent/out-of-order runs |
| Export | Clearly labeled synthetic CSV of displayed demo targets | Authorized server export matching the actual displayed result/strategy |
| Authentication | Existing Python/Streamlit Strava boundary | React/FastAPI sessions, callback/CSRF handling, logout/disconnect UI |
| Persistence | Existing PostgreSQL domain stores | API authorization, workspace/job lifecycle and appropriate migrations |
| Deployment | Existing Streamlit container/Render scaffolding | React bundle + API + worker deployment and production validation |

The product root calls FastAPI for starter courses and explicit manual-rider
validation. It still does not call the optimizer, Strava, or PostgreSQL. The
design references do not read `.env`; CP edits scale synthetic example watts and
timings remain fixed. All three design references use a common fictional
geometry/profile. Do not present that behavior
as a physical prediction or reuse it on production routes.

### Current initialized slice

The selected startup behavior is implemented:

- Product root `/` uses Course Room's spatial shell and Field Notes' coaching
  tone, with Route Studio-style accessible controls where useful.
- It opens directly into the real Central Park starter course.
- A real course can be applied from the full starter catalog.
- Manual rider input is submitted explicitly to FastAPI, then applied only after
  typed server validation and authoritative CdA calculation.
- Design-only layouts remain at `?design=1#studio`, `?design=1#fieldnotes`, and
  `?design=1#courseroom`.

New HTTP boundary:

```text
GET  /api/health
GET  /api/session
GET  /api/courses/starter
GET  /api/courses/starter/{slug}
POST /api/riders/manual/preview
```

The session endpoint sets an HttpOnly guest marker cookie. This first slice has
no server-side guest workspace store: course/rider state lives in React. Do not
claim durable guest persistence. Manual rider preview reuses CdA baselines without
instantiating `Rider`, so it cannot trigger an implicit Strava lookup.

### Prior and current validation evidence

- Streamlit/Python branch: **241 tests passed** with a newly created disposable
  PostgreSQL database. Ten existing test/pandas warnings remained. The temporary
  database was deleted after testing.
- React design baseline: `npm run build` passed; `npm test` passed 7 tests.
- Connected product slice: the full Python suite now passes **249 tests** with
  disposable PostgreSQL. The production frontend build passes and 15 frontend
  fixture/domain/API-contract tests pass. Eleven warnings remain in the Python
  run: existing test-return and pandas warnings plus the installed FastAPI
  test-client/httpx2 deprecation notice.
- Browser: three layouts at 1440px, 768px, and 390px; actual map/profile picking,
  keyboard selection, dialog focus, draft cancellation, stale snapshots, explicit
  update, CSV download, and mobile map/briefing switching.
- No external runtime requests or browser exceptions in those prototype checks.
- Live FastAPI + Vite verification loaded Central Park, applied a 300 W manual
  rider and loaded Alpe d'Huez through the real course service. At 390px, the
  page had no horizontal overflow and still rendered actual map/profile data.

These are historical baselines, not results from the next model's changes.
The browser checks were session-local scripts, not a committed automated E2E suite.
Real authenticated browser operation, deployment readiness, and unfamiliar-rider
usability have not been established.

## 4. Product and Design Requirements

### Information hierarchy

1. **What to do:** concise, course-specific riding advice.
2. **Where:** a prominent map and corresponding elevation/course interval.
3. **How hard:** target watts, distance, and CP reference on a line/step profile.
4. **Why:** an honest predicted-finish comparison against a named baseline.
5. **Details:** assumptions, provenance, W' balance, tables, export, and diagnostics.

Use two or three meaningful takeaways when the course supports them, not a fixed
three-card story. Flat courses, short courses, single-strategy results, ties,
slower variable pacing, and missing geographic data all need truthful layouts.

### Desktop composition

- Calm header with course identity, rider context, account status, and one clear
  primary action. Navigation must not look like four equal-width Streamlit buttons.
- Dominant map with terrain and numbered moments; avoid floating panels covering
  the actionable section markers.
- Short coaching briefing/inspector with the selected interval, target watts,
  relation to CP, and why that riding decision matters.
- Linked power/elevation timeline below or docked near the map.
- Course and rider setup in contextual, accessible panels. Terrain options stay
  available as a course setup detail rather than an unavoidable technical lesson.
- Outcome and stale status remain visible. Do not bury model assumptions or
  account/privacy controls.

### Mobile composition

- Put the takeaway and essential target/location information before deep detail.
- Provide explicit Map/Briefing views where the desktop floating layout would
  become crowded. Preserve selection when switching views.
- Do not require hover, precise map picking, or a hidden bottom sheet to discover
  essential instructions; keep a standard section selector/list.
- Keep the page free of horizontal scrolling. A detailed graph may scroll in its
  own labeled region or open fullscreen instead of shrinking into a thumbnail.
- Visible focus, comfortable touch targets, reduced-motion support, modal focus
  containment/Escape behavior, and non-color cues are required.

### Styling and identity

- Warm paper surfaces, evergreen text, restrained editorial headings, generous
  spacing, and clear sporting accents.
- Use current custom CSS tokens/components as the starting point. Do not add a
  UI framework or component library solely to change the visual treatment.
- Preserve consistent semantic terrain colors, numbers, text labels, and shapes
  across map, timeline, legend, and advice. Existing domain `BAND_COLORS` /
  `BAND_LABELS` and the demo palette differ: reconcile deliberately, not by
  silently giving one color two meanings.
- Plan light/dark themes; only the previous Streamlit slice has both implemented.
  The React mockups currently provide a light design.
- Borrow Strava's hierarchy, myWindsock's spatial explanation, and VeloViewer's
  recognizable terrain presentation, not logos, copied screens, or metric density.

### Explicitly outside the first rebuild

New wind/weather ingestion, universal model recalibration, social feeds, route
editing, AI-generated coaching services, full-history activity ingestion, mobile
native apps, new export formats, and broad saved-plan analytics.

Ordinary CSV export, the existing shared/private course library, existing Strava
imports, and existing rider methods are part of feature parity, not new features.

## 5. Existing Code to Reuse

Read actual signatures before implementing adapters; some skills/docs describe
older runtime behavior. Core code and focused tests are the authoritative evidence.

| Resource | Purpose and reuse boundary |
|---|---|
| [frontend/src/App.tsx](../frontend/src/App.tsx) | Layouts, local demo state, drawers, cards, advice; currently one prototype file |
| [frontend/src/graphics.tsx](../frontend/src/graphics.tsx) | Original SVG map/profile, picking, responsive map framing, icons |
| [frontend/src/styles.css](../frontend/src/styles.css) | Layered custom CSS and responsive composition |
| [frontend/src/demo.ts](../frontend/src/demo.ts) | Synthetic fixtures only; **not production domain contracts** |
| [frontend/src/demo.test.ts](../frontend/src/demo.test.ts) | Focused mock state/export tests |
| [pages_vibe/tabs/tab_optimization.py](../pages_vibe/tabs/tab_optimization.py) | Reference orchestration for constant/variable runs, detailed simulation and export |
| [pages_vibe/tabs/_pacing.py](../pages_vibe/tabs/_pacing.py) | Pure detailed-result story/contiguous-moment helpers; candidate to move into `app/` with call sites preserved |
| [pages_vibe/tabs/_workflow.py](../pages_vibe/tabs/_workflow.py) | Reference committed-input revisions, snapshots, stale rules; **do not import into API** |
| [app/course.py](../app/course.py) | Course processing, terrain/equal/clustering preview and apply, canonical terrain labels |
| [app/starter_courses.py](../app/starter_courses.py) | Curated real starter tracks, metadata, elevation provenance and schematic capability |
| [app/optimization.py](../app/optimization.py) | `CourseOptimizer`, canonical segment conversion and detailed simulation |
| [app/rider.py](../app/rider.py) | CdA baselines, CP/W' fitting, authenticated cache and provenance |
| [app/database.py](../app/database.py) | PostgreSQL course/segmentation/result storage, owner-scoped reads |
| [app/auth.py](../app/auth.py) | Strava authorization, per-user refresh, scope checks, disconnect/delete |
| [app/auth_store.py](../app/auth_store.py) | Application identity and encrypted per-user grants |
| [app/strava_calls.py](../app/strava_calls.py) | Explicit user-bound API requests and typed errors |
| [tests/tests/test_riding_plan.py](../tests/tests/test_riding_plan.py) | Moments, recommendation, snapshot, export and failed-rerun regression evidence |
| [tests/tests/test_optimization_boundary_contract.py](../tests/tests/test_optimization_boundary_contract.py) | UI/domain unit and physics boundary evidence |
| [tests/tests/test_rider_strava_cache.py](../tests/tests/test_rider_strava_cache.py) | Cached identity, power fitting/provenance, isolated PostgreSQL tests |

### Important reuse caveats

- `Rider(...)` without an explicit power method can perform Strava lookup.
  Cached reads, CdA-only edits, and ordinary page loads must not take that path.
- The current UI runner builds canonical segments, optimizes constant power,
  uses that baseline for variable pacing, then detailed-simulates both. Preserve
  the same settings/reserve policy and compare detailed elapsed times.
- Segment equilibrium simulation and detailed longitudinal simulation differ
  intentionally. Do not "fix" that by changing physics during the UI migration.
- `_pacing.py` is pure but currently located under the Streamlit UI package.
  Move/extract only the genuinely reusable presentation logic, preserving tests
  and Streamlit call sites; do not import UI modules into a backend service.
- `CourseDatabase.cache_optimization_result` and existing lookups are useful
  storage mechanisms, but they do not implement API sessions, job queues, full
  fingerprint matching, or a finished saved-plan library.
- Authentication uses process-local issued OAuth state. It is not a durable
  multi-instance API session design, and its fallback behavior must not be
  assumed suitable for a browser-bound FastAPI callback.

## 6. Target Architecture

```text
React + TypeScript + Vite
  custom workspace, draft forms, selected interval, accessible map/profile
                       |
                 same-origin /api
                       |
FastAPI
  typed requests, session principal, authorization, input validation
  application services with no Streamlit calls
                       |
               PostgreSQL + job worker
  existing user/course/rider/result stores, durable job lifecycle
                       |
Existing Python core
  Course -> canonical segments -> CourseOptimizer -> detailed simulation
                       |
Immutable result snapshot + derived rider story
```

### Technology recommendations

- Keep React/TypeScript/Vite and existing custom CSS. The lockfile is the source
  of installed versions; do not bulk-upgrade tooling during the migration.
- FastAPI + Pydantic for the typed HTTP boundary. Add dependencies explicitly
  when implementing it; they are not installed/declared for this feature today.
- Start with small feature components and one typed API layer. Add routing or
  query-state tooling only where server navigation/cache complexity justifies it.
- Keep SVG for course profiles and selected-moment graphics. Real geographic
  maps now use React Leaflet with a muted OpenStreetMap.DE tile treatment and
  required attribution; labels are desaturated/low-contrast beneath the route.
  The provider works in local review; its production terms/availability remain
  a deployment decision. The route refits when a different course is applied.
- Separate tile availability from route geometry: a basemap failure must explain
  the problem and leave a labeled route-only/profile fallback usable.
- Applying a different course refits the Leaflet/OpenStreetMap.DE basemap and
  switches the route/section markers immediately. If a previous optimization
  exists, it remains a clearly labeled stale result rather than driving the new
  course map.
- Same-origin production delivery is preferred. Use Vite's `/api` proxy locally
  and a production reverse proxy for the static bundle + API; avoid unnecessary
  cross-origin cookie complexity.
- Recommend PostgreSQL-backed jobs plus a bounded worker process initially,
  reusing the existing database rather than introducing Redis by default.
  A local process executor is acceptable for a clearly gated development spike,
  not a durable production success claim.

### Suggested minimal organization, created as needed

```text
frontend/src/
  App.tsx                     product composition
  components/                 shared real components, not one file per fragment
  api/                        typed HTTP boundary and response mapping
  demo.ts                     explicitly isolated design-only fixtures

app/
  race_plan.py                Streamlit-independent run/serialization boundary
  pacing_story.py              extracted pure result story, if extraction needed
  api/                        FastAPI entry point, schemas, ownership dependencies
  jobs/                       durable lifecycle/store and worker when needed
```

Names can follow local conventions as implementation reveals better boundaries.
Do not build an elaborate framework before the first real-data vertical slice.

## 7. Data Contracts and Non-Negotiable Invariants

All API shapes below are **proposed**, not existing endpoints or frozen schemas.
Use OpenAPI/Pydantic as the backend authority, validate responses at the frontend
boundary, and keep TypeScript types synchronized. Do not treat a TypeScript cast
as runtime validation. Do not expose DataFrames, Python pickles, or raw tokens.

### Units

| Value | Contract |
|---|---|
| Distances | API/internal meters; display km |
| Power / CP | Watts |
| W' / remaining energy | Joules; display kJ |
| Speed | m/s internally; display km/h |
| Rider/bike/system mass | kg; system mass = rider + bike |
| CdA | m2 |
| Elapsed time | Seconds; presentation formats elapsed clock time |
| Course-frame grades | Percent in the existing processed Course schema |
| Canonical optimizer/detailed grades | Decimal; 0.05 = 5% |
| Aggregated aliases | `gradient_mean` percent, `distance_sum` km |

Convert by schema, never by value magnitude. The prototype's `wPrime=20` is in kJ;
the real Python default is 20,000 J. Do not pass one directly as the other.

### Proposed authoritative objects

- **Course:** ID/revision, name, visibility/source/provenance, real/schematic map
  kind, summary, and ordered geometry/profile samples with named units.
- **Rider:** height, body mass, bike mass/type/position, Crr, CdA, CP, W', power
  method and cached identity/PB provenance. Separate physical inputs from
  identity/check timestamps so verifying identity does not stale physical results.
- **Segmentation:** method/parameters, course revision, contiguous occurrences
  and recurring terrain IDs. Preview and applied state are separate.
- **Job:** ID, owner/session scope, input fingerprint, status, honest stage,
  timestamps, result ID or typed failure.
- **Result:** immutable input snapshot/fingerprint, course/rider provenance,
  both strategy summaries, recommended strategy, detailed samples, derived
  moments, explicit prediction disclaimer and model version/context.
- **Moment:** stable within one result, start/end distance and sample interval,
  terrain label, target watts, CP relationship, grade, observed modeled reserve
  change, and concise explanation.

Use finite JSON numbers and explicit null/missing-data states. Reject malformed
required data rather than silently replacing it with a plausible default.

### Geometry/profile agreement

- The displayed result's route, profile, advice and comparison must use its
  saved inputs, never the currently edited course/rider.
- Each detailed row describes the step ending at its cumulative distance.
  Preserve that interval meaning in step plots and selection.
- A recurring optimizer segment ID is not a single contiguous climb. Give
  individual occurrences their own selection interval and stable result-local ID.
- Geographic map selection uses actual coordinates and distance; remove the
  demo's fixed `mapX`/`mapY` and shared hardcoded `ROUTE`/shape arrays from real mode.
- If simplifying/downsampling display geometry, preserve endpoints, selected
  interval boundaries, and a mapping back to authoritative sample indices.
- Show start/finish and direction. Correctly frame loops, long routes, identical
  endpoints, missing coordinates, and deliberate virtual schematics.

### Honest recommendation and exports

- Compare both strategies at the common detailed-simulation layer.
- If constant power is faster, recommend it and export it. If effectively tied,
  explain the tie; do not market a negligible gain as a meaningful win.
- Preserve unrounded comparison values until formatting; test minute/hour rounding.
- No forced recovery narrative if the modeled reserve does not increase.
- Export the displayed result/strategy with current/stale context and units.
  An export must not quietly adopt newer inputs.
- Do not substitute a synthetic result when an API fails or real data is invalid.

## 8. Proposed API Surface

Implement only the endpoints needed for the current slice; this is a planning
inventory, not permission to scaffold unimplemented routes returning fake success.

| Endpoint family | Purpose | First needed |
|---|---|---|
| `GET /api/health` | Readiness with defined dependency behavior | Phase 1 |
| `GET /api/session` | Guest/authenticated state and allowed capabilities | Phase 1/4 |
| `GET /api/courses/starter` | Real starter catalog with provenance | Phase 1 |
| `GET /api/courses/{id}` | Authorized course details/geometry | Phase 1/4 |
| `POST /api/plans/preview-segmentation` | Explicit local-domain terrain preview | Phase 3 |
| `POST /api/plans/jobs` | Validate input snapshot and enqueue optimization | Phase 2 |
| `GET /api/plans/jobs/{id}` | Authorized stage/status, never starts another run | Phase 2 |
| `GET /api/plans/results/{id}` | Authorized immutable result and story | Phase 2 |
| `GET /api/plans/results/{id}/export` | Export the selected displayed strategy | Phase 3 |
| Course library/upload/import actions | Existing shared library, validated CSV, private Strava segment import | Phase 3/4 |
| Rider calculation/cache/refresh actions | Explicit manual/type fit, cached read, distinct profile/PB refresh | Phase 3/4 |
| Auth start/callback/logout/disconnect | Browser-bound Strava and application-session lifecycle | Phase 4 |

Do not accept an `owner_user_id` from the browser as authorization. Resolve the
principal on the server and scope every resource lookup, job, result and export.
Use correct 401/403/404 behavior without leaking another user's resource metadata.

Prefer a small explicit error envelope:

```json
{
  "error": {
    "code": "invalid_rider_input",
    "message": "Provide at least two valid sustained efforts.",
    "retryable": false,
    "field_errors": {"best_efforts": "Insufficient sustained data."},
    "request_id": "server-generated-correlation-id"
  }
}
```

This is a shape example, not a claimed endpoint response. Map Strava missing
scope/expiry/rate-limit failures to actionable codes and retry guidance; preserve
available quota context. Log technical details with correlation IDs but not
tokens, raw secrets, or third-party personal data.

## 9. State, Jobs and Persistence

### Browser state model

Keep these concepts separate:

1. **Draft controls:** edits that can be cancelled.
2. **Applied workspace:** validated course/rider/terrain inputs.
3. **Displayed result:** immutable last successful snapshot.
4. **Pending request/job:** the snapshot submitted to the backend.
5. **Display selection:** moment ID belonging to the displayed result.

Opening a panel, changing selection, switching Map/Briefing, or visiting a screen
must not fetch Strava or rerun optimization. Fast local CdA preview is allowed;
segmentation application, power fitting, network fetches and optimization are
explicit actions.

When applied inputs differ from the displayed fingerprint, show a stale warning
but keep the old map, advice and export. A successful complete replacement resets
or safely remaps selection. Failure leaves the last result visible.

If inputs change during a run, that job's completed result retains the submitted
snapshot and must not be labeled current against newer inputs. A late response
must not overwrite a newer job/result. A complete server result may be fetched
after reconnect; do not tie its lifetime to one component's mount.

### Job lifecycle

Use a bounded lifecycle such as:

```text
queued -> running -> succeeded
                  -> failed
                  -> cancelled (only when implemented truthfully)
```

- Record submission snapshot/fingerprint and owner/session before enqueueing.
- Bound queue depth and workers; reject busy requests with explicit recovery.
- Prevent duplicate submissions using a scoped idempotency key/unique submission
  record, not just a disabled button.
- Report real stages (processing, constant solve, variable solve, detailed
  simulation, saving). Do not invent percentages the optimizer cannot provide.
- CPU-heavy work must not block FastAPI's event loop; run it in the worker.
- Persist final success/result reference atomically and keep failures explicit.
- For durable workers, define atomic claim, lease/heartbeat, restart recovery and
  exactly when an abandoned job can retry. Reprocessing must not publish duplicate
  final results.
- Cancellation must not mean only "we stopped polling." If cancellation cannot
  interrupt the solver, label that limitation and do not claim the work stopped.
- Enforce retention/cleanup for guest sessions, uploaded data and jobs. Guest
  possession of a resource ID alone is not authorization.

Prefer a small PostgreSQL-backed lifecycle initially; specify schema/migrations
and recovery tests before calling it durable. Do not repurpose the existing
`optimization_results` table as a pretend queued-job store without analysis.

## 10. Rider, Course and Strava Feature Parity

### Rider setup

- General setup: height, rider weight, Road/TT/Gravel/MTB, valid positions,
  bike mass and Crr. The demo currently omits MTB and several inputs.
- Bike change resets its mass/Crr defaults and constrains position; user
  overrides remain possible afterwards.
- CdA updates locally from bike/position baseline and `height / 1.75`; no
  Strava request or implicit Rider lookup is required.
- Preserve rider-type + CP estimation, manual best-effort fitting and Strava
  cached import. Require explicit calculation for power-method changes.
- Manual defaults: 30s 800 W, 60s 500 W, 120s 400 W, 300s 320 W, 1200s 270 W.
- Cached Strava CP/W' fitting uses at least two valid sustained 2-30 minute
  efforts, excludes sub-2-minute efforts from the fit, and bounds CP below the
  lowest sustained PB used. Display shorter PBs without letting them set CP.
- Read cached athlete identity, PBs, source/lookback and separate timestamps
  without a network call. Profile weight is optional, not a silent override.
- Keep full power-duration visualization visible as the method changes.

### Courses and segmentation

- Use real starter tracks and the metadata/provenance already curated in Python.
- Support existing shared library and CSV workflow; validate file size/shape,
  required coordinates/elevation and finite values with clear recovery.
- Keep terrain bands, equal distance and recurring clustering as explicit
  selectable methods with previews/parameters.
- Do not confuse a segmentation preview with the applied optimizer input.
- Keep private Strava-derived courses and inherited segmentation visibility
  owner-scoped. Do not turn importing one user's segment into a shared resource.

### Authentication and privacy

- Application identity/grants stay server-side in PostgreSQL. Browser receives
  a secure application-session cookie, never Strava access/refresh tokens.
- Recommend HttpOnly, Secure-in-production, appropriate SameSite cookies,
  server-side expiry/revocation, and session rotation after login.
- Bind issued OAuth state to the initiating browser/session, require single use
  and expiry, and validate callback behavior across tabs/restarts. Do not inherit
  a permissive expected-state fallback without review.
- Add CSRF protection and allowed-origin checks for cookie-authenticated
  mutations. Do not expose wildcard credentialed CORS.
- Do not edit the canonical `.env` redirect to make a preview work. Configure
  the API callback and browser return origin explicitly and validate deployment
  registration; prevent open redirects.
- Log out remains non-destructive; disconnect/delete requires confirmation,
  attempts Strava revocation and removes local private data with visible partial
  failure guidance where revocation cannot be confirmed.
- Review official Strava branding and policy before reuse; preserve unmodified
  official connection/attribution assets and publicly reachable privacy/support.
- Keep a useful guest path and explicit cached/manual recovery when Strava fails.

## 11. Delivery Phases and Exit Gates

Phases 2-5 remain pending; Phases 0-1 are partially initialized as recorded
below. Existing design prototypes are complete only as prototypes. Each phase
should end with a small reviewable commit or PR,
updated status, reproducible checks, and recorded limitations.

### Phase 0 - Consolidate the Product Composition

Depends on: current working React examples.

- [x] Use Course Room as the spatial shell and Field Notes as the coaching tone.
- [x] Carry accessible panels/cards/selection from Route Studio where useful.
- [x] Keep the three-direction switcher as a design route only; the product
  should not require users to choose among three copies of the workflow.
- [ ] Fully isolate synthetic adapters/fixtures from production components.
  `ProductApp` already uses separate `domain.ts` and `api/client.ts`.
- [x] Add initial loading, API failure, disabled-action, running-job and stale
  result layouts.
- [x] Prevent the map from taking over page scrolling: explicit Explore map
  mode gates drag/wheel/touch/keyboard map controls, and Escape exits it.
- [x] Cap result-map height with session-persistent Compact/Expand modes.
- [x] Add Map/Analysis/Time comparison section navigation and direct jump actions.
- [x] Smart-scroll successful results into analysis only when the rider did not
  interact during computation; otherwise keep the map and show a View charts action.
- [ ] Capture desktop/mobile baseline screens and add React light/dark tokens.

**Exit:** visually distinct from Streamlit, coherent first-use story, all current
preview interaction tests still pass; no backend functionality falsely implied.

### Phase 1 - Real Course and Manual Rider Vertical Slice

Depends on: Phase 0.

- [x] Add minimal FastAPI app, typed schemas and a same-origin development proxy.
- [x] Expose the real starter catalog and processed course/profile geometry.
- [x] Make the active course a primary header switcher with explicit Starter
  courses / Strava segment / CSV upload source paths. Keep unavailable imports
  honest and inert until their APIs and ownership boundaries exist.
- [x] Validate manual rider inputs on explicit apply. No Strava or persistent
  power calculation is performed.
- [x] Replace the schematic map/profile in product mode; preserve design demos.
- [ ] Introduce durable server session/principal storage for guest isolation, even before
  Strava login exists. The current cookie is an unpersisted identifier only.
- [x] Test initial schema-defined units, provenance, geometry and invalid input.

**Exit:** a guest selects a real course and views its actual map/elevation and
validated rider setup in React. No optimizer results are fabricated.

### Phase 2 - Real Optimization and Durable Results

Depends on: Phase 1.

- [x] Implement Streamlit-independent run/serialization services in `app/api/`.
- [x] Add explicit job submission/status/results with one bounded in-process worker.
- [x] Run both strategies and detailed simulations with canonical physics inputs.
- [x] Return real result snapshots and matching contiguous moment intervals.
- [x] Replace fixed demo timings/power scaling in the product mode.
- [x] Preserve old results and mark fingerprint-relevant course/rider/segmentation
  changes stale. Duplicate submissions reuse one in-process job.
- [ ] Implement durable queue/restart recovery before beta deployment.

**Current implementation note:** local guest Course -> Segment -> Rider -> explicit
Optimize -> real result now works end to end. The API owns one bounded process
worker, returns honest job stages, and keeps the prior React result while inputs
or reruns change. This does not satisfy the durable queue/restart criterion.
**Exit:** UI remains responsive while solving, a failed rerun preserves the prior
plan, and the job/result lifecycle survives the production restart model.

### Phase 3 - Core Workflow Parity and Real Export

Depends on: Phase 2; individual independent tasks may proceed after Phase 1.

- [x] Port starter-course segmentation preview/apply for terrain, equal and
  clustering without hidden commits.
- [ ] Port full rider characteristics, rider-type and manual-effort workflows.
- [ ] Add shared library/CSV processing with ownership and validation boundaries.
- [ ] Real result export matches the displayed recommendation, snapshot and units.
- [ ] Detail views include power-duration, energy reserve, comparison and provenance
  without taking over the main rider story.
- [ ] Add durable authenticated-result storage where existing stores fit; clearly
  define guest retention/reload limitations.

**Exit:** guest workflow has the useful Streamlit capabilities in the new design,
including real export and actionable invalid/missing-data states.

### Phase 4 - Strava, Account Boundaries and Private Persistence

Depends on: session foundation in Phase 1 and core integration in Phase 3.

This is a separate React workstream, not a small rider-drawer tweak. The
existing Python layer already has per-user encrypted Strava grants, profile
verification, cached best efforts and disconnection support; the custom frontend
lacks every HTTP/UI surface needed to expose it safely.

- [ ] Implement browser-bound OAuth/session lifecycle and CSRF protection.
- [ ] Cached profile/PB reads, separate verification and refresh actions.
- [ ] Private segment fetch/store, private rider/result ownership and authorized
  result/job/export retrieval.
- [ ] Login rotation, logout, denied scopes, expired grants, 429 recovery,
  confirmation-based disconnect and local-delete fallback.
- [ ] Verify two users cannot read each other's courses, jobs, caches or exports.
- [ ] Real authenticated walkthrough after credentials/callback registration
  are intentionally configured; use mocks in automated API tests.

**Exit:** authenticated parity and user isolation are demonstrated, not inferred
from a guest walkthrough. Privacy/branding controls remain visible.

### Phase 5 - Performance, Accessibility and Production Delivery

Depends on: Phases 2-4.

- [ ] Add committed browser E2E checks for the complete guest and mocked-auth flows.
- [ ] Validate desktop/tablet/mobile, keyboard-only use, touch selection, focus,
  color contrast, reduced motion and map-provider failure.
- [ ] Measure representative course loading, payload size, map selection,
  render time and optimization stages; choose budgets from measured baselines.
- [ ] Keep selection responsive for approximately 5,000 detailed samples and
  longer starter courses; optimize only demonstrated bottlenecks.
- [ ] Deploy static frontend + API + worker + fresh PostgreSQL with health checks,
  HTTPS, backups, session secret management and queue supervision.
- [ ] Verify deep links/reloads, worker/API restart behavior and schema migration.
- [ ] Run unfamiliar-rider checks and record whether they understand where to
  push/recover, the baseline, and stale-result status without a technical table.

**Exit:** release checklist and production smoke tests pass. Neither a successful
Vite bundle nor framework choice alone establishes production readiness.

## 12. Test Strategy and Review Scenarios

### Smallest useful checks first

Frontend baseline:

```bash
cd /Users/chris/code/pace_yourself-atelier-contour/frontend
npm ci
npm run build
npm test
```

Use `npm ci` when dependencies are absent or the lockfile changed; do not reinstall
unnecessarily. Add focused component/API tests as actual behavior is introduced,
and Playwright (or equivalent existing tooling) when committed E2E coverage is
needed. Update manifests/lockfiles before installing new tools.

Python baseline:

```bash
cd /Users/chris/code/pace_yourself-atelier-contour
source .venv/bin/activate
.venv/bin/python -m pytest tests/tests/test_riding_plan.py \
  tests/tests/test_race_lab_workflow.py \
  tests/tests/test_optimization_boundary_contract.py -q
```

Full integration run with a newly created disposable database:

```bash
createdb pace_yourself_frontend_rebuild_test
DATABASE_URL=postgresql:///pace_yourself_frontend_rebuild_test \
PACE_TEST_DATABASE_URL=postgresql:///pace_yourself_frontend_rebuild_test \
.venv/bin/python -m pytest tests/ -q
```

The above is a command template, not a claim that this named database exists.
If it already exists, establish that it is disposable before using it. Drop
only the exact test database created for the run, after checking no test/worker
still uses it. Never use the development or production database for these tests.

### Required regression matrix

| Scenario | Required outcome |
|---|---|
| Repeated climb terrain ID at different distances | Selection identifies one actual occurrence |
| Flat or short course | No invented climb/recovery narrative or forced three moments |
| Variable slower / effectively tied | Honest recommendation and matching export |
| Missing/non-finite power, grade or elapsed data | Explicit invalid-data state, not plausible substitute output |
| Missing GPS / virtual course / tile failure | Labeled profile/schematic fallback, no false geography |
| Course/rider edits after success | Old result stays self-consistent and visibly stale |
| Failed rerun / worker interruption | Previous result remains; job failure/recovery is explicit |
| Newer submission completes before older one | Older completion cannot overwrite the newer displayed plan |
| Selection or navigation | No optimizer, Strava call, DB write or input revision |
| Cancel drawer / abandon terrain preview | Applied inputs unchanged |
| Reload/reconnect | Authorized job/result retrieved or explicit expiry explanation |
| Two users plus guest | Private data/job/export isolation |
| Account verification versus PB refresh | Separate actions/timestamps, cached reads remain offline |
| Narrow viewport and keyboard-only use | Legible advice, non-hover targets, usable selection and dialogs |
| Invalid manual efforts / cached short efforts | Fit rejected or sustained-only fit, no short-effort-driven CP |
| Detailed result CSV | Recommendation, units, snapshot and current/stale status agree |

Check exact output shapes and thresholds, not only that a page renders. Test
map/profile interval endpoints and sample associations, not just matching colors.

## 13. Risks and Decisions to Record, Not Conceal

| Item | Working direction | Required evidence / stop condition |
|---|---|---|
| Final layout | Course Room + Field Notes | Owner liked examples; further refinements can proceed, but don't claim a final pixel approval |
| API/session/job schema | Typed minimal services, server principals, PostgreSQL jobs | Review schemas/migrations and restart/isolation tests before beta |
| Mapping | Leaflet-style geographic map + original schematic fallback | Tile licensing/attribution, failure state, accurate selected intervals |
| Guest persistence | Session-scoped transient resources with explicit retention | Never accidentally publish private uploads or promise permanent guest storage |
| OAuth scaling | Existing process-local state is insufficient for unrestricted scaling | Durable/session-bound state or explicitly constrained deployment |
| Backend reuse | Preserve domain kernels, extract only UI-independent services | No Streamlit dependency in real API paths; parity tests pass |
| UI defaults | Existing rider/bike defaults are authoritative | Demo values and missing fields are not new universal defaults |
| Performance | Measure real routes and approximately 5,000 detailed points | No invented runtime guarantee or premature optimization framework |
| Cancellation | Only advertise what worker/solver can actually stop | Stop-polling is not job cancellation |

Ask the owner only when an unresolved choice affects privacy, costs, irreversible
data changes, deployment approval, or materially different product behavior.
For ordinary implementation decisions, use the working recommendations, record
assumptions and continue to the next verifiable slice.

## 14. Definition of Done

### One implementation slice is done when

- Its real behavior is complete and reproducible, not a TODO-returning-success API.
- Focused tests pass and directly exercise introduced behavior/edge cases.
- A browser walkthrough verifies the visible outcome if UI changed.
- Types/build pass, errors remain actionable, and secrets/personal datasets are
  not in source, fixtures, screenshots or logs.
- The master status and handoff identify what was done, what was tested, and what
  remains blocked/deferred.

### The rebuild is done when

- The owner can use the real course/rider/terrain/optimization flow through a
  genuinely custom React workspace without depending on Streamlit.
- Maps, profiles and coaching describe the same actual result snapshot.
- Guest and authenticated capabilities/ownership are tested.
- Jobs, saved results, exports and reconnect/restart behavior are reliable.
- Desktop/mobile, accessibility checks and production release gates pass.
- Synthetic design mode is unmistakable and cannot become a fallback for a
  failed production request.
- Streamlit is retired only after parity/deployment review, not during prototype
  construction.

## 15. Copy-Paste Continuation Brief for MAI Code

```text
Continue Pace Yourself's genuine frontend rebuild in:
/Users/chris/code/pace_yourself-atelier-contour
Branch: ui/atelier-contour

Read docs/FRONTEND_REBUILD_WORKPLAN.md and docs/STATUS_MVP.md first.
Verify git status and current commits; preserve uncommitted handoff edits.
The original /Users/chris/code/pace_yourself checkout has unrelated dirty edits.

The owner selected React + TypeScript + Vite, with FastAPI around the existing
Python engine. They rejected a Streamlit reskin and liked the actual React
prototypes. Use Course Room's map-first composition with Field Notes' warm
coaching voice, preserving accessible controls from Route Studio as useful.

Current React app under frontend/ is synthetic design-only:
three layouts, linked SVG map/profile/cards, native drawers, local stale
snapshots and demo CSV. No backend/auth/persistence/real optimizer connection.
Never relabel those fixed demo timings or power scaling as model results.

Core priority: clear rider takeaways and graphical pacing/course-map explanations,
not a screen of numbers. Retain truthful comparisons, CP context, actual
contiguous course moments and immutable prior-result snapshots.

Work by reviewable vertical slices. Start by consolidating the product shell and
isolating demo fixtures, then add a typed FastAPI real-starter-course + manual
rider path before real job-based optimization. Follow the phase gates and
ownership/session/units requirements in the handoff.

Use .venv for Python. Test only against a new disposable PostgreSQL database.
Keep physics, per-user Strava grant handling, course privacy and existing
defaults. Do not import Streamlit orchestration into the API.

Latest baseline: Python full suite 249 passed with disposable PostgreSQL;
React build/type-check and 14 tests passed. Live real-course optimization,
segmentation re-run/stale behavior and mobile rendering were verified; re-run
the relevant checks after your changes.

Proceed autonomously on ordinary choices. Ask only for material product/privacy,
paid-provider/deployment, or irreversible decisions. Don't promise production
readiness or API parity from a successful build.
Record tested progress and remaining risks in the canonical status document.
```

## 16. Maintenance During Handoff

- Keep this file in Git alongside the implementation; do not depend on chat
  history or session screenshots for required behavior.
- Before changing runtime architecture, read repository instructions and relevant
  domain skills, verifying stale claims against code.
- Update [ARCHITECTURE.md](./ARCHITECTURE.md) when real boundaries change;
  [README.md](../README.md) when run/deploy commands change.
- No force-push, history rewrite, secret copying, or destructive cleanup.
- Use concise progress reports; prioritize working, tested slices over repeated
  redesign pitches or layers of planning files.
