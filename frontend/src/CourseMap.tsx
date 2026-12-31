import { useEffect, useMemo } from "react";
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap } from "react-leaflet";
import type { LeafletMouseEvent, LatLngBoundsExpression, LatLngExpression } from "leaflet";
import type { StarterCourseDetail } from "./domain";
import { nearestGeographicPoint } from "./domain";

interface CourseMapProps {
  course: StarterCourseDetail;
  selectedPointIndex: number;
  onSelectPoint: (index: number) => void;
}

function FitCourse({ positions }: { positions: LatLngExpression[] }) {
  const map = useMap();
  useEffect(() => {
    const bounds = positions as LatLngBoundsExpression;
    const fit = () => {
      const compact = map.getSize().x < 720;
      map.fitBounds(bounds, {
        animate: false,
        paddingTopLeft: compact ? [28, 228] : [420, 40],
        paddingBottomRight: compact ? [28, 28] : [40, 40],
      });
    };
    fit();
    map.on("resize", fit);
    return () => {
      map.off("resize", fit);
    };
  }, [map, positions]);
  return null;
}

export function CourseMap({
  course,
  selectedPointIndex,
  onSelectPoint,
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
      <FitCourse positions={positions} />
      <Polyline
        positions={positions}
        pathOptions={{ color: "#172a24", opacity: 0.72, weight: 9 }}
        interactive={false}
      />
      <Polyline
        positions={positions}
        pathOptions={{ color: "#d9481f", opacity: 1, weight: 5 }}
        eventHandlers={{ click: chooseMapPoint }}
      />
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
        pathOptions={{ color: "#ffffff", fillColor: "#d9481f", fillOpacity: 1, weight: 4 }}
      >
        <Tooltip direction="top" className="course-map-label" permanent>
          {(selected.distance_m / 1000).toFixed(1)} km · {Math.round(selected.elevation_m)} m
        </Tooltip>
      </CircleMarker>
    </MapContainer>
  );
}
