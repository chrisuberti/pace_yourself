import type { KeyboardEvent, PointerEvent } from "react";
import type {
  RacePlanResult,
  SegmentationSummary,
  StarterCourseDetail,
} from "./domain";
import {
  categoryForGrade,
  elevationPath,
  nearestPointIndex,
  segmentForPointIndex,
  segmentVisual,
} from "./domain";
import { formatElevation, formatKilometres } from "./domain";
import {
  RESULT_CHART_PADDING,
  RESULT_CHART_WIDTH,
} from "./chart-layout";

interface ElevationDockProps {
  course: StarterCourseDetail;
  selectedPointIndex: number;
  onSelectPoint: (index: number) => void;
  segmentation?: SegmentationSummary | null;
  result?: RacePlanResult | null;
}

const HEIGHT = 132;
const WIDTH = RESULT_CHART_WIDTH;
const PLOT_LEFT = RESULT_CHART_PADDING.left;
const PLOT_RIGHT = RESULT_CHART_PADDING.right;
const PLOT_WIDTH = WIDTH - PLOT_LEFT - PLOT_RIGHT;

export function ElevationDock({
  course,
  selectedPointIndex,
  onSelectPoint,
  segmentation = null,
  result = null,
}: ElevationDockProps) {
  const path = elevationPath(
    course.points,
    WIDTH,
    HEIGHT,
    9,
    16,
    PLOT_LEFT,
    PLOT_RIGHT,
  );
  const selected = course.points[selectedPointIndex] ?? course.points[0];
  const selectedSegment = !result && segmentation
    ? segmentForPointIndex(segmentation, selectedPointIndex, selected.distance_m)
    : undefined;
  const selectedVisual = selectedSegment && segmentation
    ? segmentVisual(segmentation, selectedSegment)
    : null;
  const distanceRange = (
    course.points[course.points.length - 1].distance_m
    - course.points[0].distance_m
  ) || 1;
  const selectedX = (
    (selected.distance_m - course.points[0].distance_m) / distanceRange
  ) * PLOT_WIDTH + PLOT_LEFT;
  const elevationRange = (
    course.elevation_max_m - course.elevation_min_m
  ) || 1;
  const selectedY = 9
    + (1 - (selected.elevation_m - course.elevation_min_m) / elevationRange)
      * (HEIGHT - 25);
  const areaPath = `${path} L${WIDTH - PLOT_RIGHT},${HEIGHT - 16} L${PLOT_LEFT},${HEIGHT - 16} Z`;

  const selectAtPointer = (event: PointerEvent<SVGSVGElement>) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    const viewX = (event.clientX - bounds.left) / bounds.width * WIDTH;
    const progress = (viewX - PLOT_LEFT) / PLOT_WIDTH;
    onSelectPoint(nearestPointIndex(course.points, progress));
  };

  const moveByKeyboard = (event: KeyboardEvent<SVGSVGElement>) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const direction = event.key === "ArrowRight" ? 1 : -1;
    onSelectPoint(Math.max(
      0,
      Math.min(course.points.length - 1, selectedPointIndex + direction * 10),
    ));
  };

  return (
    <section className="elevation-dock" aria-labelledby="elevation-title">
      <div className="dock-heading">
        <div>
          <span className="eyebrow" id="elevation-title">Elevation profile</span>
          <strong>{formatKilometres(selected.distance_m)}</strong>
          <span className="dock-reading">
            {formatElevation(selected.elevation_m)}
            <span aria-hidden="true"> · </span>
            {selected.gradient_pct >= 0 ? "+" : ""}
            {selected.gradient_pct.toFixed(1)}%
          </span>
          {selectedSegment && selectedVisual && (
            <span className="dock-segment">
              <span
                className="dock-segment-swatch"
                style={{ background: selectedVisual.color }}
                aria-hidden="true"
              />
              {selectedVisual.number} · {selectedVisual.label}
              <span className="dock-segment-meta">
                {formatKilometres(selectedSegment.start_m)}
                {"–"}
                {formatKilometres(selectedSegment.end_m)}
                <span aria-hidden="true"> · </span>
                {selectedSegment.gradient_pct >= 0 ? "+" : ""}
                {selectedSegment.gradient_pct.toFixed(1)}%
              </span>
            </span>
          )}
        </div>
        <p>Move across the profile to locate that point on the map.</p>
      </div>
      <svg
        className={`elevation-chart ${segmentation ? "segmented" : ""}`}
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        preserveAspectRatio="none"
        role="slider"
        tabIndex={0}
        aria-label="Course distance and elevation"
        aria-valuemin={0}
        aria-valuemax={Math.round(course.distance_m)}
        aria-valuenow={Math.round(selected.distance_m)}
        onPointerDown={selectAtPointer}
        onPointerMove={(event) => {
          if (event.buttons === 1) selectAtPointer(event);
        }}
        onKeyDown={moveByKeyboard}
      >
        <defs>
          <linearGradient id="elevationFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--verm)" stopOpacity="0.32" />
            <stop offset="100%" stopColor="var(--verm)" stopOpacity="0.04" />
          </linearGradient>
        </defs>
        <line className="profile-grid" x1={PLOT_LEFT} y1="40" x2={WIDTH - PLOT_RIGHT} y2="40" />
        <line className="profile-grid" x1={PLOT_LEFT} y1="84" x2={WIDTH - PLOT_RIGHT} y2="84" />
        {!result && segmentation?.segments.map((segment) => {
          const visual = segmentVisual(segmentation, segment);
          const start = PLOT_LEFT + Math.max(
            0,
            segment.start_m / Math.max(course.distance_m, 1) * PLOT_WIDTH,
          );
          const end = PLOT_LEFT + Math.min(
            PLOT_WIDTH,
            segment.end_m / Math.max(course.distance_m, 1) * PLOT_WIDTH,
          );
          return (
            <g key={`shade-${segment.sequence}-${segment.start_m}`}>
              <rect
                className="profile-segment-shade"
                x={start}
                y="0"
                width={Math.max(1, end - start)}
                height={HEIGHT}
                fill={visual.color}
              />
              {end - start > 28 && (
                <text
                  className="profile-segment-number"
                  x={(start + end) / 2}
                  y="18"
                  textAnchor="middle"
                >
                  {visual.number}
                </text>
              )}
            </g>
          );
        })}
        {result && result.recommended_points.map((point, index) => {
          if (index === 0) return null;
          const previous = result.recommended_points[index - 1];
          const category = categoryForGrade(point.gradient_pct);
          const start = PLOT_LEFT + previous.distance_m / Math.max(course.distance_m, 1) * PLOT_WIDTH;
          const end = PLOT_LEFT + point.distance_m / Math.max(course.distance_m, 1) * PLOT_WIDTH;
          return (
            <rect
              key={`plan-shade-${point.distance_m}`}
              className="profile-segment-shade"
              x={start}
              y="0"
              width={Math.max(1, end - start)}
              height={HEIGHT}
              fill={category.color}
            />
          );
        })}
        <path className="profile-area" d={areaPath} />
        <path className="profile-line-shadow" d={path} />
        <path className="profile-line" d={path} />
        <line className="profile-cursor" x1={selectedX} y1="0" x2={selectedX} y2={HEIGHT} />
        <circle className="profile-point" cx={selectedX} cy={selectedY} r="6" />
        <text className="chart-axis" x={PLOT_LEFT} y={HEIGHT - 3}>0 km</text>
        <text className="chart-axis" x={PLOT_LEFT + PLOT_WIDTH / 2} y={HEIGHT - 3} textAnchor="middle">{(course.distance_m / 2000).toFixed(1)} km</text>
        <text className="chart-axis" x={PLOT_LEFT + PLOT_WIDTH} y={HEIGHT - 3} textAnchor="end">{(course.distance_m / 1000).toFixed(1)} km</text>
      </svg>
    </section>
  );
}
