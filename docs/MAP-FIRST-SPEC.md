# Pace Yourself: Map-First Build Spec

Status: direction approved by Chris 2026-12-25. The React/Vite implementation
is coordinated on `ui/course-workspace`; Streamlit remains the production
fallback until the separate cutover gate is approved.

The original self-contained concept remains a visual study. This document is the
behavioral source of truth, and the production physics lives in the shared
Python domain modules behind `app/api/`.

## Core principle

The course is the interface. A full-screen map and linked elevation view carry
the workflow; settings and detail live in overlays or below-fold panels, never
in stacked form pages. The four underlying steps remain Course, Segmentation,
Rider, and Plan, but are surfaced as progress on the map shell.

## Approved design decisions

1. **Map and profile selection stay linked.** Tapping a route/profile location
   selects and synchronizes the segment across the map, elevation dock, ribbon,
   and relevant detail.
2. **The course selector is user-specific.** Signed-in riders see their own
   imported courses. Shared courses are labeled separately, and guest mode uses
   starter samples.
3. **The plan has two first-class comparison plots.**
   - Power versus distance with the variable plan, CP, and optimal constant
     power on one axis.
   - Cumulative time difference between variable and constant pacing.
4. **The headline output is the color-grouped Pacing Playbook.** Similar
   terrain/effort categories receive one memorably rounded recommendation.
   - Categories combine grade with wind exposure where weather is available.
   - Each target is the duration-weighted mean of per-segment optimizer targets,
     rounded to the nearest 5 W.
   - Per-segment detail remains below the fold.
   - One category color is used consistently on route, map key, elevation,
     ribbon, cards, and detail.

## Feature preservation

The replacement path must preserve the useful Streamlit behavior:

- Four course sources: starter catalog, shared library, CSV upload, Strava fetch.
- Terrain-band, equal-distance, and recurring-clustering segmentation.
- Direct CP/W′, rider-type estimation, manual best-effort fitting, and cached
  Strava-derived power profiles.
- Constant and variable optimization against the same Python engine.
- W′ balance/utilization, current/stale result handling, and result export.
- Guest mode, OAuth scope handling, logout, and destructive disconnect/delete.

FIT/head-unit export, saved plans, durable jobs, and saved segmentation presets
are outside this transition unless the workplan explicitly moves them in.

## Build slices

- **A — Course shell:** full-screen map, starter/owned course atlas, provenance,
  linked elevation dock, and guest entry.
- **B — Segmentation:** three methods, controls, map/profile/ribbon selection,
  diagnostics only where retained by the checklist.
- **C — Rider and run:** all retained manual and Strava power sources, explicit
  apply, real optimizer submission, and cancellation/retry behavior.
- **D — Results:** grouped Playbook cards, stepped power, time comparison,
  W′ chart, CSV export, and detail below the fold.
- **E — Account and cutover:** OAuth, private ownership, privacy/deletion,
  performance, staging, rollback, and production acceptance.

## Invariants

- Production physics and optimization remain in `app/`.
- React receives typed, explicit API contracts and never emulates Streamlit
  session orchestration.
- A segment color has one meaning across every linked view.
- The Playbook, not a per-segment table, is the rider's primary takeaway.
- Guest mode works without Strava and without requiring PostgreSQL for starter
  courses or temporary uploads.
- Every Strava network operation is explicit. Never send raw or derived Strava
  data to an AI system.
- Applying a change and merely drafting a change remain distinct. Stale or
  failed runs may not replace the last successful plan.
- Course point grades are percentages; optimizer segment gradients are
  decimals. Convert by schema, never by magnitude.

See [REACT_TRANSITION_CHECKLIST.md](./REACT_TRANSITION_CHECKLIST.md) for the
approved feature decisions, PR sequence, child-session handoffs, and cutover
acceptance checks.
