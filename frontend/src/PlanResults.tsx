import { useMemo } from "react";
import { ElevationDock } from "./ElevationDock";
import {
  RESULT_CHART_PADDING,
  RESULT_CHART_WIDTH,
  steppedIntervalPath,
} from "./chart-layout";
import type {
  RacePlanResult,
  SegmentationSummary,
  StarterCourseDetail,
} from "./domain";
import {
  categoryForGrade,
  formatDistance,
  formatElapsedTime,
  groupedCategoryTargets,
  intervalWeightedPower,
} from "./domain";

function plotLine(
  points: number[],
  x: (index: number) => number,
  y: (value: number) => number,
): string {
  return points.map((value, index) => (
    `${index === 0 ? "M" : "L"}${x(index).toFixed(2)},${y(value).toFixed(2)}`
  )).join(" ");
}

function PowerChart({ result }: { result: RacePlanResult }) {
  const height = 235;
  const padding = RESULT_CHART_PADDING;
  const points = result.recommended_points;
  if (points.length < 2) return null;
  const distance = Math.max(result.course.distance_m, 1);
  const maxPower = Math.max(
    result.rider.critical_power_w,
    result.constant.power_w ?? 0,
    ...points.map((point) => point.power_w),
  ) * 1.12;
  const x = (index: number) => (
    padding.left
    + points[index].distance_m / distance
      * (RESULT_CHART_WIDTH - padding.left - padding.right)
  );
  const y = (power: number) => (
    padding.top
    + (1 - power / maxPower)
      * (height - padding.top - padding.bottom)
  );
  const powerPath = steppedIntervalPath(
    points.map((point) => point.power_w),
    x,
    y,
  );
  const constantPower = result.constant.power_w ?? result.constant.average_power_w;

  return (
    <article className="result-chart-card">
      <header>
        <div><span className="eyebrow">Power by distance</span><h3>Spend the watts where they matter.</h3></div>
        <strong>{result.recommended_strategy === "variable" ? "Variable plan" : "Steady plan"}</strong>
      </header>
      <svg viewBox={`0 0 ${RESULT_CHART_WIDTH} ${height}`} role="img" aria-label="Plan power compared with critical power and optimal constant power">
        {[0, 0.5, 1].map((fraction) => (
          <line key={fraction} className="chart-grid" x1={padding.left} x2={RESULT_CHART_WIDTH - padding.right} y1={padding.top + fraction * (height - padding.top - padding.bottom)} y2={padding.top + fraction * (height - padding.top - padding.bottom)} />
        ))}
        <path className="power-area" d={`${powerPath}L${x(points.length - 1)} ${height - padding.bottom}L${x(0)} ${height - padding.bottom}Z`} />
        <path className="power-plan-line" d={powerPath} />
        <line className="cp-line" x1={padding.left} x2={RESULT_CHART_WIDTH - padding.right} y1={y(result.rider.critical_power_w)} y2={y(result.rider.critical_power_w)} />
        <line className="constant-line" x1={padding.left} x2={RESULT_CHART_WIDTH - padding.right} y1={y(constantPower)} y2={y(constantPower)} />
        <text className="chart-label cp-label" x={RESULT_CHART_WIDTH - padding.right} y={y(result.rider.critical_power_w) - 6} textAnchor="end">CP {result.rider.critical_power_w.toFixed(0)} W</text>
        <text className="chart-label constant-label" x={RESULT_CHART_WIDTH - padding.right} y={y(constantPower) + 14} textAnchor="end">Constant {constantPower.toFixed(0)} W</text>
        <text className="chart-axis" x={padding.left} y={height - 8}>0 km</text>
        <text className="chart-axis" x={RESULT_CHART_WIDTH - padding.right} y={height - 8} textAnchor="end">{(distance / 1000).toFixed(1)} km</text>
      </svg>
      <div className="chart-legend">
        <span><i className="legend-plan" />Plan</span>
        <span><i className="legend-cp" />Critical power</span>
        <span><i className="legend-constant" />Optimal constant</span>
      </div>
    </article>
  );
}

function TimeChart({ result }: { result: RacePlanResult }) {
  const points = result.time_comparison_points;
  if (points.length < 2) return null;
  const height = 220;
  const padding = RESULT_CHART_PADDING;
  const distance = Math.max(result.course.distance_m, 1);
  const maxAbs = Math.max(5, ...points.map((point) => Math.abs(point.variable_ahead_s))) * 1.15;
  const x = (index: number) => (
    padding.left
    + points[index].distance_m / distance
      * (RESULT_CHART_WIDTH - padding.left - padding.right)
  );
  const y = (delta: number) => (
    padding.top
    + (maxAbs - delta) / (2 * maxAbs)
      * (height - padding.top - padding.bottom)
  );
  const path = plotLine(points.map((point) => point.variable_ahead_s), x, y);
  const finalDelta = points.at(-1)?.variable_ahead_s ?? 0;
  return (
    <article className="result-chart-card">
      <header>
        <div><span className="eyebrow">Cumulative time comparison</span><h3>Where the plan earns the gap.</h3></div>
        <strong className={finalDelta >= 0 ? "positive" : ""}>
          {Math.abs(finalDelta) < 0.5
            ? "Effectively tied"
            : `${Math.abs(finalDelta).toFixed(1)} s ${finalDelta > 0 ? "ahead" : "behind"}`}
        </strong>
      </header>
      <svg viewBox={`0 0 ${RESULT_CHART_WIDTH} ${height}`} role="img" aria-label="Variable pacing elapsed-time advantage compared with constant power">
        <line className="time-zero" x1={padding.left} x2={RESULT_CHART_WIDTH - padding.right} y1={y(0)} y2={y(0)} />
        <path className="time-line" d={path} />
        <circle className="time-finish" cx={x(points.length - 1)} cy={y(finalDelta)} r="5" />
        <text className="chart-axis" x={padding.left} y={height - 9}>0 km</text>
        <text className="chart-axis" x={RESULT_CHART_WIDTH - padding.right} y={height - 9} textAnchor="end">{(distance / 1000).toFixed(1)} km</text>
      </svg>
      <p className="chart-note">Above zero means the terrain-aware plan is ahead of the constant-power simulation.</p>
    </article>
  );
}

function WPrimeChart({ result }: { result: RacePlanResult }) {
  const points = result.recommended_points;
  const height = 190;
  const padding = RESULT_CHART_PADDING;
  const distance = Math.max(result.course.distance_m, 1);
  const maximum = result.rider.w_prime_j;
  const x = (index: number) => (
    padding.left + points[index].distance_m / distance
      * (RESULT_CHART_WIDTH - padding.left - padding.right)
  );
  const y = (joules: number) => (
    padding.top
    + (1 - Math.max(0, joules) / maximum)
      * (height - padding.top - padding.bottom)
  );
  const path = plotLine(points.map((point) => point.w_remaining_j), x, y);
  const minimum = Math.min(...points.map((point) => point.w_remaining_j));
  return (
    <article className="result-chart-card">
      <header>
        <div><span className="eyebrow">W′ balance</span><h3>Keep something in reserve.</h3></div>
        <strong>{(minimum / 1000).toFixed(1)} kJ low point</strong>
      </header>
      <svg viewBox={`0 0 ${RESULT_CHART_WIDTH} ${height}`} role="img" aria-label="W prime balance over course distance">
        <line className="chart-grid" x1={padding.left} x2={RESULT_CHART_WIDTH - padding.right} y1={y(0)} y2={y(0)} />
        <path className="wprime-area" d={`${path}L${x(points.length - 1)} ${height - padding.bottom}L${x(0)} ${height - padding.bottom}Z`} />
        <path className="wprime-line" d={path} />
        <text className="chart-axis" x={padding.left} y={height - 8}>0 km</text>
        <text className="chart-axis" x={RESULT_CHART_WIDTH - padding.right} y={height - 8} textAnchor="end">{(distance / 1000).toFixed(1)} km</text>
      </svg>
    </article>
  );
}

function downloadCsv(result: RacePlanResult) {
  const rows = [
    ["distance_m", "elevation_m", "gradient_pct", "power_w", "speed_kmh", "w_remaining_j", "cumulative_time_s"],
    ...result.recommended_points.map((point) => [
      point.distance_m.toFixed(2),
      point.elevation_m.toFixed(2),
      point.gradient_pct.toFixed(3),
      point.power_w.toFixed(2),
      point.speed_kmh.toFixed(3),
      point.w_remaining_j.toFixed(2),
      point.cumulative_time_s.toFixed(2),
    ]),
  ];
  const blob = new Blob([
    rows.map((row) => row.join(",")).join("\n"),
  ], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${result.course.slug}-pace-plan.csv`;
  anchor.click();
  URL.revokeObjectURL(url);
}

interface PlanResultsProps {
  result: RacePlanResult;
  course: StarterCourseDetail;
  selectedPointIndex: number;
  segmentation: SegmentationSummary | null;
  onSelectPoint: (index: number) => void;
}

export function PlanResults({
  result,
  course,
  selectedPointIndex,
  segmentation,
  onSelectPoint,
}: PlanResultsProps) {
  const categories = useMemo(() => groupedCategoryTargets(result), [result]);
  const segmentTarget = (startM: number, endM: number) => {
    const average = intervalWeightedPower(
      result.recommended_points,
      startM,
      endM,
    ) ?? result.constant.average_power_w;
    return Math.round(average / 5) * 5;
  };
  return (
    <section className="plan-results" aria-labelledby="playbook-title">
      <div className="results-heading">
        <div>
          <span className="eyebrow">Your pacing playbook</span>
          <h2 id="playbook-title">{categories.length} numbers to remember.</h2>
          <p>Each color is one repeatable instruction. Category targets are duration-weighted and rounded to the nearest 5 W.</p>
        </div>
        <button type="button" onClick={() => downloadCsv(result)}>Download CSV</button>
      </div>
      <div className="category-grid">
        {categories.map((category) => (
          <article key={category.id} className="category-card" style={{ borderColor: category.color }}>
            <span className="category-color" style={{ background: category.color }} />
            <div>
              <small>{category.label}</small>
              <strong>{category.power_w} <span>W</span></strong>
              <p>{Math.round(category.power_w / result.rider.critical_power_w * 100)}% CP · {category.occurrences} {category.occurrences === 1 ? "section" : "sections"}</p>
              <span className="category-meta">{formatDistance(category.distance_m)} · {formatElapsedTime(category.duration_s)}</span>
            </div>
          </article>
        ))}
      </div>
      <ElevationDock
        course={course}
        selectedPointIndex={selectedPointIndex}
        onSelectPoint={onSelectPoint}
        segmentation={segmentation}
        result={result}
      />
      <div className="result-charts">
        <PowerChart result={result} />
        <TimeChart result={result} />
        <WPrimeChart result={result} />
      </div>
      <details className="segment-detail">
        <summary>Per-segment detail</summary>
        <div className="segment-table-wrap">
          <table>
            <thead><tr><th>Section</th><th>Terrain</th><th>Distance</th><th>Grade</th><th>Plan target</th><th>Riding note</th></tr></thead>
            <tbody>
              {result.segmentation.segments.map((segment, index) => {
                const category = categoryForGrade(segment.gradient_pct);
                const matching = result.moments
                  .filter((moment) => (
                    Math.min(moment.end_m, segment.end_m)
                    - Math.max(moment.start_m, segment.start_m)
                  ) > 0)
                  .sort((left, right) => (
                    (
                      Math.min(right.end_m, segment.end_m)
                      - Math.max(right.start_m, segment.start_m)
                    )
                    - (
                      Math.min(left.end_m, segment.end_m)
                      - Math.max(left.start_m, segment.start_m)
                    )
                  ))[0];
                return (
                  <tr key={`${segment.sequence}-${index}`}>
                    <td><span className="section-swatch" style={{ background: category.color }} />{segment.sequence}</td>
                    <td>{segment.terrain.replaceAll("_", " ")}</td>
                    <td>{formatDistance(segment.distance_m)}</td>
                    <td>{segment.gradient_pct.toFixed(1)}%</td>
                    <td>{segmentTarget(segment.start_m, segment.end_m)} W</td>
                    <td>{matching?.advice ?? "Hold the category target through this section."}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}
