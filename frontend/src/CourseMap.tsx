import { useEffect, useMemo } from "react";
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap } from "react-leaflet";
import type { LeafletMouseEvent, LatLngBoundsExpression, LatLngExpression } from "leaflet";
import type {
  RacePlanResult,
  SegmentationSummary,
  StarterCourseDetail,
} from "./domain";
import {
  categoryForGrade,
  segmentAtPoint,
  segmentVisual,
  nearestGeographicPoint,
} from "./domain";

interface CourseMapProps {
  course: StarterCourseDetail;
  selectedPointIndex: number;
  onSelectPoint: (index: number) => void;
  segmentation?: SegmentationSummary | null;
  result?: RacePlanResult | null;
  hasRightPanel?: boolean;
}

function FitCourse({
  positions,
  hasRightPanel,
}: {
  positions: LatLngExpression[];
  hasRightPanel: boolean;
}) {
  const map = useMap();
  useEffect(() => {
    const bounds = positions as LatLngBoundsExpression;
    const fit = () => {
      const compact = map.getSize().x < 720;
      map.fitBounds(bounds, {
        animate: false,
        paddingTopLeft: compact
          ? [28, 228]
          : hasRightPanel
            ? [40, 40]
            : [420, 40],
        paddingBottomRight: compact
          ? [28, 28]
          : hasRightPanel
            ? [430, 40]
            : [40, 40],
      });
    };
    fit();
    map.on("resize", fit);
    return () => {
      map.off("resize", fit);
    };
  }, [map, positions, hasRightPanel]);
  return null;
}

export function CourseMap({
  course,
  selectedPointIndex,
  onSelectPoint,
  segmentation = null,
  result = null,
  hasRightPanel = false,
}: CourseMapProps) {
  const positions = useMemo(
    () => course.points.map((point) => (
      [point.lat, point.lon] as [number, number]
    )),
    [course.points],
  );
  const first = course.points[0];
  const last = course.points[course.points.length - 1];
  const selected = course.points[selectedPointIndex] ?? first;
  const routeGroups = useMemo(() => {
    if (result) {
      const groups: { positions: [number, number][]; color: string; number: number }[] = [];
      let resultIndex = 0;
      for (let index = 0; index < course.points.length - 1; index += 1) {
        const distance = course.points[index].distance_m;
        while (
          resultIndex + 1 < result.recommended_points.length
          && result.recommended_points[resultIndex + 1].distance_m < distance
        ) {
          resultIndex += 1;
        }
        const category = categoryForGrade(
          result.recommended_points[resultIndex].gradient_pct,
        );
        const previous = groups.at(-1);
        if (!previous || previous.color !== category.color) {
          groups.push({
            positions: [positions[index], positions[index + 1]],
            color: category.color,
            number: groups.length + 1,
          });
        } else {
          previous.positions.push(positions[index + 1]);
        }
      }
      return groups;
    }
    if (!segmentation) {
      return [{ positions, color: "#d9481f", number: 0 }];
    }
    const groups: { positions: [number, number][]; color: string; number: number }[] = [];
    for (let index = 0; index < course.points.length - 1; index += 1) {
      const segmentId = segmentation.point_segment_ids[index] ?? 0;
      const segment = segmentAtPoint(segmentation, segmentId);
      const visual = segment ? segmentVisual(segmentation, segment) : null;
      const color = visual?.color ?? "#d9481f";
      const number = visual?.number ?? segmentId;
      const previous = groups.at(-1);
      if (!previous || previous.color !== color || previous.number !== number) {
        groups.push({
          positions: [
            positions[index],
            positions[index + 1],
          ],
          color,
          number,
        });
      } else {
        previous.positions.push(positions[index + 1]);
      }
    }
    return groups;
  }, [course.points, positions, result, segmentation]);
  let selectedVisualColor: string | null = null;
  if (result) {
    const selectedDistance = selected.distance_m;
    const selectedResultPoint = result.recommended_points.reduce(
      (closest, point) => (
        Math.abs(point.distance_m - selectedDistance)
        < Math.abs(closest.distance_m - selectedDistance)
          ? point
          : closest
      ),
      result.recommended_points[0],
    );
    selectedVisualColor = categoryForGrade(selectedResultPoint.gradient_pct).color;
  } else if (segmentation) {
    const selectedSegmentId = segmentation.point_segment_ids[selectedPointIndex];
    const selectedSegment = segmentAtPoint(segmentation, selectedSegmentId);
    selectedVisualColor = selectedSegment
      ? segmentVisual(segmentation, selectedSegment).color
      : null;
  }

  const chooseMapPoint = (event: LeafletMouseEvent) => {
    onSelectPoint(nearestGeographicPoint(
      course.points,
      event.latlng.lat,
      event.latlng.lng,
    ));
  };

  return (
    <MapContainer
      center={[first.lat, first.lon]}
      zoom={13}
      className="course-map"
      zoomControl={false}
      aria-label={`Map of ${course.name}`}
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <FitCourse positions={positions} hasRightPanel={hasRightPanel} />
      <Polyline
        positions={positions}
        pathOptions={{ color: "#172a24", opacity: 0.72, weight: 9 }}
        interactive={false}
      />
      {routeGroups.map((group, index) => (
        <Polyline
          key={`${group.number}-${group.color}-${index}`}
          positions={group.positions}
          pathOptions={{ color: group.color, opacity: 1, weight: 5 }}
          eventHandlers={{ click: chooseMapPoint }}
        />
      ))}
      <CircleMarker
        center={[first.lat, first.lon]}
        radius={7}
        pathOptions={{ color: "#ffffff", fillColor: "#172a24", fillOpacity: 1, weight: 3 }}
      >
        <Tooltip permanent direction="bottom" className="course-map-label">
          Start
        </Tooltip>
      </CircleMarker>
      {!course.is_loop && (
        <CircleMarker
          center={[last.lat, last.lon]}
          radius={7}
          pathOptions={{ color: "#ffffff", fillColor: "#172a24", fillOpacity: 1, weight: 3 }}
        >
          <Tooltip permanent direction="top" className="course-map-label">
            Finish
          </Tooltip>
        </CircleMarker>
      )}
      <CircleMarker
        center={[selected.lat, selected.lon]}
        radius={10}
        pathOptions={{ color: "#ffffff", fillColor: selectedVisualColor ?? "#d9481f", fillOpacity: 1, weight: 4 }}
      >
        <Tooltip direction="top" className="course-map-label" permanent>
          {(selected.distance_m / 1000).toFixed(1)} km · {Math.round(selected.elevation_m)} m
        </Tooltip>
      </CircleMarker>
    </MapContainer>
  );
}
