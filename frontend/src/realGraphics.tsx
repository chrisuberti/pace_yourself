import { useId, useMemo } from 'react';
import type { CourseInsight, CoursePoint, StarterCourseDetail } from './domain';
import type { RacePlanResult } from './domain';
import { Icon } from './graphics';

function gradeColor(grade: number): string {
  if (grade > 6) return '#bb5437';
  if (grade > 2) return '#d28a46';
  if (grade < -2) return '#477c8d';
  return '#5e7d52';
}

function projectCourse(points: CoursePoint[]) {
  const width = 1000;
  const height = 560;
  const padding = 70;
  const meanLat = points.reduce((sum, point) => sum + point.lat, 0) / points.length;
  const longitudeScale = Math.cos(meanLat * Math.PI / 180);
  const xs = points.map(point => point.lon * longitudeScale);
  const ys = points.map(point => -point.lat);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const rangeX = Math.max(maxX - minX, 0.00001);
  const rangeY = Math.max(maxY - minY, 0.00001);
  const scale = Math.min((width - padding * 2) / rangeX, (height - padding * 2) / rangeY);
  const offsetX = (width - rangeX * scale) / 2;
  const offsetY = (height - rangeY * scale) / 2;
  return points.map((_, index) => ({
    x: offsetX + (xs[index] - minX) * scale,
    y: offsetY + (ys[index] - minY) * scale,
  }));
}

export function RealCourseMap({ course, insights, selected, onSelect }: {
  course: StarterCourseDetail;
  insights: CourseInsight[];
  selected: number;
  onSelect: (index: number) => void;
}) {
  const id = useId().replaceAll(':', '');
  const projected = useMemo(() => projectCourse(course.points), [course]);
  const selectedInsight = insights[selected];
  const segmentPaths = projected.slice(1).map((point, index) => ({
    d: `M${projected[index].x} ${projected[index].y}L${point.x} ${point.y}`,
    color: gradeColor(course.points[index + 1].gradient_pct),
  }));
  return <div className="real-course-map" data-testid="real-course-map">
    <svg viewBox="0 0 1000 560" preserveAspectRatio="xMidYMid meet" role="group" aria-label={`Actual ${course.name} course geometry. Select a numbered course-context marker.`}>
      <defs><pattern id={`${id}-grid`} width="32" height="32" patternUnits="userSpaceOnUse"><path d="M32 0H0V32" fill="none" stroke="#a8b7a0" strokeWidth=".5" opacity=".35" /></pattern></defs>
      <rect width="1000" height="560" fill="#e8ede1" />
      <rect width="1000" height="560" fill={`url(#${id}-grid)`} />
      <g fill="#dfe7d5" opacity=".7">
        <ellipse cx="810" cy="120" rx="180" ry="90" />
        <ellipse cx="190" cy="430" rx="220" ry="120" />
        <path d="M0 300Q190 230 350 310T720 280T1000 330V560H0Z" />
      </g>
      <g className="real-route" fill="none" strokeLinecap="round">
        {segmentPaths.map((segment, index) => <path key={index} d={segment.d} stroke="#fffef8" strokeWidth="9" />)}
        {segmentPaths.map((segment, index) => <path key={index} d={segment.d} stroke={segment.color} strokeWidth="4" />)}
      </g>
      <g transform={`translate(${projected[0].x} ${projected[0].y})`}><circle r="10" fill="#fffdf3" stroke="#486442" strokeWidth="2" /><text y="1" textAnchor="middle" dominantBaseline="central" fontSize="7" fontWeight="700" fill="#486442">S</text><text x="-14" y="25" fill="#536c4c" fontSize="8" letterSpacing="1">START</text></g>
      {!course.is_loop && <g transform={`translate(${projected.at(-1)!.x} ${projected.at(-1)!.y})`}><circle r="10" fill="#fffdf3" stroke="#486442" strokeWidth="2" /><text y="1" textAnchor="middle" dominantBaseline="central" fontSize="7" fontWeight="700" fill="#486442">F</text></g>}
      {insights.map((insight, index) => {
        const point = projected[insight.pointIndex];
        return <g key={insight.id} className="map-pin" transform={`translate(${point.x} ${point.y})`} role="button" tabIndex={0} aria-pressed={selected === index} aria-label={`${insight.number}. ${insight.label} at ${(course.points[insight.pointIndex].distance_m / 1000).toFixed(1)} kilometers`} onClick={() => onSelect(index)} onKeyDown={event => {
          if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onSelect(index); }
        }} data-testid={`real-map-insight-${insight.id}`}>
          <circle className="pin-ring" r={selected === index ? 19 : 15} fill="#fffef5" stroke={insight.color} strokeWidth={selected === index ? 3 : 1.5} />
          <circle r={selected === index ? 13 : 10} fill={insight.color} />
          <text y=".5" textAnchor="middle" dominantBaseline="central" fontSize="10" fontWeight="700" fill="#fff">{insight.number}</text>
        </g>;
      })}
      {selectedInsight && <circle cx={projected[selectedInsight.pointIndex].x} cy={projected[selectedInsight.pointIndex].y} r="30" fill="none" stroke={selectedInsight.color} opacity=".25" strokeWidth="2" />}
      {selectedInsight?.endPointIndex !== undefined && <path
        d={projected
          .slice(selectedInsight.pointIndex, selectedInsight.endPointIndex + 1)
          .map((point, index) => `${index ? 'L' : 'M'}${point.x} ${point.y}`)
          .join(' ')}
        fill="none" stroke={selectedInsight.color} strokeWidth="8" strokeLinecap="round" opacity=".85"
      />}
    </svg>
    <div className="real-map-overlay"><span><Icon name="route" size={14} />{course.is_loop ? 'Loop route' : 'Point-to-point'}</span><span>{course.point_count.toLocaleString()} processed points</span></div>
    <div className="real-map-legend"><span><i className="climb-dot" />Positive grade</span><span><i className="rhythm-dot" />Near-flat</span><span><i className="descent-dot" />Negative grade</span></div>
  </div>;
}

export function ResultProfile({
  result, selected, insights, onSelect,
}: {
  result: RacePlanResult;
  selected: number;
  insights: CourseInsight[];
  onSelect: (index: number) => void;
}) {
  const width = 980;
  const height = 310;
  const padding = { top: 32, right: 25, bottom: 36, left: 56 };
  const points = result.recommended_points;
  const distance = Math.max(points.at(-1)?.distance_m ?? 1, 1);
  const elevations = points.map(point => point.elevation_m);
  const powers = points.map(point => point.power_w);
  const minElevation = Math.floor(Math.min(...elevations) / 10) * 10;
  const maxElevation = Math.ceil(Math.max(...elevations) / 10) * 10;
  const maxPower = Math.max(...powers, result.rider.critical_power_w) * 1.12;
  const constantPower = result.constant.power_w
    ?? result.constant.average_power_w;
  const x = (distanceM: number) => padding.left + distanceM / distance * (width - padding.left - padding.right);
  const powerY = (power: number) => 145 - power / maxPower * 105;
  const cpY = powerY(result.rider.critical_power_w);
  const constantY = powerY(constantPower);
  const referencesClose = Math.abs(cpY - constantY) < 16;
  const cpLabelY = referencesClose && cpY > constantY
    ? cpY + 14
    : cpY - 6;
  const constantLabelY = referencesClose && cpY > constantY
    ? constantY - 6
    : referencesClose
      ? constantY + 14
      : constantY - 6;
  const elevationY = (elevation: number) => 180
    + (maxElevation - elevation) / Math.max(maxElevation - minElevation, 1) * 88;
  const powerPath = points.map((point, index) =>
    `${index ? 'L' : 'M'}${x(point.distance_m)} ${powerY(point.power_w)}`
  ).join(' ');
  const elevationPath = points.map((point, index) =>
    `${index ? 'L' : 'M'}${x(point.distance_m)} ${elevationY(point.elevation_m)}`
  ).join(' ');
  const selectedInsight = insights[selected];
  return <section className="real-profile result-profile">
    <header><p className="eyebrow">THE REAL PACING PLAN</p><span>{result.recommended_strategy === 'variable' ? 'Terrain-aware recommendation' : 'Constant-power recommendation'}</span></header>
    <div className="profile-scroll" tabIndex={0} role="region" aria-label="Recommended target power and course elevation by distance.">
      <svg viewBox={`0 0 ${width} ${height}`} role="group" aria-label={`${result.course.name} recommended pacing profile`}>
        {[40, 85, 130].map(y => <line key={y} x1={padding.left} x2={width - padding.right} y1={y} y2={y} stroke="#d8dfcf" strokeWidth=".7" />)}
        {selectedInsight?.intervals?.map((interval, index) => <rect
          key={`${selectedInsight.id}-highlight-${index}`}
          className="selected-effort-highlight"
          data-testid="selected-effort-highlight"
          x={x(interval.startM)}
          y="30"
          width={Math.max(2, x(interval.endM) - x(interval.startM))}
          height="220"
          fill={selectedInsight.color}
          opacity=".11"
        />)}
        <path d={powerPath} fill="none" stroke="#315e40" strokeWidth="2.5" strokeLinejoin="round" />
        <path d={`M${padding.left} ${powerY(result.rider.critical_power_w)}H${width - padding.right}`} stroke="#b65d46" strokeWidth="1.2" strokeDasharray="4 5" />
        <path d={`M${padding.left} ${powerY(constantPower)}H${width - padding.right}`} stroke="#4c7893" strokeWidth="1.2" strokeDasharray="2 4" />
        <text
          x={width - padding.right - 3}
          y={cpLabelY}
          textAnchor="end"
          fill="#a7533d"
          fontSize="10"
          fontWeight="600"
        >CP {result.rider.critical_power_w.toFixed(0)} W</text>
        <text
          x={width - padding.right - 3}
          y={constantLabelY}
          textAnchor="end"
          fill="#3f6f8b"
          fontSize="10"
          fontWeight="600"
        >Constant {constantPower.toFixed(0)} W</text>
        <path d={`${elevationPath}L${width - padding.right} 270H${padding.left}Z`} fill="#c4d0b9" opacity=".55" />
        <path d={elevationPath} fill="none" stroke="#8ca07d" strokeWidth="1.4" />
        {insights.map((insight, index) => {
          const interval = insight.intervals?.[0];
          if (!interval) return null;
          const center = (interval.startM + interval.endM) / 2;
          return <g key={insight.id} className="profile-pin" role="button" tabIndex={0} aria-pressed={selected === index} onClick={() => onSelect(index)} onKeyDown={event => {
            if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onSelect(index); }
          }}>
            <line x1={x(center)} x2={x(center)} y1="25" y2={height - padding.bottom} stroke={insight.color} strokeDasharray="2 5" opacity={selected === index ? .8 : .25} />
            <circle cx={x(center)} cy="17" r={selected === index ? 12 : 9} fill={insight.color} />
            <text x={x(center)} y="17.5" textAnchor="middle" dominantBaseline="central" fill="#fff" fontSize="9" fontWeight="700">{insight.number}</text>
          </g>;
        })}
        <g fill="#728566" fontSize="10">
          <text
            x="14"
            y="104"
            transform="rotate(-90 14 104)"
            textAnchor="middle"
          >Power (W)</text>
          <text
            x="14"
            y="230"
            transform="rotate(-90 14 230)"
            textAnchor="middle"
          >Elevation (m)</text>
          {[0, .5, 1].map(fraction => {
            const value = maxPower * fraction;
            return <text key={`power-${fraction}`} x={padding.left - 10} y={powerY(value) + 3} textAnchor="end">{value.toFixed(0)}</text>;
          })}
          {[0, .25, .5, .75, 1].map(fraction => <text key={fraction} x={padding.left + fraction * (width - padding.left - padding.right)} y={height - 5} textAnchor={fraction === 0 ? 'start' : fraction === 1 ? 'end' : 'middle'}>{(distance * fraction / 1000).toFixed(fraction === 0 || fraction === 1 ? 0 : 1)}{fraction === 1 ? ' km' : ''}</text>)}
        </g>
      </svg>
    </div>
    {selectedInsight && <p className="profile-caption"><span className="selected-line" style={{ backgroundColor: selectedInsight.color }} />{selectedInsight.label} · {selectedInsight.explanation}</p>}
  </section>;
}

export function TimeComparisonProfile({ result }: { result: RacePlanResult }) {
  const points = result.time_comparison_points;
  if (points.length < 2) return null;
  const width = 980;
  const height = 235;
  const padding = { top: 34, right: 28, bottom: 37, left: 58 };
  const distance = Math.max(points.at(-1)?.distance_m ?? 1, 1);
  const finalDelta = points.at(-1)!.variable_ahead_s;
  const maxAbs = Math.max(
    5,
    ...points.map(point => Math.abs(point.variable_ahead_s)),
  ) * 1.15;
  const x = (distanceM: number) =>
    padding.left
    + distanceM / distance * (width - padding.left - padding.right);
  const y = (deltaS: number) =>
    padding.top
    + (maxAbs - deltaS) / (2 * maxAbs)
      * (height - padding.top - padding.bottom);
  const zeroY = y(0);
  const line = points.map((point, index) =>
    `${index ? 'L' : 'M'}${x(point.distance_m)} ${y(point.variable_ahead_s)}`
  ).join(' ');
  const area = `${line}L${x(distance)} ${zeroY}L${x(0)} ${zeroY}Z`;
  const finishLabel = Math.abs(finalDelta) < 0.5
    ? 'Effectively tied'
    : `${Math.abs(finalDelta).toFixed(1)} s ${finalDelta > 0 ? 'ahead' : 'behind'}`;
  const constantPower = result.constant.power_w;

  return <section className="real-profile time-comparison-profile">
    <header>
      <div>
        <p className="eyebrow">CONSTANT VS. VARIABLE</p>
      </div>
      <div className="time-comparison-callouts">
        <span>CP <strong>{result.rider.critical_power_w.toFixed(0)} W</strong></span>
        <span>Constant power <strong>{constantPower?.toFixed(0) ?? '—'} W</strong></span>
        <span className={finalDelta >= 0 ? 'finish-ahead' : 'finish-behind'}>
          Variable <strong>{finishLabel}</strong>
        </span>
      </div>
    </header>
    <div className="profile-scroll" tabIndex={0} role="region" aria-label="Variable pacing elapsed-time advantage compared with constant power by distance.">
      <svg viewBox={`0 0 ${width} ${height}`} role="group" aria-label="Variable pacing time ahead or behind constant pacing by course distance" data-testid="time-comparison-profile">
        <defs>
          <clipPath id="variable-ahead-clip"><rect x={padding.left} y={padding.top} width={width - padding.left - padding.right} height={zeroY - padding.top} /></clipPath>
          <clipPath id="variable-behind-clip"><rect x={padding.left} y={zeroY} width={width - padding.left - padding.right} height={height - padding.bottom - zeroY} /></clipPath>
        </defs>
        <path d={area} fill="#4f7f5d" opacity=".2" clipPath="url(#variable-ahead-clip)" />
        <path d={area} fill="#b96549" opacity=".2" clipPath="url(#variable-behind-clip)" />
        {[maxAbs, 0, -maxAbs].map(value => <line
          key={value}
          x1={padding.left}
          x2={width - padding.right}
          y1={y(value)}
          y2={y(value)}
          stroke={value === 0 ? '#87957c' : '#d9e0d0'}
          strokeWidth={value === 0 ? 1.1 : .7}
          strokeDasharray={value === 0 ? '4 4' : undefined}
        />)}
        <path d={line} fill="none" stroke="#315e40" strokeWidth="2.3" />
        <circle cx={x(distance)} cy={y(finalDelta)} r="4" fill="#fffef7" stroke="#315e40" strokeWidth="2.3" />
        <g fill="#748268" fontSize="10">
          <text x="4" y="17">TIME DELTA / SECONDS</text>
          <text x="7" y={y(maxAbs) + 3}>+{maxAbs.toFixed(0)}</text>
          <text x="15" y={zeroY + 3}>0</text>
          <text x="7" y={y(-maxAbs) + 3}>−{maxAbs.toFixed(0)}</text>
          <text x={width - padding.right} y={Math.max(padding.top + 13, y(finalDelta) - 10)} textAnchor="end" fontWeight="600" fill={finalDelta >= 0 ? '#3c6848' : '#9a543b'}>{finishLabel}</text>
          {[0, .25, .5, .75, 1].map(fraction => <text
            key={fraction}
            x={padding.left + fraction * (width - padding.left - padding.right)}
            y={height - 10}
            textAnchor={fraction === 0 ? 'start' : fraction === 1 ? 'end' : 'middle'}
          >{(distance * fraction / 1000).toFixed(fraction === 0 || fraction === 1 ? 0 : 1)}{fraction === 1 ? ' km' : ''}</text>)}
        </g>
      </svg>
    </div>
    <p className="profile-caption">Above zero: variable pacing is ahead. Below zero: constant pacing is ahead.</p>
  </section>;
}

export function ElevationProfile({ course, selected, insights, onSelect }: {
  course: StarterCourseDetail;
  selected: number;
  insights: CourseInsight[];
  onSelect: (index: number) => void;
}) {
  const width = 980;
  const height = 250;
  const padding = { top: 32, right: 25, bottom: 35, left: 56 };
  const distance = course.points.at(-1)!.distance_m / 1000;
  const minElevation = Math.floor(course.elevation_min_m / 10) * 10;
  const maxElevation = Math.ceil(course.elevation_max_m / 10) * 10;
  const range = Math.max(maxElevation - minElevation, 1);
  const x = (point: CoursePoint) => padding.left + point.distance_m / (distance * 1000) * (width - padding.left - padding.right);
  const y = (point: CoursePoint) => padding.top + (maxElevation - point.elevation_m) / range * (height - padding.top - padding.bottom);
  const profile = course.points.map((point, index) => `${index ? 'L' : 'M'}${x(point)} ${y(point)}`).join(' ');
  const selectedInsight = insights[selected];
  return <section className="real-profile">
    <header><div><p className="eyebrow">THE COURSE, BEFORE THE EFFORT</p><h2>Elevation and terrain in context.</h2></div><span>No target power until optimization runs.</span></header>
    <div className="profile-scroll" tabIndex={0} role="region" aria-label={insights.length ? 'Actual course elevation profile with selected result effort intervals.' : 'Actual course elevation profile. Optimize the plan to enable effort-level selection.'}>
      <svg viewBox={`0 0 ${width} ${height}`} role="group" aria-label={`${course.name} actual elevation profile over ${distance.toFixed(1)} kilometers`}>
        {[0, .25, .5, .75, 1].map(fraction => <line key={`h-${fraction}`} x1={padding.left} x2={width - padding.right} y1={padding.top + fraction * (height - padding.top - padding.bottom)} y2={padding.top + fraction * (height - padding.top - padding.bottom)} stroke="#d7dece" strokeWidth=".7" />)}
        <path d={`${profile}L${width - padding.right} ${height - padding.bottom}H${padding.left}Z`} fill="#c9d4bd" opacity=".7" />
        <path d={profile} fill="none" stroke="#77916b" strokeWidth="2.2" />
        {selectedInsight && <line x1={x(course.points[selectedInsight.pointIndex])} x2={x(course.points[selectedInsight.pointIndex])} y1={padding.top - 3} y2={height - padding.bottom} stroke={selectedInsight.color} strokeDasharray="4 5" />}
        {insights.map((insight, index) => {
          const point = course.points[insight.pointIndex];
          return <g key={insight.id} className="profile-pin" role="button" tabIndex={0} aria-pressed={index === selected} aria-label={`${insight.number}. ${insight.label}, ${insight.metric}`} onClick={() => onSelect(index)} onKeyDown={event => {
            if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onSelect(index); }
          }}>
            <circle cx={x(point)} cy={padding.top + 2} r={selected === index ? 12 : 9} fill={insight.color} />
            <text x={x(point)} y={padding.top + 2.5} textAnchor="middle" dominantBaseline="central" fill="#fff" fontSize="9" fontWeight="700">{insight.number}</text>
            <circle cx={x(point)} cy={y(point)} r={selected === index ? 4 : 2.5} fill="#fffef7" stroke={insight.color} strokeWidth="2" />
          </g>;
        })}
        <g fill="#738367" fontSize="10"><text x="5" y="14">ELEVATION / M</text><text x="5" y={padding.top + 3}>{maxElevation}</text><text x="5" y={height - padding.bottom + 3}>{minElevation}</text>{[0, .25, .5, .75, 1].map(fraction => <text key={fraction} x={padding.left + fraction * (width - padding.left - padding.right)} y={height - 10} textAnchor={fraction === 0 ? 'start' : fraction === 1 ? 'end' : 'middle'}>{(distance * fraction).toFixed(fraction === 0 || fraction === 1 ? 0 : 1)}{fraction === 1 ? ' km' : ''}</text>)}</g>
      </svg>
    </div>
    {selectedInsight && <p className="profile-caption"><span className="selected-line" style={{ backgroundColor: selectedInsight.color }} />{selectedInsight.number}. {selectedInsight.label} · {(course.points[selectedInsight.pointIndex].distance_m / 1000).toFixed(1)} km · {selectedInsight.metric}</p>}
  </section>;
}
