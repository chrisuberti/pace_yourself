import type { KeyboardEvent, PointerEvent } from "react";
import type { SegmentationSummary, StarterCourseDetail } from "./domain";
import {
  elevationPath,
  nearestPointIndex,
  segmentVisual,
} from "./domain";
import { formatElevation, formatKilometres } from "./domain";

interface ElevationDockProps {
  course: StarterCourseDetail;
  selectedPointIndex: number;
  onSelectPoint: (index: number) => void;
  segmentation?: SegmentationSummary | null;
}

const WIDTH = 1200;
const HEIGHT = 132;

export function ElevationDock({
  course,
  selectedPointIndex,
  onSelectPoint,
  segmentation = null,
}: ElevationDockProps) {
  const path = elevationPath(course.points, WIDTH, HEIGHT, 9, 16);
  const selected = course.points[selectedPointIndex] ?? course.points[0];
  const distanceRange = (
    course.points[course.points.length - 1].distance_m
    - course.points[0].distance_m
  ) || 1;
  const selectedX = (
    (selected.distance_m - course.points[0].distance_m) / distanceRange
  ) * WIDTH;
  const elevationRange = (
    course.elevation_max_m - course.elevation_min_m
  ) || 1;
  const selectedY = 9
    + (1 - (selected.elevation_m - course.elevation_min_m) / elevationRange)
      * (HEIGHT - 25);
  const areaPath = `${path} L${WIDTH},${HEIGHT - 16} L0,${HEIGHT - 16} Z`;

  const selectAtPointer = (event: PointerEvent<SVGSVGElement>) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    const progress = (event.clientX - bounds.left) / bounds.width;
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
        <line className="profile-grid" x1="0" y1="40" x2={WIDTH} y2="40" />
        <line className="profile-grid" x1="0" y1="84" x2={WIDTH} y2="84" />
        {segmentation?.segments.map((segment) => {
          const visual = segmentVisual(segmentation, segment);
          const start = Math.max(0, segment.start_m / Math.max(course.distance_m, 1) * WIDTH);
          const end = Math.min(WIDTH, segment.end_m / Math.max(course.distance_m, 1) * WIDTH);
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
        <path className="profile-area" d={areaPath} />
        <path className="profile-line-shadow" d={path} />
        <path className="profile-line" d={path} />
        <line className="profile-cursor" x1={selectedX} y1="0" x2={selectedX} y2={HEIGHT} />
        <circle className="profile-point" cx={selectedX} cy={selectedY} r="6" />
      </svg>
      <div className="elevation-scale" aria-hidden="true">
        <span>0 km</span>
        <span>{(course.distance_m / 2000).toFixed(1)} km</span>
        <span>{(course.distance_m / 1000).toFixed(1)} km</span>
      </div>
      {segmentation && (
        <div className="segment-ribbon" role="group" aria-label="Course sections">
          {segmentation.segments.map((segment) => {
            const visual = segmentVisual(segmentation, segment);
            const isSelected = (
              selected.distance_m >= segment.start_m
              && selected.distance_m <= segment.end_m
            );
            return (
              <button
                key={`${segment.sequence}-${segment.start_m}`}
                type="button"
                aria-pressed={isSelected}
                aria-label={`${visual.label}, group ${visual.number}, occurrence ${segment.occurrence ?? segment.sequence}, ${(segment.distance_m / 1000).toFixed(1)} kilometers`}
                style={{
                  backgroundColor: visual.color,
                  flexGrow: Math.max(1, segment.distance_m),
                }}
                onClick={() => onSelectPoint(nearestPointIndex(
                  course.points,
                  (segment.start_m + segment.end_m)
                    / 2
                    / Math.max(course.distance_m, 1),
                ))}
              >
                <strong>{visual.number}</strong>
                <small>{(segment.distance_m / 1000).toFixed(1)} km</small>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
