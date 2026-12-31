# Pace Yourself — Map-First Build Spec

Status: direction locked by Chris 2026-12-25 ("I Immediately like the direction of this Map-First Concept A LOT more"). Supersedes the form-style UX-REWORK-PROPOSAL.md as the design direction; that proposal's feature inventory remains the preservation checklist.

Concept reference: Space `pace-yourself-map-first-concept` (design study; simplified in-page physics).

## Core principle

The course is the interface. Full-screen map + elevation visuals carry the workflow; settings and detail live in overlays and below-fold panels, never in stacked form flows. The 4 steps (Course → Segmentation → Rider → Plan) remain as the underlying state machine, surfaced as progress on the map shell rather than as pages of fields.

## Chris's tweaks (2026-12-25, verbatim intent)

1. **Map selector for segments: keep.** Tapping the map/profile selects and syncs segments everywhere.
2. **Course selector is user-specific.** Not a generic catalog: the selector shows the user's own courses — the Strava segments/courses they have pulled down (plus starter samples in guest mode). Atlas postcards become "your courses."
3. **Two line plots join the elevation-by-segment view:**
   - **Power plot:** variable-plan power vs distance, with the CP line and the optimal constant-power line drawn on the same axes.
   - **Time-comparison plot:** cumulative time difference between constant and variable pacing across the course (the existing app's time-delta chart, promoted to a first-class citizen).
4. **Distilled, color-grouped power targets (the headline output).** The segment-by-segment plan is grouped by color-coded terrain/effort category, and each category gets **one** power recommendation — e.g. Steep Climb, Climb, Flat–Headwind, Slight Descent–Tailwind. Per-segment wattages like Rise 369 W vs Climb 384 W are false fidelity; the plan a rider memorizes is the category card, not the table.
   - Category taxonomy: grade band × wind exposure (headwind / calm / tailwind on the shallow bands where wind dominates grade).
   - Category target = duration-weighted mean of the optimizer's per-segment targets within the category, rounded to the nearest 5 W.
   - Per-segment detail remains available below the fold for the curious; it is not the plan.
   - The map's effort coloring (Push / Press / Cruise / Float) and the category colors must be one system — a segment's color on the route IS its category.

## Feature preservation (from UX-REWORK-PROPOSAL.md inventory)

All current Streamlit functionality carries over: 4 course sources (starter catalog, shared library, CSV upload, Strava fetch), 3 segmentation methods with full controls and diagnostics, 3 rider power sources (manual CP, best-efforts fit, Strava-derived), 3 optimization run modes, W′ balance/utilization, stale-result detection, CSV export (FIT/head-unit export stays the known gap), guest mode, OAuth consent + scope handling, logout vs disconnect-and-delete.

## Stack decision (open, Baxter's recommendation stated)

The concept's core interactions — full-screen live map, tap-synced pins/profile/ribbon, overlaid panels — are what Streamlit does worst and the existing React/FastAPI shell (`ui/atelier-contour`, API already serves real optimization) does natively. Recommendation: build map-first in the React line on top of `app/api`, design language from the concept, Streamlit app remains the fallback until parity. Alternative: Streamlit + custom map component — feasible, but every interaction pays the rerun tax. Chris to confirm at spec review.

## Build slices (draft)

- A: Map shell + course atlas (user courses) + elevation dock, guest mode, starter courses.
- B: Segmentation on the map (3 methods, pins/ribbon/profile sync).
- C: Rider overlays (3 power sources) + Plan run (real optimizer via API).
- D: Results — category target cards, power plot, time-comparison plot, W′ chart, exports.
- E: Account/privacy (OAuth, disconnect-and-delete), polish, performance.
