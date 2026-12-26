import { useEffect, useMemo, useState } from 'react';
import L from 'leaflet';
import {
  CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap,
} from 'react-leaflet';
import type { LatLngExpression } from 'leaflet';
import type { CourseInsight, CoursePoint, StarterCourseDetail } from './domain';
import { Icon } from './graphics';

const GRADE_COLORS = {
  steep: '#bb5437',
  climb: '#d28a46',
  descent: '#477c8d',
  flat: '#5e7d52',
};

function gradeColor(grade: number): string {
  if (grade > 6) return GRADE_COLORS.steep;
  if (grade > 2) return GRADE_COLORS.climb;
  if (grade < -2) return GRADE_COLORS.descent;
  return GRADE_COLORS.flat;
}

function pointsToLatLng(points: CoursePoint[]): LatLngExpression[] {
  return points.map(point => [point.lat, point.lon]);
}

function groupedRouteSegments(points: CoursePoint[]) {
  const groups: { color: string; positions: LatLngExpression[] }[] = [];
  for (let index = 1; index < points.length; index += 1) {
    const color = gradeColor(points[index].gradient_pct);
    const position: LatLngExpression = [points[index].lat, points[index].lon];
    const previous: LatLngExpression = [points[index - 1].lat, points[index - 1].lon];
    const current = groups.at(-1);
    if (current?.color === color) {
      current.positions.push(position);
    } else {
      groups.push({ color, positions: [previous, position] });
    }
  }
  return groups;
}

function FitCourse({ course }: { course: StarterCourseDetail }) {
  const map = useMap();
  useEffect(() => {
    const bounds = L.latLngBounds(
      course.points.map(point => [point.lat, point.lon]),
    );
    const update = () => {
      map.invalidateSize();
      map.fitBounds(bounds, { padding: [42, 42], animate: false, maxZoom: 16 });
    };
    const frame = window.requestAnimationFrame(update);
    const resize = window.setTimeout(update, 250);
    window.addEventListener('resize', update);
    return () => {
      window.cancelAnimationFrame(frame);
      window.clearTimeout(resize);
      window.removeEventListener('resize', update);
    };
  }, [course.slug, course.points, map]);
  return null;
}

function InteractionGuard({ exploring }: { exploring: boolean }) {
  const map = useMap();
  useEffect(() => {
    if (exploring) {
      map.scrollWheelZoom.enable();
      map.dragging.enable();
      map.doubleClickZoom.enable();
      map.touchZoom.enable();
      map.keyboard.enable();
    } else {
      map.scrollWheelZoom.disable();
      map.dragging.disable();
      map.doubleClickZoom.disable();
      map.touchZoom.disable();
      map.keyboard.disable();
    }
  }, [exploring, map]);
  return null;
}

export function GeographicCourseMap({
  course, insights, selected, staleResult,
}: {
  course: StarterCourseDetail;
  insights: CourseInsight[];
  selected: number;
  staleResult?: boolean;
}) {
  const [tilesUnavailable, setTilesUnavailable] = useState(false);
  const [exploring, setExploring] = useState(false);
  useEffect(() => {
    if (!exploring) return;
    const stopExploring = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setExploring(false);
    };
    window.addEventListener('keydown', stopExploring);
    return () => window.removeEventListener('keydown', stopExploring);
  }, [exploring]);
  const routeSegments = useMemo(() => groupedRouteSegments(course.points), [course.points]);
  const center = useMemo<[number, number]>(() => {
    const lat = course.points.reduce((sum, point) => sum + point.lat, 0) / course.points.length;
    const lon = course.points.reduce((sum, point) => sum + point.lon, 0) / course.points.length;
    return [lat, lon];
  }, [course.points]);
  const selectedInsight = insights[selected];
  const selectedIntervals = selectedInsight?.intervals?.length
    ? selectedInsight.intervals.map(interval =>
        pointsToLatLng(course.points.slice(interval.startIndex, interval.endIndex + 1))
      )
    : selectedInsight?.endPointIndex === undefined
      ? []
      : [pointsToLatLng(course.points.slice(
          selectedInsight.pointIndex,
          selectedInsight.endPointIndex + 1,
        ))];

  return <div
    className={`geographic-course-map ${exploring ? 'is-exploring' : 'is-scroll-safe'}`}
    data-testid="geographic-course-map"
    role="group"
    aria-label={`Muted OpenStreetMap basemap and actual ${course.name} route geometry.${insights.length ? ' Use the effort-level cards for keyboard selection.' : ' Run an optimization to create selectable effort levels.'}`}
  >
    <MapContainer
      center={center}
      zoom={13}
      scrollWheelZoom={false}
      dragging={false}
      doubleClickZoom={false}
      touchZoom={false}
      keyboard={false}
      zoomControl
      fadeAnimation={false}
      zoomAnimation={false}
      className="leaflet-course-map"
    >
      <FitCourse course={course} />
      <InteractionGuard exploring={exploring} />
      <TileLayer
        url="https://tile.openstreetmap.de/{z}/{x}/{y}.png"
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        maxZoom={19}
        eventHandlers={{
          loading: () => setTilesUnavailable(false),
          tileerror: () => setTilesUnavailable(true),
        }}
      />
      <Polyline
        positions={pointsToLatLng(course.points)}
        pathOptions={{ color: '#fffdf7', weight: 9, opacity: 0.95 }}
      />
      {routeSegments.map((segment, index) => <Polyline
        key={`${course.slug}-${segment.color}-${index}`}
        positions={segment.positions}
        pathOptions={{ color: segment.color, weight: 5, opacity: 0.94 }}
      />)}
      {selectedIntervals.map((selectedInterval, index) => selectedInterval.length > 1 && <Polyline
        key={`${selectedInsight?.id ?? 'selected'}-${index}`}
        positions={selectedInterval}
        pathOptions={{
          className: 'selected-effort-route',
          color: selectedInsight?.color ?? '#b95d3b',
          weight: 10,
          opacity: 0.9,
        }}
      />)}
      <CircleMarker
        center={[course.points[0].lat, course.points[0].lon]}
        radius={8}
        pathOptions={{ color: '#334f38', fillColor: '#fffef8', fillOpacity: 1, weight: 3 }}
      ><Tooltip direction="bottom" permanent>Start</Tooltip></CircleMarker>
      {!course.is_loop && <CircleMarker
        center={[course.points.at(-1)!.lat, course.points.at(-1)!.lon]}
        radius={8}
        pathOptions={{ color: '#334f38', fillColor: '#fffef8', fillOpacity: 1, weight: 3 }}
      ><Tooltip direction="top" permanent>Finish</Tooltip></CircleMarker>}
    </MapContainer>
    <button
      className={`map-explore-toggle ${exploring ? 'active' : ''}`}
      onClick={() => setExploring(value => !value)}
      aria-pressed={exploring}
    >
      <Icon name={exploring ? 'check' : 'compass'} size={15} />
      {exploring ? 'Done exploring' : 'Explore map'}
      <small>{exploring ? 'Esc or page scroll resumes' : 'Page scroll stays enabled'}</small>
    </button>
    {tilesUnavailable && <div className="map-tile-warning" role="status">
      Basemap tiles are unavailable. The actual route, elevation, and selected sections
      remain available.
    </div>}
    {staleResult && <div className="map-course-status" role="status">
      Map updated to the newly selected course. Existing pacing results are for the
      previous course and remain stale until re-optimized.
    </div>}
    <div className="real-map-overlay"><span><Icon name="route" size={14} />{course.is_loop ? 'Loop route' : 'Point-to-point'}</span><span>{course.point_count.toLocaleString()} processed points</span></div>
    <div className="real-map-legend"><span><i className="climb-dot" />Positive grade</span><span><i className="rhythm-dot" />Near-flat</span><span><i className="descent-dot" />Negative grade</span></div>
  </div>;
}
