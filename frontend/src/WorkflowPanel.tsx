import { useEffect, useRef, useState, type FormEvent } from "react";
import type {
  ManualRiderInput,
  ManualRiderPreview,
  OptimizationJob,
  PowerProfileInput,
  PowerProfilePreview,
  PowerProfileSource,
  RacePlanResult,
  RiderType,
  SegmentationInput,
  SegmentationSummary,
} from "./domain";
import {
  BEST_EFFORT_FIELDS,
  BIKE_OPTIONS,
  POWER_SOURCE_OPTIONS,
  RIDER_TYPE_OPTIONS,
  formatElapsedTime,
  powerDurationGeometry,
  powerSourceLabel,
} from "./domain";

const BASE_CDA = {
  Road: { Hoods: 0.35, Drops: 0.33, Aero: 0.3 },
  TT: { Aero: 0.22 },
  Gravel: { Hoods: 0.38, Drops: 0.36 },
  MTB: { Flat: 0.4 },
} as const;

interface WorkflowPanelProps {
  step: number;
  segmentation: SegmentationInput;
  segmentationSummary: SegmentationSummary | null;
  rider: ManualRiderPreview;
  powerProfile: PowerProfilePreview | null;
  riderReady: boolean;
  job: OptimizationJob | null;
  result: RacePlanResult | null;
  busy: "segmentation" | "rider" | "profile" | "optimization" | null;
  error: string | null;
  onPreviewSegmentation: (input: SegmentationInput) => Promise<void>;
  onSaveRider: (input: ManualRiderInput) => Promise<void>;
  onPreviewPowerProfile: (input: PowerProfileInput) => Promise<void>;
  onOptimize: () => Promise<void>;
  onNavigate: (step: number) => void;
}

export function WorkflowPanel({
  step,
  segmentation,
  segmentationSummary,
  rider,
  powerProfile,
  riderReady,
  job,
  result,
  busy,
  error,
  onPreviewSegmentation,
  onSaveRider,
  onPreviewPowerProfile,
  onOptimize,
  onNavigate,
}: WorkflowPanelProps) {
  const [segmentDraft, setSegmentDraft] = useState({ ...segmentation });
  const [riderDraft, setRiderDraft] = useState<ManualRiderInput>({
    height_m: rider.height_m,
    weight_kg: rider.weight_kg,
    bike_type: rider.bike_type,
    bike_mass_kg: rider.bike_mass_kg,
    position: rider.position,
    crr: rider.crr,
    critical_power_w: rider.critical_power_w,
    w_prime_j: rider.w_prime_j,
  });

  const [powerSource, setPowerSource] = useState<PowerProfileSource>("direct");
  const [riderType, setRiderType] = useState<RiderType>("all_rounder");
  const [effortDraft, setEffortDraft] = useState<Record<number, number>>(
    () => Object.fromEntries(
      BEST_EFFORT_FIELDS.map((field) => [field.duration_s, field.default_power_w]),
    ),
  );
  const appliedProfileRef = useRef<PowerProfilePreview | null>(null);

  useEffect(() => {
    if (!powerProfile || powerProfile === appliedProfileRef.current) return;
    appliedProfileRef.current = powerProfile;
    setRiderDraft((current) => ({
      ...current,
      critical_power_w: Math.round(powerProfile.critical_power_w),
      w_prime_j: Math.round(powerProfile.w_prime_j),
    }));
  }, [powerProfile]);

  const applyPowerProfile = async () => {
    if (powerSource === "direct") {
      await onPreviewPowerProfile({
        source: "direct",
        critical_power_w: riderDraft.critical_power_w,
        w_prime_j: riderDraft.w_prime_j,
      });
    } else if (powerSource === "rider_type") {
      await onPreviewPowerProfile({
        source: "rider_type",
        rider_type: riderType,
        critical_power_w: riderDraft.critical_power_w,
      });
    } else {
      await onPreviewPowerProfile({
        source: "best_efforts",
        best_efforts: { ...effortDraft },
      });
    }
  };

  useEffect(() => setSegmentDraft({ ...segmentation }), [segmentation]);
  useEffect(() => setRiderDraft({
    height_m: rider.height_m,
    weight_kg: rider.weight_kg,
    bike_type: rider.bike_type,
    bike_mass_kg: rider.bike_mass_kg,
    position: rider.position,
    crr: rider.crr,
    critical_power_w: rider.critical_power_w,
    w_prime_j: rider.w_prime_j,
  }), [rider]);

  const changeNumber = (
    key: keyof SegmentationInput,
    value: string,
  ) => setSegmentDraft((current) => ({
    ...current,
    [key]: Number(value),
  }));

  const submitSegmentation = async (event: FormEvent) => {
    event.preventDefault();
    await onPreviewSegmentation(segmentDraft);
  };

  const submitRider = async (event: FormEvent) => {
    event.preventDefault();
    await onSaveRider(riderDraft);
  };

  if (step === 1) {
    return (
      <aside className="workflow-panel" aria-labelledby="segmentation-title">
        <div className="panel-kicker"><span>Step 2</span><span>Course structure</span></div>
        <h2 id="segmentation-title">Break the course into memorable sections.</h2>
        <p className="panel-lede">
          Preview the method on the map, then carry the same sections into the rider plan.
        </p>
        <form onSubmit={submitSegmentation}>
          <div className="method-tabs" role="radiogroup" aria-label="Segmentation method">
            {([
              ["terrain", "Terrain"],
              ["equal", "Equal"],
              ["clustering", "Clustering"],
            ] as const).map(([method, label]) => (
              <button
                key={method}
                type="button"
                role="radio"
                aria-checked={segmentDraft.method === method}
                onClick={() => setSegmentDraft((current) => ({ ...current, method }))}
              >
                {label}
              </button>
            ))}
          </div>

          {segmentDraft.method === "terrain" && (
            <div className="control-grid">
              <label>
                Flat threshold
                <span><input type="number" min="0.5" max="14" step="0.5" value={segmentDraft.flat_threshold} onChange={(event) => changeNumber("flat_threshold", event.target.value)} /> %</span>
              </label>
              <label>
                Steep threshold
                <span><input type="number" min="1" max="25" step="0.5" value={segmentDraft.steep_threshold} onChange={(event) => changeNumber("steep_threshold", event.target.value)} /> %</span>
              </label>
              <label className="control-wide">
                Minimum section
                <span><input type="number" min="0" max="2000" step="50" value={segmentDraft.min_segment_distance_m} onChange={(event) => changeNumber("min_segment_distance_m", event.target.value)} /> m</span>
              </label>
            </div>
          )}

          {segmentDraft.method === "equal" && (
            <label className="single-control">
              Number of sections
              <span><input type="number" min="2" max="30" value={segmentDraft.n_segments} onChange={(event) => changeNumber("n_segments", event.target.value)} /></span>
            </label>
          )}

          {segmentDraft.method === "clustering" && (
            <div className="control-grid">
              <label>
                Terrain groups
                <span><input type="number" min="2" max="8" value={segmentDraft.max_clusters} onChange={(event) => changeNumber("max_clusters", event.target.value)} /></span>
              </label>
              <label>
                Gradient weight
                <span><input type="number" min="0" max="1" step="0.1" value={segmentDraft.gradient_weight} onChange={(event) => {
                  const value = Number(event.target.value);
                  setSegmentDraft((current) => ({
                    ...current,
                    gradient_weight: value,
                    bearing_weight: Math.max(0, 1 - value),
                  }));
                }} /></span>
              </label>
              <label>
                Smoothing
                <span><input type="number" min="0" max="1000" step="25" value={segmentDraft.smoothing_distance_m} onChange={(event) => changeNumber("smoothing_distance_m", event.target.value)} /> m</span>
              </label>
              <label>
                Grade clip
                <span><input type="number" min="1" max="30" step="1" value={segmentDraft.gradient_clip} onChange={(event) => changeNumber("gradient_clip", event.target.value)} /> %</span>
              </label>
              <label className="control-wide">
                Minimum section
                <span><input type="number" min="0" max="2000" step="50" value={segmentDraft.min_segment_distance_m} onChange={(event) => changeNumber("min_segment_distance_m", event.target.value)} /> m</span>
              </label>
            </div>
          )}

          {error && <p className="panel-error" role="alert">{error}</p>}
          <button className="panel-primary" type="submit" disabled={busy === "segmentation"}>
            {busy === "segmentation" ? "Applying…" : segmentationSummary ? "Reapply segmentation" : "Preview & apply"}
          </button>
        </form>
        {segmentationSummary && (
          <div className="panel-result">
            <strong>{segmentationSummary.segment_count} recurring groups</strong>
            <span>{segmentationSummary.occurrence_count} contiguous course sections</span>
            <button type="button" onClick={() => onNavigate(2)}>
              Continue to rider <span aria-hidden="true">→</span>
            </button>
          </div>
        )}
      </aside>
    );
  }

  if (step === 2) {
    const bikeOptions = BIKE_OPTIONS.find((option) => option.value === riderDraft.bike_type)
      ?? BIKE_OPTIONS[0];
    const positionCda = (
      BASE_CDA[riderDraft.bike_type] as Record<string, number>
    )[riderDraft.position] ?? 0.35;
    const estimatedCda = positionCda * riderDraft.height_m / 1.75;
    const estimatedSystemMass = riderDraft.weight_kg + riderDraft.bike_mass_kg;
    const profileGeometry = powerProfile
      ? powerDurationGeometry(
        powerProfile.curve,
        powerProfile.efforts,
        powerProfile.critical_power_w,
        320,
        150,
      )
      : null;
    const profileEdited = powerProfile !== null && (
      Math.round(powerProfile.critical_power_w) !== riderDraft.critical_power_w
      || Math.round(powerProfile.w_prime_j) !== riderDraft.w_prime_j
    );
    return (
      <aside className="workflow-panel" aria-labelledby="rider-title">
        <div className="panel-kicker"><span>Step 3</span><span>Rider profile</span></div>
        <h2 id="rider-title">Give the model the rider, not a guess.</h2>
        <p className="panel-lede">
          Manual inputs work in guest mode. CdA updates from bike, position, and height.
        </p>
        <form onSubmit={submitRider}>
          <div className="control-grid">
            <label>Height <span><input type="number" min="1.4" max="2.2" step="0.01" value={riderDraft.height_m} onChange={(event) => setRiderDraft((current) => ({ ...current, height_m: Number(event.target.value) }))} /> m</span></label>
            <label>Weight <span><input type="number" min="35" max="160" step="0.5" value={riderDraft.weight_kg} onChange={(event) => setRiderDraft((current) => ({ ...current, weight_kg: Number(event.target.value) }))} /> kg</span></label>
            <label>Critical power <span><input type="number" min="100" max="500" step="5" value={riderDraft.critical_power_w} onChange={(event) => setRiderDraft((current) => ({ ...current, critical_power_w: Number(event.target.value) }))} /> W</span></label>
            <label>W′ <span><input type="number" min="1" max="100" step="1" value={riderDraft.w_prime_j / 1000} onChange={(event) => setRiderDraft((current) => ({ ...current, w_prime_j: Number(event.target.value) * 1000 }))} /> kJ</span></label>
            <label>
              Bike
              <select value={riderDraft.bike_type} onChange={(event) => {
                const option = BIKE_OPTIONS.find((candidate) => candidate.value === event.target.value);
                if (!option) return;
                setRiderDraft((current) => ({
                  ...current,
                  bike_type: option.value,
                  bike_mass_kg: option.mass,
                  position: option.positions[0],
                  crr: option.crr,
                }));
              }}>
                {BIKE_OPTIONS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
              </select>
            </label>
            <label>
              Position
              <select value={riderDraft.position} onChange={(event) => setRiderDraft((current) => ({ ...current, position: event.target.value }))}>
                {bikeOptions.positions.map((position) => <option key={position} value={position}>{position}</option>)}
              </select>
            </label>
            <label>Bike mass <span><input type="number" min="4" max="30" step="0.5" value={riderDraft.bike_mass_kg} onChange={(event) => setRiderDraft((current) => ({ ...current, bike_mass_kg: Number(event.target.value) }))} /> kg</span></label>
            <label>Crr <span><input type="number" min="0.0005" max="0.03" step="0.0005" value={riderDraft.crr} onChange={(event) => setRiderDraft((current) => ({ ...current, crr: Number(event.target.value) }))} /></span></label>
          </div>
          <div className="rider-derived">
            <span><small>System mass</small>{estimatedSystemMass.toFixed(1)} kg</span>
            <span><small>Estimated CdA</small>{estimatedCda.toFixed(3)} m²</span>
            <span><small>Power / mass</small>{(riderDraft.critical_power_w / riderDraft.weight_kg).toFixed(2)} W/kg</span>
          </div>
          <div className="power-profile">
            <div className="method-tabs" role="radiogroup" aria-label="Power profile source">
              {POWER_SOURCE_OPTIONS.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={powerSource === option.value}
                  onClick={() => setPowerSource(option.value)}
                >
                  {option.label}
                </button>
              ))}
            </div>
            {powerSource === "direct" && (
              <p className="power-note">
                Uses the critical power and W′ from the form above.
              </p>
            )}
            {powerSource === "rider_type" && (
              <div className="control-grid">
                <label>
                  Rider type
                  <select value={riderType} onChange={(event) => setRiderType(event.target.value as RiderType)}>
                    {RIDER_TYPE_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>{option.label}</option>
                    ))}
                  </select>
                </label>
                <p className="power-note">
                  W′ is estimated from the critical power in the form above.
                </p>
              </div>
            )}
            {powerSource === "best_efforts" && (
              <div className="control-grid">
                {BEST_EFFORT_FIELDS.map((field) => (
                  <label key={field.duration_s}>
                    Best {field.label}
                    <span>
                      <input
                        type="number"
                        min="0"
                        max="2000"
                        step="5"
                        value={effortDraft[field.duration_s] ?? 0}
                        onChange={(event) => setEffortDraft((current) => ({
                          ...current,
                          [field.duration_s]: Number(event.target.value),
                        }))}
                      /> W
                    </span>
                  </label>
                ))}
                <p className="power-note">
                  CP and W′ are fitted from at least two efforts between 2 and 30 minutes.
                </p>
              </div>
            )}
            <button
              className="panel-secondary"
              type="button"
              onClick={() => void applyPowerProfile()}
              disabled={busy === "profile"}
            >
              {busy === "profile" ? "Applying…" : "Apply power profile"}
            </button>
            {powerProfile && profileGeometry && (
              <figure className="power-chart">
                <svg viewBox="0 0 320 150" role="img" aria-label="Power-duration curve for the applied profile">
                  <line
                    className="power-cp-line"
                    x1="10"
                    x2="310"
                    y1={profileGeometry.cpY}
                    y2={profileGeometry.cpY}
                  />
                  <path className="power-curve" d={profileGeometry.path} />
                  {profileGeometry.markers.map((marker, index) => (
                    <circle
                      key={index}
                      className="power-effort"
                      cx={marker.x}
                      cy={marker.y}
                      r="3.5"
                    />
                  ))}
                </svg>
                <figcaption>
                  Plan profile — {powerSourceLabel(powerProfile.source)}:
                  {" "}CP {Math.round(powerProfile.critical_power_w)} W
                  {" "}· W′ {(powerProfile.w_prime_j / 1000).toFixed(1)} kJ
                  {profileEdited && " · Form edited since apply — Save rider uses the form values."}
                </figcaption>
              </figure>
            )}
          </div>
          {error && <p className="panel-error" role="alert">{error}</p>}
          <button className="panel-primary" type="submit" disabled={busy === "rider"}>
            {busy === "rider" ? "Saving…" : "Save rider"}
          </button>
        </form>
        <div className="panel-result">
          <strong>{rider.critical_power_w.toFixed(0)} W CP · {rider.w_prime_j / 1000} kJ W′</strong>
          <span>Manual rider ready for the production optimizer.</span>
          <button type="button" disabled={!riderReady} onClick={() => onNavigate(3)}>
            Continue to plan <span aria-hidden="true">→</span>
          </button>
        </div>
      </aside>
    );
  }

  if (step === 3) {
    const running = job?.status === "queued" || job?.status === "running";
    return (
      <aside className="workflow-panel plan-panel" aria-labelledby="plan-title">
        <div className="panel-kicker"><span>Step 4</span><span>Optimization</span></div>
        <h2 id="plan-title">
          {result ? result.headline : "Turn the course into a plan you can ride."}
        </h2>
        <p className="panel-lede">
          {result
            ? result.comparison
            : "Run the real constant and terrain-aware optimizer with this course, segmentation, and rider."}
        </p>
        {result && (
          <div className="plan-stats">
            <span><small>Recommended</small>{formatElapsedTime(
              result.recommended_strategy === "variable"
                ? result.variable.elapsed_seconds
                : result.constant.elapsed_seconds
            )}</span>
            <span><small>Constant</small>{formatElapsedTime(result.constant.elapsed_seconds)}</span>
            <span><small>Average power</small>{Math.round(
              result.recommended_strategy === "variable"
                ? result.variable.average_power_w
                : result.constant.average_power_w
            )} W</span>
          </div>
        )}
        {running && (
          <div className="optimization-progress" role="status">
            <span />
            <strong>{job.stage}</strong>
            <small>The worker is using the production course physics.</small>
          </div>
        )}
        {error && <p className="panel-error" role="alert">{error}</p>}
        <button
          className="panel-primary"
          type="button"
          onClick={() => void onOptimize()}
          disabled={busy === "optimization" || running}
        >
          {running ? "Building plan…" : result ? "Run plan again" : "Build pacing plan"}
        </button>
        {result && <p className="plan-disclaimer">Prediction, not a performance guarantee.</p>}
      </aside>
    );
  }

  return null;
}
