# Pace Yourself: Streamlit → React transition checklist

**Selected direction: proceed toward replacing Streamlit with React.** Build
and test the guest workflow first, then add signed-in parity. Streamlit remains
the production default until Section 5 passes and cutover is explicitly approved.

Baseline checked December 31, 2026: Streamlit `master` at `4888192` is merged
into `ui/course-workspace` at `a86fba2`. The integration branch includes the
reconciled React review work plus the final interval, mobile-map,
catalog-distance, and guest-cookie refinements. The merged baseline passes 285
Python tests, 13 frontend tests, and the production frontend build. This is a
decision and execution workplan; it
extends the [canonical MVP status](./STATUS_MVP.md) for the React migration.

## 1. Choose a direction

- [x] **Proceed toward replacement.** Approve the selected feature work in
  Section 2. Keep Streamlit live until the cutover checklist passes and
  switching is approved separately.
- [ ] **Pilot React only.** Offer the guest starter-course experience
  separately; leave authentication, live Strava operations, and production data
  on Streamlit. Have at least one rider unfamiliar with the app load Mercer
  Island, segment it, run a plan, and explain where they would push or recover
  using the map and playbook. Record friction and timings, then revisit this
  decision before building signed-in parity.
- [ ] **Stay on Streamlit.** Keep it as the product, stop React migration work,
  and use any **Update** selections below as candidates for Streamlit
  improvements.

Decision notes / what would change the decision:

## 2. Decide feature by feature

Check **one** box per feature. **Carry over** preserves the behavior, whether
that means keeping it in React or implementing Streamlit parity; it does not copy
the Streamlit layout. **Update** means change the UX or scope and record the
desired outcome in Section 3. **Defer** means do not build it in this pass.
Blank means undecided. A deferred or undecided **cutover gate** keeps React from
replacing Streamlit; it need not block a guest-only pilot.

### Course

#### C1. Guest starter courses and course workspace — cutover gate

**Today:** Both offer starters; React adds a full-screen route and linked
elevation inspection. Mercer Island opens without signing in, shows elevation
provenance, and can produce a plan.

- [x] Carry over
- [ ] Update
- [ ] Defer

#### C2. Shared PostgreSQL course library — cutover gate

**Today:** Streamlit loads shared stored courses; React only lists starters.
Guests and signed-in riders must be able to load shared non-Strava courses and
run the same workflow. If the database is unavailable, starters and the guest
CSV path remain usable.

- [x] Carry over
- [ ] Update
- [ ] Defer

#### C3. Guest CSV course upload — cutover gate

**Today:** Streamlit processes CSV into the current analysis without saving it
to the library; React has no upload.

**Decision:** Carry over guest CSV import without requiring sign-in or
PostgreSQL. A bad upload gives actionable feedback without replacing the current
course. Track signed-in uploads separately in
[#20](https://github.com/chrisuberti/pace_yourself/issues/20): save valid
uploaded courses to the rider's private account library after the account and
course-library work. This saves a course, not a segmentation or plan.

- [ ] Carry over
- [x] Update
- [ ] Defer

#### C4. Strava course import and “Your courses” — cutover gate

**Today:** Streamlit fetches a Strava segment by ID and saves it privately;
React has no import or private library. Owned courses become the primary
signed-in selector, shared courses are labeled separately, and starters remain
available to guests. Fetch only on explicit action. Refetching the same ID
updates only that rider's copy.

- [x] Carry over
- [ ] Update
- [ ] Defer

### Segmentation

#### S1. Segmentation methods and linked previews — cutover gate

**Today:** Both offer terrain bands, equal distance, and clustering. React links
the map and shaded elevation. Keep controls and explicit Apply; recurring
terrain types share an ID/color while separate occurrences remain inspectable.

**Decision:** Keep the current React segmentation controls, behavior, and
visuals as-is. Verify them during integration; no redesign.

- [x] Carry over
- [ ] Update
- [ ] Defer

#### S2. Clustering diagnostics and fallback — parity polish

**Today:** Streamlit exposes cluster meaning, requested versus actual count, and
per-type data; React shows basic counts.

**Decision:** Do not port those Streamlit diagnostics or fallback changes. Keep
the existing React clustering and previews unchanged under S1.

- [ ] Carry over
- [ ] Update
- [x] Defer

#### S3. Saved segmentations and reusable presets — follow-up

**Decision:** Do not save segmentation presets or reopen saved segmentations in
this transition. Park this with saved plans in
[#21](https://github.com/chrisuberti/pace_yourself/issues/21), with no cutover
dependency.

- [ ] Carry over
- [ ] Update
- [x] Defer

### Rider

#### R1. Rider and bike physics, direct CP/W′ — cutover gate

React exposes bike and body inputs, direct CP, and W′. Preserve bike defaults,
overrides, and immediate CdA preview. Verify rider-plus-bike mass, CdA, and Crr
reach the shared optimizer. Guest setup must not call Strava.

- [x] Carry over
- [ ] Update
- [ ] Defer

#### R2. Rider Type estimate — cutover gate

Streamlit estimates W′ from CP and rider type; React has no estimate. A guest
must be able to explicitly apply an estimated profile without knowing W′, and
the displayed and optimized profiles must agree.

- [x] Carry over
- [ ] Update
- [ ] Defer

#### R3. Manual best-effort fit and power-duration chart — cutover gate

Streamlit fits best efforts and shows a persistent power-duration chart. React
currently has direct values. Keep direct entry as one option in a source
selector, provide working defaults, require at least two non-zero efforts to
fit, keep the chart visible, and show which profile feeds the plan.

- [ ] Carry over
- [x] Update
- [ ] Defer

#### R4. Strava best efforts, source selection, and provenance — cutover gate

Show cached identity, 1/5/20/60-minute PBs, lookback, source, and separate
verification/refresh ages. Navigation, switching cached data, and editing inputs
must not hit Strava. Fit CP/W′ from eligible 2–30 minute efforts when at least
two exist, with CP below the lowest sustained effort used. The fit drives both
chart and plan. Profile weight is optional.

- [x] Carry over
- [ ] Update
- [ ] Defer

### Account and privacy

#### A1. Connect with Strava, scopes, and logout — cutover gate

Reuse per-user OAuth and encrypted grants behind FastAPI. Validate callback
state, explain scopes before consent, and give useful reconnect/retry guidance
for denied scopes, expired grants, and quota limits. Logout clears the session
and private UI state without deleting data.

- [x] Carry over
- [ ] Update
- [ ] Defer

#### A2. Privacy and “Disconnect Strava and delete my data” — non-negotiable

Preserve confirmation, attempt Strava deauthorization, and complete local
deletion even if Strava is unavailable. Report the outcome accurately and direct
the rider to Strava's connected-apps page when needed. No private records remain
accessible; shared courses and other users are unaffected.

- [x] Carry over
- [ ] Update (presentation only; behavior stays intact)
- [ ] Defer (no signed-in React rollout or replacement)

### Plan and results

#### P1. Optimizer, Pacing Playbook, and aligned plots — cutover gate

Keep React's output as-is: Playbook first, grouped category targets, matching
map colors, aligned plots, and per-section detail below. Do not redesign it or
port the Streamlit layout. Verify the shared optimizer receives the intended
course, segmentation, rider, and physics inputs.

- [x] Carry over
- [ ] Update
- [ ] Defer

#### P2. Last successful plan, stale state, and New analysis — cutover gate

Drafts and navigation must not change applied state. A committed change should
mark the previous plan stale without losing its original course/profile. A
failed or out-of-date run cannot replace it. New analysis clears course,
segmentation, and result while retaining rider and sign-in. This is open-workspace
behavior only, not persistence across visits.

- [ ] Carry over
- [ ] Update
- [ ] Defer

#### P3. CSV results export — follow-up

Defer CSV result-export work, including Streamlit's current/stale metadata.
Leave the existing React download alone. Course CSV upload remains in scope.

- [ ] Carry over
- [ ] Update
- [x] Defer

#### P4. Signed-in rider profile and cache — cutover gate

Persist only the owner-scoped rider profile and cached best efforts. Do not
persist optimization plans, result history, or analysis snapshots. Saved plans
and segmentations remain in
[#21](https://github.com/chrisuberti/pace_yourself/issues/21).

- [ ] Carry over
- [x] Update
- [ ] Defer

#### P5. Active workspace and interrupted runs — launch decision

Keep valid inputs and selections in memory while navigating, including guest
mode. Do not save guest work across reload or another device. Use a bounded,
owner-scoped in-memory job queue on one web instance. If interrupted or timed
out, explain it and offer Retry from the still-open workspace. No durable queue
or automatic resume after restart.

- [ ] Carry over
- [x] Update
- [ ] Defer

#### P6. Workflow summary and expanded W′ metrics — parity polish

Show enough applied setup and run status to navigate without reopening panels.
If W′ spent/recovered/final utilization is added, keep it in details and derive
it from the same simulation used by the chart.

- [ ] Carry over
- [ ] Update
- [ ] Defer

## 3. Record updates and exceptions

Use one entry per feature ID:

- Feature ID / decision:
- Desired behavior and target:
- Acceptance check / owner:
- Deferred work and when to revisit:

## 4. Build order and PRs into `ui/course-workspace`

Every implementation PR targets `ui/course-workspace`, the source branch of
[#18](https://github.com/chrisuberti/pace_yourself/pull/18). Keep #18 pointed
at `master`; it collects the combined changes and is not ready to merge until
Section 5 is approved. Branch each child from the latest
`origin/ui/course-workspace`, push validated changes, and open a PR into the
integration branch.

See [Section 6](#6-worktrees-and-agent-handoffs) for launch commands and
copy-paste child-session scopes.

### Before the first PR

- [x] **Reconcile local and remote React work.** Review fixes, clean-build Node
  types, selected-segment elevation details, and final map/result boundary
  corrections are together at `70543fa`. Targeted Python/frontend checks and
  the Mercer Island guest smoke passed.
- [x] **Bring current `master` into the integration branch.** Synced upstream
  separately from feature work, rerun the baseline, and verify #18 reflects the
  combined result. Current validation: 285 Python tests passed (4 skipped), 13
  frontend tests passed, and the Vite production build passed. Do not merge #18
  into `master`.

### Guest workflow

- [ ] **PR 01 — CI for integration PRs** (`react/transition-ci`). Run the
  existing Python/PostgreSQL job for PRs targeting `ui/course-workspace`; add a
  frontend job for `npm ci`, `npm test`, and `npm run build`. Keep existing
  `main`/`master` coverage.
- [ ] **PR 02 — Guest course CSV from upload to plan**
  (`react/guest-course-upload`, C1/C3; after 01). Route starters and validated
  session-only uploads through the same segmentation/optimization contract. A
  synthetic CSV and Mercer Island reach the Playbook without a database; a bad
  upload leaves the current course intact.
- [ ] **PR 03 — Shared course library** (`react/shared-course-library`, C2;
  after 02). Reuse PostgreSQL shared non-Strava reads. Configured, unconfigured,
  and unavailable database states are covered; starters and uploads remain
  usable.
- [ ] **PR 04 — Manual rider power profiles** (`react/manual-power-profile`,
  R1–R3; after 01, parallel with 02/03). Add Rider Type and manual best-effort
  fitting beside direct CP/W′ and a power-duration chart. Chart and optimizer
  use the same applied profile.
- [ ] **PR 05 — Active workspace and retry** (`react/workspace-retry`, P5;
  after 02/04). Keep applied inputs across navigation, distinguish interrupted
  runs, provide Retry, and reject late responses after a newer run.
- [ ] **Conditional PR — Last good plan and New analysis**
  (`react/session-plan-state`, P2; after 05 and a scope decision). Preserve the
  last good in-memory plan and original inputs, label it stale after committed
  edits, and add explicit reset.

**Guest milestone:** A first-time rider can go from starter or uploaded course to
a plan with no login and no database. Existing segmentation and Playbook output
are regression checks, not redesign work.

### Signed-in workflow

- [ ] **PR 06 — Strava account and privacy boundary** (`react/strava-account`,
  A1/A2; after guest milestone). Reuse OAuth, encrypted grants, account stores,
  logout, and confirmed disconnect/delete together. Synthetic provider tests
  cover ownership, callback rejection, scopes, reconnect, and partial deletion
  failure.
- [ ] **PR 07 — Private Strava courses** (`react/private-strava-courses`, C4;
  after 03/06). Explicitly fetch a segment by ID, save it in the rider's
  library, and keep two accounts' copies isolated.
- [ ] **PR 08 — Strava rider profile and best efforts**
  (`react/strava-rider-profile`, R4/P4; after 04/06, parallel with 07). Restore
  owner-scoped profile/cache, show provenance, keep verify/refresh separate, and
  prove cache-only fitting drives chart and plan.
- [ ] **PR 09 — Save signed-in CSV courses privately**
  (`react/private-csv-courses`, C3/#20; after 02/07). Reuse guest validation and
  save only to the signed-in rider's library.

### Staging and cutover

- [ ] **PR 10 — React staging build and rollback** (`react/staging-deploy`;
  after required workflow PRs). Serve Vite and FastAPI from one staging
  service, use one web instance, isolate the test database, and rehearse
  rollback while production Streamlit remains unchanged.
- [ ] **Optional polish (P6).** Add setup-summary or W′ detail polish only in a
  separate PR; do not hold up the transition foundation.

**Out of this PR series:** Streamlit clustering diagnostics, saved
segmentations/plans, result CSV work, and a durable job queue. Section 5 is the
separate production-switch decision.

## 5. Decide whether to switch production

- [ ] All cutover gates are implemented and accepted; optional deferrals are
  documented.
- [ ] Canonical Python and disposable-PostgreSQL tests pass; clean frontend
  `npm ci`, `npm test`, and `npm run build` pass.
- [ ] Guest plans work on desktop/narrow screens from a starter or CSV without
  PostgreSQL and from a shared course when PostgreSQL is available. An
  unfamiliar rider completes the core flow without developer guidance.
- [ ] Signed-in checks cover login, private Strava course selection, private
  CSV reopening, cached best-effort selection, and a full plan. Two-user
  isolation covers private courses, rider data, and jobs.
- [ ] Logout and confirmed deletion are distinct, including deletion when
  Strava deauthorization is unavailable.
- [ ] Stale/failure/late-response behavior, navigation retention, restart/Retry,
  health checks, and rollback to Streamlit are accepted.
- [ ] **Approve switching production to React.** Record owner, evidence, and
  rollback trigger. Until checked, Streamlit remains the default.

**Data boundary:** Use starter courses, synthetic CSVs, and synthetic provider
fixtures for AI-assisted testing. Never send raw or derived Strava data to an
AI system. Live account acceptance is human-run and records pass/fail without
athlete data, routes, PBs, or credentials.

Reference code: [Streamlit course](../pages_vibe/tabs/tab_course.py),
[rider](../pages_vibe/tabs/tab_rider.py),
[account](../pages_vibe/auth_ui.py),
[applied-state rules](../pages_vibe/tabs/_workflow.py),
[React API](../app/api/main.py), and
[React workflow](../frontend/src/App.tsx).

## 6. Worktrees and agent handoffs

### Coordinator and launch schedule

Keep `/Users/chris/code/pace_yourself` as the coordinator checkout on
`ui/course-workspace`. The coordinator brings current `master` into that branch,
validates, and pushes before PR 01. Each implementation session uses a different
branch and sibling worktree.

| Ready when | Start these sessions | Owner |
| --- | --- | --- |
| Baseline sync is pushed | 01 CI | Copilot |
| 01 is merged | 02 Guest CSV and 04 Manual power, in parallel | Copilot / Muse |
| 02 is merged | 03 Shared courses | Copilot |
| 02 and 04 are merged | 05 Workspace retry | Muse |
| 05 is merged and P2 approved | Conditional P2 Last good plan | Muse |
| Guest milestone passes | 06 Strava account/privacy | Muse |
| 03 and 06 are merged | 07 Private Strava courses | Muse |
| 04 and 06 are merged | 08 Strava rider profile | Muse |
| 02 and 07 are merged | 09 Private CSV courses | Copilot |
| Required workflow PRs merge and P2 resolves | 10 Staging/rollback | Muse |

### Muse / Copilot assignments (added 2027-01-01)

Split rule: Copilot tokens are spent only where the spec is frozen, the file
set is named, and acceptance is checkable with synthetic fixtures. Muse
takes design ambiguity, physics semantics, the auth/privacy surface, and
review of every Copilot PR. Chris merges.

- **Copilot** (VS Code Agents child sessions on the Mac, launched with the
  common kickoff below): PR 01 CI, PR 02 guest CSV upload, PR 03 shared
  course library, PR 09 private CSV courses. PR 03's brief must hard-state
  that private/Strava rows are never listed or loaded.
- **Muse** (Baxter, direct in the main thread, small independently testable
  slices — no Muse subagents on front-end work, per the 2026-12-30 routing
  rule): PR 04 manual power profiles (fit semantics), PR 05 workspace retry
  and conditional P2 (applied-vs-draft state model), PR 06 Strava
  account/privacy (A2 is non-negotiable), PR 07 private Strava courses
  (two-account isolation), PR 08 Strava rider profile (provenance and
  cache-only fitting), PR 10 staging/rollback.
- Muse writes the Copilot child-session briefs from the PR scopes below
  and reviews each Copilot PR against its acceptance checks before Chris
  merges. The Section 5 data boundary applies to both: synthetic fixtures
  only for AI-assisted testing; live account acceptance is human-run.

### Create and open a worktree

```sh
react_worktree() {
  local repo="/Users/chris/code/pace_yourself"
  local folder="${repo}.worktrees/$1"
  git -C "$repo" fetch origin &&
    git -C "$repo" worktree add --no-track -b "$2" "$folder" \
      origin/ui/course-workspace &&
    code -n "$folder"
}
```

Run only the ready line:

```sh
react_worktree 01-transition-ci react/transition-ci
react_worktree 02-guest-course-upload react/guest-course-upload
react_worktree 03-shared-course-library react/shared-course-library
react_worktree 04-manual-power-profile react/manual-power-profile
react_worktree 05-workspace-retry react/workspace-retry
react_worktree p2-session-plan-state react/session-plan-state
react_worktree 06-strava-account react/strava-account
react_worktree 07-private-strava-courses react/private-strava-courses
react_worktree 08-strava-rider-profile react/strava-rider-profile
react_worktree 09-private-csv-courses react/private-csv-courses
react_worktree 10-staging-deploy react/staging-deploy
```

In VS Code Agents, use **New Session → Open Folder**, select that worktree, and
choose **Branch**. Resume the existing session/worktree if its folder or branch
already exists.

### Development environment boundaries

- Each worktree gets its own `.venv` and `frontend/node_modules`.
- Do not copy `.env`, Strava credentials, or account data.
- Guest work uses no database. Database tests use an isolated disposable
  `PACE_TEST_DATABASE_URL`, never production.
- Parallel browser sessions use distinct API/frontend ports.

```sh
source /Users/chris/code/pace_yourself/.venv/bin/activate
python -m venv .venv
deactivate
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
(cd frontend && npm ci)
```

### Common child-session kickoff

> Implement only the PR handoff below in this existing worktree. Verify the
> folder and branch; read AGENTS.md and .github/copilot-instructions.md. Keep
> Streamlit deployable and preserve React segmentation and Playbook behavior.
> Use shared Python domain code, never a frontend optimizer. Use synthetic
> fixtures only. Never send raw or derived Strava data to an AI system or use
> production credentials/databases. Do not add saved segmentations/plans,
> durable jobs, or result CSV work. Run focused checks, report gaps, commit and
> push the work branch, and open a PR with base `ui/course-workspace`, not
> `master`. Do not merge it, retarget #18, or change production.

### Child PR scopes

#### PR 01 — `react/transition-ci`

Update `.github/workflows/tests.yml` so PRs into `ui/course-workspace` run the
Python/PostgreSQL job. Add a frontend job on a supported Node version for
`npm ci`, `npm test`, and `npm run build`. Do not change app or deployment code.

#### PR 02 — `react/guest-course-upload`

Generalize the course contract in `app/api/{main,schemas,services}.py`,
`frontend/src/api/client.ts`, `CourseAtlas.tsx`, and `App.tsx`. A validated
session-only upload maps, segments, and optimizes like a starter; malformed input
preserves the selected course. No database write and no account save.

#### PR 03 — `react/shared-course-library`

Build on PR 02 and reuse `app/database.py` and `app/course_management.py` for
shared non-Strava listing/loading. Keep starters and CSV available when the DB
is missing or unavailable. Private/legacy Strava rows are never listed or loaded.

#### PR 04 — `react/manual-power-profile`

Reuse `app/rider.py` and `pages_vibe/tabs/tab_rider.py`. Add Rider Type and
best-effort fitting beside direct CP/W′ plus a power-duration chart. Explicit
apply, at least two valid efforts, live CdA, and identical chart/optimizer input
are required; no automatic Strava or DB lookup.

#### PR 05 — `react/workspace-retry`

Start in `App.tsx`, the API client, and `app/api/jobs.py`. Preserve applied
inputs during navigation, distinguish running/interrupted/failed jobs, provide
Retry, and ignore stale polling responses. Nothing is restored across reload.

#### Conditional P2 — `react/session-plan-state`

Start only after P2 is approved. Track applied revisions separately from drafts,
preserve the last successful plan/inputs in memory, label stale state, replace
only on a successful current run, and add New analysis. No persistence or export
changes.

#### PR 06 — `react/strava-account`

Reuse `app/auth.py`, `app/auth_store.py`, and Streamlit account behavior. Add
FastAPI session/authorize/callback/logout/delete and React consent/privacy UI.
Derive ownership server-side. Land sign-in and disconnect/delete together.

#### PR 07 — `react/private-strava-courses`

Reuse `app/strava_calls.py` and owner-aware course storage. Add explicit segment
ID import and private listing in Your courses. Prove two-account isolation,
guest restrictions, and actionable provider errors.

#### PR 08 — `react/strava-rider-profile`

Build on PRs 04 and 06. Restore owner-scoped profile and cached efforts, show
provenance and PBs, and keep verification/refresh separate. Cache-only fitting
must drive both chart and plan.

#### PR 09 — `react/private-csv-courses`

Implement [#20](https://github.com/chrisuberti/pace_yourself/issues/20) using
PR 02 validation and PR 07's owned library. Signed-in uploads persist privately;
guest uploads do not. Other accounts and guests cannot list/load them.

#### PR 10 — `react/staging-deploy`

Serve the Vite bundle and API from one clean staging service with health checks
and one web instance. Keep Streamlit production deployable. Validate isolated
database compatibility and rollback; no production deployment, database
creation, or credential changes from the child session.

### After each PR

1. Push the child branch and open a PR with base `ui/course-workspace`.
2. Review and merge only after checks pass. In the clean coordinator:
   `git fetch origin && git merge --ff-only origin/ui/course-workspace`.
3. If a parallel child overlaps a newly merged PR, integrate
   `origin/ui/course-workspace` on that child and rerun affected checks before
   pushing.
4. Record PR and validation results in Section 4. Remove the worktree only with
   its exact path after it is clean.
