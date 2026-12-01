import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';
import { ELEVATION_SHAPE, INITIAL_RIDER, POWER_SHAPE, type DemoPlan } from './demo';

type IconName = 'route' | 'rider' | 'plan' | 'arrow' | 'chevron' | 'close' | 'download' | 'tune' | 'layers' | 'check' | 'plus' | 'minus' | 'compass' | 'mountain' | 'sun' | 'info';

const icons: Record<IconName, string> = {
  route: 'M6 17a3 3 0 1 1 0-6h12a3 3 0 0 0 0-6H9M9 5l3-3M9 5l3 3M6 17h9m0 0-3-3m3 3-3 3',
  rider: 'M16 5a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 22v-3a8 8 0 0 1 16 0v3',
  plan: 'M4 20V4m0 16h17M8 16l4-7 4 4 5-9',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  chevron: 'm9 5 7 7-7 7',
  close: 'm6 6 12 12M6 18 18 6',
  download: 'M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4',
  tune: 'M4 7h16M4 17h16M8 3v8m8 2v8',
  layers: 'm12 3 10 5-10 5L2 8l10-5ZM2 12l10 5 10-5M2 16l10 5 10-5',
  check: 'm5 12 5 5L20 6',
  plus: 'M12 5v14M5 12h14',
  minus: 'M5 12h14',
  compass: 'm16 8-3 5-5 3 3-5 5-3ZM22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0Z',
  mountain: 'm2 20 7-14 5 9 3-5 5 10H2Zm4-8 3 2 3-2',
  sun: 'M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2',
  info: 'M12 11v6m0-10v.1M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0Z',
};

export function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.45" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={icons[name]} /></svg>;
}

export function Brand({ compact = false }: { compact?: boolean }) {
  return <span className={`brand ${compact ? 'brand-compact' : ''}`}><span className="brand-symbol" aria-hidden="true">p/</span>{!compact && <span>pace yourself<span className="brand-period">.</span></span>}</span>;
}

function keyboardSelect(event: KeyboardEvent<SVGGElement>, action: () => void) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault();
    action();
  }
}

const ROUTE = 'M255 325C208 301 206 270 241 236C269 208 242 181 260 155C291 111 345 94 385 110C420 123 423 82 462 103C499 122 484 154 518 165C550 176 522 215 551 240C581 267 589 293 555 315C525 335 486 341 461 365C426 399 384 362 337 379C292 395 286 340 255 325Z';
const CLIMB = 'M260 155C291 111 345 94 385 110C420 123 423 82 462 103C499 122 484 154 518 165';
const DESCENT = 'M518 165C550 176 522 215 551 240C581 267 589 293 555 315';

export function CourseMap({ plan, selected, onSelect, immersive = false }: {
  plan: DemoPlan;
  selected: number;
  onSelect: (index: number) => void;
  immersive?: boolean;
}) {
  const [zoom, setZoom] = useState(1);
  const [aspect, setAspect] = useState(1.6);
  const frame = useRef<HTMLDivElement>(null);
  const mapId = useId().replaceAll(':', '');
  const moment = plan.moments[selected];
  useEffect(() => {
    const node = frame.current;
    if (!node) return;
    const observer = new ResizeObserver(entries => {
      const { width, height } = entries[0].contentRect;
      if (width > 0 && height > 0) setAspect(width / height);
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  const viewWidth = Math.max(700, 450 * aspect);
  const viewHeight = viewWidth / aspect;
  return <div ref={frame} className={`course-map ${immersive ? 'map-immersive' : ''}`} data-testid="course-map">
    <svg viewBox={`${400 - viewWidth / 2} ${265 - viewHeight / 2} ${viewWidth} ${viewHeight}`} role="group" aria-label="Original schematic course map. Choose a numbered section to update the riding advice and pacing profile.">
      <defs>
        <pattern id={`${mapId}-grain`} width="6" height="6" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".4" fill="#79866f" opacity=".14" /></pattern>
        <radialGradient id={`${mapId}-hill`}><stop stopColor="#cbd6bb" stopOpacity=".8" /><stop offset="1" stopColor="#dce4d0" stopOpacity="0" /></radialGradient>
      </defs>
      <rect x="-1000" y="-1000" width="2800" height="2500" fill="#e7ebdf" />
      <g transform={`translate(400 250) scale(${zoom}) translate(-400 -250)`}>
        <path d="M-20 180Q120 97 231 168T439 136T657 100T820 173V364Q661 301 540 353T289 303T-20 360Z" fill="#dbe4d0" />
        <ellipse cx="451" cy="166" rx="286" ry="157" fill={`url(#${mapId}-hill)`} />
        <path d="M635-20C578 57 681 78 621 154S645 263 604 345S681 451 636 520" fill="none" stroke="#bfd3d4" strokeWidth="19" opacity=".7" />
        <path d="M635-20C578 57 681 78 621 154S645 263 604 345S681 451 636 520" fill="none" stroke="#d4e2df" strokeWidth="9" />
        <g fill="none" stroke="#9eaf93" strokeWidth=".7" opacity=".5">
          {Array.from({ length: 14 }, (_, index) => <path key={`upper-${index}`} d={`M-60 ${index * 17 - 28}C90 ${index * 14 + 98} 165 ${index * 17 - 81} 303 ${index * 15 + 25}S521 ${index * 16 - 49} 626 ${index * 18 + 14}S751 ${index * 16 + 62} 859 ${index * 18 - 20}`} />)}
          {Array.from({ length: 10 }, (_, index) => <path key={`lower-${index}`} d={`M-40 ${index * 17 + 273}C93 ${index * 15 + 219} 145 ${index * 17 + 387} 289 ${index * 16 + 322}S491 ${index * 18 + 258} 591 ${index * 17 + 345}S730 ${index * 16 + 261} 840 ${index * 17 + 329}`} />)}
        </g>
        <g fill="none" strokeLinecap="round">
          <path d="M-40 341C99 332 163 217 287 261S439 481 557 425S706 295 840 323M135-25C185 60 132 151 188 214S308 282 278 354S302 473 321 540" stroke="#fdfcf4" strokeWidth="8" />
          <path d="M-40 341C99 332 163 217 287 261S439 481 557 425S706 295 840 323M135-25C185 60 132 151 188 214S308 282 278 354S302 473 321 540" stroke="#c6cebc" strokeWidth="1" />
          <path d="M0 94 192 147 335 53M696 0 701 129 800 210M0 429 170 392 213 500" stroke="#f5f6ed" strokeWidth="3" />
          <path d={ROUTE} stroke="#fffdf3" strokeWidth="10" />
          <path d={ROUTE} stroke="#5e7d52" strokeWidth="4.3" />
          <path d={CLIMB} stroke="#b95d3b" strokeWidth="4.3" />
          <path d={DESCENT} stroke="#477c8d" strokeWidth="4.3" />
          <path d={selected === 0 ? CLIMB : selected === 1 ? DESCENT : 'M555 315C525 335 486 341 461 365C426 399 384 362 337 379'} stroke={moment.color} strokeWidth="7.5" />
        </g>
        <g className="cartography-labels" fill="#667a60" fontSize="10" letterSpacing="3">
          <text x="390" y="214" transform="rotate(-12 390 214)" textAnchor="middle">RIDGEWAY</text>
          <text x="424" y="323" transform="rotate(-13 424 323)" textAnchor="middle">LOWER VALLEY</text>
          <text x="124" y="320" transform="rotate(-33 124 320)" fontSize="7" letterSpacing="1.6">VALLEY ROAD</text>
          <text x="669" y="274" transform="rotate(73 669 274)" fontSize="8" fill="#7b999c">RIVER ALDER</text>
          <path d="m385 54 7-12 8 12m-11-6 3 2 3-2" stroke="#667a60" strokeWidth="1" fill="none" />
          <text x="406" y="51" fontSize="7" letterSpacing="1">RIDGE SUMMIT</text>
        </g>
        <g className="route-direction" fill="none" stroke="#fffdf3" strokeWidth="1.7" strokeLinecap="round"><path d="m349 104 5 5-6 3M566 274l3 7-7-1M394 379l-6-3 6-4" /></g>
        <g transform="translate(255 325)"><circle r="10" fill="#fdfcf2" stroke="#496047" strokeWidth="2" /><circle r="3" fill="#496047" /><text x="-14" y="25" fill="#43583e" fontSize="8" fontWeight="600" letterSpacing="1">START / FINISH</text></g>
        {plan.moments.map((item, index) => <g
          key={item.id} transform={`translate(${item.mapX} ${item.mapY})`}
          className={`map-pin ${selected === index ? 'is-selected' : ''}`}
          role="button" tabIndex={0} aria-pressed={selected === index}
          aria-label={`Map section ${item.number}: ${item.name}, ${item.power} watts`}
          onClick={() => onSelect(index)} onKeyDown={event => keyboardSelect(event, () => onSelect(index))}
          data-testid={`map-section-${item.number}`}
        >
          <title>{item.number}. {item.name} · {item.power} W</title>
          <circle className="pin-hit" r="23" fill="transparent" />
          <circle className="pin-ring" r="18" fill="#fffdf3" stroke={item.color} strokeWidth={selected === index ? 2 : 1} />
          <circle r={selected === index ? 13 : 11} fill={item.color} />
          <text y=".5" fill="#fff" textAnchor="middle" dominantBaseline="central" fontSize="11" fontWeight="700">{item.number}</text>
        </g>)}
      </g>
      <rect x="-1000" y="-1000" width="2800" height="2500" fill={`url(#${mapId}-grain)`} pointerEvents="none" />
    </svg>
    <span className="map-schematic">Schematic map <span>· fictional route</span></span>
    <div className="map-tools" aria-label="Schematic map controls">
      <button aria-label="Zoom in on schematic map" disabled={zoom >= 1.5} onClick={() => setZoom(value => Math.min(1.5, value + .25))}><Icon name="plus" size={17} /></button>
      <button aria-label="Zoom out on schematic map" disabled={zoom <= 1} onClick={() => setZoom(value => Math.max(1, value - .25))}><Icon name="minus" size={17} /></button>
      <button aria-label="Recenter schematic map" onClick={() => setZoom(1)}><Icon name="compass" size={18} /></button>
    </div>
    <div className="map-scale"><span>Route illustration</span><i /></div>
  </div>;
}

export function TerrainLegend() {
  return <div className="terrain-legend"><span><i className="climb-dot" />Climb</span><span><i className="descent-dot" />Descent</span><span><i className="rhythm-dot" />Steady terrain</span></div>;
}

export function PacingProfile({ plan, selected, onSelect, compact = false }: {
  plan: DemoPlan; selected: number; onSelect: (index: number) => void; compact?: boolean;
}) {
  const width = 900;
  const x = (fraction: number) => 50 + fraction * (width - 72);
  const scale = plan.rider.cp / INITIAL_RIDER.cp;
  const maxPower = 400 * scale;
  const powerY = (power: number) => 126 - (power / maxPower) * 92;
  const selectedMoment = plan.moments[selected];
  const elevationLine = ELEVATION_SHAPE.map((height, index) => `${index ? 'L' : 'M'}${x(index / (ELEVATION_SHAPE.length - 1))},${221 - height * 59}`).join(' ');
  const powerPath = POWER_SHAPE.map((point, index) => index
    ? `H${x(point.fraction)}V${powerY(point.power * scale)}`
    : `M${x(point.fraction)},${powerY(point.power * scale)}`).join(' ');
  return <section className={`pacing-profile ${compact ? 'profile-compact' : ''}`}>
    <header className="profile-header"><div><p className="eyebrow">The effort, explained</p><h3>Ride the terrain. Not the average.</h3></div><div className="profile-legend"><span><i />Target power</span><span><i className="dashed" />CP {plan.rider.cp} W</span><span><i className="elevation-key" />Elevation</span></div></header>
    <div className="profile-scroll" tabIndex={0} role="region" aria-label="Interactive pacing and elevation timeline. Use the numbered section markers; scroll horizontally on a small screen.">
      <svg viewBox={`0 0 ${width} 245`} role="group" aria-label="Illustrative target power relative to critical power, with a separate course elevation profile" data-testid="pacing-profile">
        <g className="profile-grid" fill="none" stroke="currentColor" strokeWidth=".6">{[48, 86, 126].map(y => <path key={y} d={`M50 ${y}H878`} />)}</g>
        <rect x={x(selectedMoment.start / plan.course.distance)} y="28" width={x(selectedMoment.end / plan.course.distance) - x(selectedMoment.start / plan.course.distance)} height="194" fill={selectedMoment.color} opacity=".08" data-testid="profile-highlight" />
        <path d={powerPath} fill="none" stroke="#376343" strokeWidth="2.8" strokeLinejoin="round" />
        <path d={`M50 ${powerY(plan.rider.cp)}H878`} stroke="#b7654d" strokeDasharray="4 5" strokeWidth="1.1" />
        <g className="axis-label" fill="currentColor" fontSize="9">
          <text x="0" y="21">POWER / W</text><text x="7" y={powerY(345 * scale) + 3}>{Math.round(345 * scale)}</text><text x="7" y={powerY(250 * scale) + 3}>{Math.round(250 * scale)}</text>
          <text x="0" y="169">ELEVATION</text><text x="0" y="181">SCHEMATIC</text>
        </g>
        {plan.moments.map((moment, index) => {
          const middle = x((moment.start + moment.end) / 2 / plan.course.distance);
          return <g key={moment.id}>
            <path d={`M${middle} 29V222`} stroke={moment.color} strokeDasharray="2 5" opacity={selected === index ? .8 : .23} pointerEvents="none" />
            <circle cx={middle} cy={powerY(moment.power)} r={selected === index ? 4 : 2} fill="#fcfbf5" stroke={moment.color} strokeWidth="2" pointerEvents="none" />
            <g role="button" tabIndex={0} className={`profile-pin ${selected === index ? 'is-selected' : ''}`}
              aria-label={`Timeline section ${moment.number}: ${moment.name}, ${moment.power} watts`} aria-pressed={selected === index}
              onClick={() => onSelect(index)} onKeyDown={event => keyboardSelect(event, () => onSelect(index))}
              data-testid={`profile-section-${moment.number}`}>
              <rect x={middle - 22} y="0" width="44" height="45" fill="transparent" />
              <circle cx={middle} cy="15" r={selected === index ? 12 : 9} fill={moment.color} />
              <text x={middle} y="15.5" textAnchor="middle" dominantBaseline="central" fill="#fff" fontSize="10" fontWeight="600">{moment.number}</text>
            </g>
          </g>;
        })}
        <path d={`${elevationLine}L878 222H50Z`} fill="#c6d1bc" opacity=".55" />
        <path d={elevationLine} fill="none" stroke="#90a480" strokeWidth="1.1" />
        <path d="M50 222H878" stroke="#cbd4c3" strokeWidth=".8" />
        <g className="axis-label" fill="currentColor" fontSize="9">{[0, .25, .5, .75, 1].map(fraction => <text key={fraction} x={x(fraction)} y="239" textAnchor={fraction === 0 ? 'start' : fraction === 1 ? 'end' : 'middle'}>{(plan.course.distance * fraction).toFixed(fraction > 0 && fraction < 1 ? 1 : 0)}{fraction === 1 ? ' km' : ''}</text>)}</g>
      </svg>
    </div>
    <p className="profile-caption"><span className="selected-line" style={{ backgroundColor: selectedMoment.color }} />Selected: {selectedMoment.number}. {selectedMoment.name} · {selectedMoment.start.toFixed(1)}–{selectedMoment.end.toFixed(1)} km <span className="profile-scroll-hint">Scroll to explore →</span></p>
  </section>;
}

export function MiniProfile({ variant = 0 }: { variant?: number }) {
  const shapes = [
    'M0 28 12 27 24 13 32 7 42 23 54 26 65 18 73 4 83 21 94 25 110 26',
    'M0 28 15 27 32 23 45 14 57 18 70 12 83 22 96 24 110 26',
    'M0 28 14 22 26 16 37 10 50 6 60 2 71 8 82 19 95 26 110 27',
  ];
  return <svg className="mini-profile" viewBox="0 0 110 33" aria-hidden="true"><path d={`${shapes[variant]}V33H0Z`} fill="currentColor" opacity=".13" /><path d={shapes[variant]} fill="none" stroke="currentColor" strokeWidth="1.4" /></svg>;
}
