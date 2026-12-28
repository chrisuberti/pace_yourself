# CdA Calibration — Smallest Validating Test Spec

Status: specced 2026-12-28 at Chris's direction. This is the kill-criterion K3 test for the tunable-CdA hook (logged on Idea Tracker idea #2, Pace Yourself).

## Question

Does a CdA estimated from a rider's own historical rides predict that rider's held-out rides better than the app's default CdA (0.356 m²)?

If no: the hook is dead; do not build the feature. If yes: it becomes the Rider step's headline in the map-first build ("we measured yours — tune it if you disagree").

## Where it runs

On Chris's hardware (Mac or zwift_box), never in cloud/GitHub. Per Chris's standing boundary, calibration files and ride-derived data stay on his machines; only code, synthetic fixtures, aggregate results, and this decision record travel. The estimation code is developed in the Muse repo clone, packaged for local execution, and the run reports back aggregates only: estimated CdA ± CI, and held-out error deltas.

## Data

- Chris's own FIT history with power-meter data (years of rides already in Training Buddy / Zwift Activities / Wahoo history).
- One bike only for the test (the one with the most power-meter rides); rider+bike mass fixed to known values.
- Required channels per ride: power, speed, GPS/barometric elevation. Rides missing power are excluded.

## Method

1. **Segment selection.** Extract steady-state segments: 60–300 s, low speed variance, no braking/coasting signatures (power > 0 throughout, no sharp decelerations), grade from barometric elevation smoothed over the segment.
2. **Wind control.** Prefer loops and out-and-back segments (wind cancels to first order); where weather data is available, downweight or exclude segments with reported wind above ~3 m/s. Robust loss (Huber) so gusty/outlier segments cannot drag the fit.
3. **Fit.** Joint least-squares for CdA and Crr using the existing physics kernel (`app/cycling_physics.py`) inverted: minimize predicted-vs-actual power (equivalently speed) residuals across selected segments. Report CdA with a bootstrap confidence interval (resample rides, not samples).
4. **Split.** Fit on a training subset (~70% of eligible rides, earlier period); freeze the estimate. Never tune on the holdout.

## Evaluation (the part that decides)

On held-out rides, run the dynamic simulator twice per ride: once with fitted CdA, once with the default 0.356 m². Compare per-ride speed MAE and total-time bias against the harness's recorded baselines (dynamic model: speed MAE 1.137 m/s, median time bias −6.74% on 243 rides — the fitted-CdA arm must beat the default-CdA arm on the same rides, paired comparison).

**Pass bar:** fitted CdA improves held-out speed MAE by ≥10% relative to default CdA, with time bias moving toward zero, AND the bootstrap CI on CdA is tight enough to matter (half-width ≤ 0.01 m²). Anything less is a fail or a "needs better segment selection" — not a ship.

## Outputs

- Aggregate results table (per arm: MAE, time bias, n rides) + the fitted CdA ± CI — these aggregates may come back to Muse/GitHub.
- A short decision record appended here: pass/fail, and if fail, which stage is blamed (segment selection, wind, fit) and whether a second attempt is warranted.

## Out of scope for this test

Crr-by-surface (gravel vs paved — separate research direction), W′ τ calibration, multi-bike profiles, any UI. This test is one rider, one bike, one number, one verdict.
