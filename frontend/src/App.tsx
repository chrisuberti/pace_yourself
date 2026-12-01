import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';
import {
  COURSES, DIRECTIONS, INITIAL_RIDER, createDemoPlan, demoCsv, formatTime,
  isDirection, setupMatches,
  type Course, type DemoPlan, type Direction, type Drawer, type Rider,
} from './demo';
import { Brand, CourseMap, Icon, MiniProfile, PacingProfile, TerrainLegend } from './graphics';

interface WorkspaceProps {
  plan: DemoPlan;
  selected: number;
  onSelect: (index: number) => void;
  onOpen: (drawer: Drawer) => void;
  onDownload: () => void;
  onRefresh: () => void;
  stale: boolean;
}

function directionFromHash(): Direction {
  const hash = window.location.hash.slice(1);
  return isDirection(hash) ? hash : 'studio';
}

export default function App() {
  const [direction, setDirection] = useState<Direction>(directionFromHash);
  const [course, setCourse] = useState(COURSES[0]);
  const [rider, setRider] = useState<Rider>({ ...INITIAL_RIDER });
  const [plan, setPlan] = useState(() => createDemoPlan(COURSES[0], INITIAL_RIDER));
  const [selected, setSelected] = useState(0);
  const [drawer, setDrawer] = useState<Drawer>(null);
  const [announcement, setAnnouncement] = useState('');
  const stale = !setupMatches(plan, course, rider);

  useEffect(() => {
    const change = () => setDirection(directionFromHash());
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);

  useEffect(() => {
    if (!announcement) return;
    const timeout = window.setTimeout(() => setAnnouncement(''), 5500);
    return () => window.clearTimeout(timeout);
  }, [announcement]);

  function refreshPreview() {
    setPlan(createDemoPlan(course, rider));
    setSelected(0);
    setAnnouncement('Demo preview updated. Targets are illustrative; no physics calculation was run.');
  }

  function download() {
    const url = URL.createObjectURL(new Blob([demoCsv(plan, stale)], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `pace-yourself-DEMO-${plan.course.id}-${stale ? 'stale' : 'current'}.csv`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    setAnnouncement('Demo CSV downloaded. This is synthetic design data, not a real race plan.');
  }

  const props: WorkspaceProps = {
    plan, selected, onSelect: setSelected, onOpen: setDrawer,
    onDownload: download, onRefresh: refreshPreview, stale,
  };

  return <div className={`design-app direction-${direction}`}>
    <a className="skip-link" href="#workspace" onClick={event => {
      event.preventDefault();
      const workspace = document.getElementById('workspace');
      workspace?.focus();
      workspace?.scrollIntoView();
    }}>Skip to design preview</a>
    <DirectionSwitcher direction={direction} onSelect={value => {
      setDirection(value);
      window.history.replaceState(null, '', `#${value}`);
    }} />
    <main><div id="workspace" role="tabpanel" aria-labelledby={`tab-${direction}`} tabIndex={-1}>
      {direction === 'studio' && <Studio {...props} />}
      {direction === 'fieldnotes' && <FieldNotes {...props} />}
      {direction === 'courseroom' && <CourseRoom {...props} />}
    </div></main>
    <footer className="design-footer"><span><span className="live-dot" />Actual React + TypeScript + Vite. No Streamlit embed.</span><button onClick={() => setDrawer('details')}>About this demo <Icon name="info" size={14} /></button></footer>
    {drawer && <PreviewDrawer drawer={drawer} course={course} rider={rider} plan={plan}
      onClose={() => setDrawer(null)}
      onCourse={next => { setCourse(next); setDrawer(null); setAnnouncement('Course setup changed. Your previous demo plan stays visible until you update the preview.'); }}
      onRider={next => { setRider(next); setDrawer(null); setAnnouncement('Rider setup changed. Your previous demo plan stays visible until you update the preview.'); }}
    />}
    <div className={`announcement ${announcement ? 'visible' : ''}`} role="status" aria-live="polite">
      {announcement && <><Icon name="check" size={17} /><span>{announcement}</span></>}
    </div>
  </div>;
}

function DirectionSwitcher({ direction, onSelect }: { direction: Direction; onSelect: (direction: Direction) => void }) {
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  function move(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    let next: number | undefined;
    if (event.key === 'ArrowRight') next = (index + 1) % DIRECTIONS.length;
    if (event.key === 'ArrowLeft') next = (index + DIRECTIONS.length - 1) % DIRECTIONS.length;
    if (event.key === 'Home') next = 0;
    if (event.key === 'End') next = DIRECTIONS.length - 1;
    if (next === undefined) return;
    event.preventDefault();
    onSelect(DIRECTIONS[next].id);
    buttons.current[next]?.focus();
  }
  return <header className="design-switcher">
    <div className="design-label"><span className="design-swatch"><i /><i /><i /></span><span>THE NEXT PACE<span>Three working frontend directions</span></span></div>
    <nav role="tablist" aria-label="React layout examples">
      {DIRECTIONS.map((item, index) => <button key={item.id} id={`tab-${item.id}`} role="tab"
        ref={node => { buttons.current[index] = node; }}
        aria-selected={direction === item.id} aria-controls="workspace" tabIndex={direction === item.id ? 0 : -1}
        onKeyDown={event => move(event, index)} onClick={() => onSelect(item.id)}
        data-testid={`direction-${item.id}`}>
        <span className="direction-number">{item.number}</span><span>{item.name}</span>
      </button>)}
    </nav>
    <span className="prototype-label"><span className="live-dot" />Interactive design preview</span>
  </header>;
}

function TopNav({ onOpen, minimal = false }: Pick<WorkspaceProps, 'onOpen'> & { minimal?: boolean }) {
  return <header className={`top-nav ${minimal ? 'nav-minimal' : ''}`}>
    <Brand />
    <nav aria-label="Preview workspace"><button onClick={() => onOpen('course')}>Your course</button><button onClick={() => onOpen('rider')}>Your rider</button><span aria-current="page">Your plan</span></nav>
    <button className="rider-chip" onClick={() => onOpen('rider')}><span className="avatar">DR</span><span>Demo rider</span><Icon name="chevron" size={12} /></button>
  </header>;
}

function PlanStatus({ stale, onRefresh }: Pick<WorkspaceProps, 'stale' | 'onRefresh'>) {
  return <div className={`plan-status ${stale ? 'status-stale' : ''}`} role="status">
    <span><span className="live-dot" />{stale ? 'Setup changed. Showing your previous demo plan.' : 'Demo plan · fictional course and illustrative figures'}</span>
    {stale && <button onClick={onRefresh}>Update preview <Icon name="arrow" size={13} /></button>}
  </div>;
}

function Outcome({ plan, vertical = false }: { plan: DemoPlan; vertical?: boolean }) {
  const delta = plan.course.constantSeconds - plan.course.variableSeconds;
  return <div className={`outcome ${vertical ? 'outcome-vertical' : ''}`}>
    <div><p className="quiet-label">Illustrative finish</p><strong className="finish-time">{formatTime(plan.course.variableSeconds)}</strong></div>
    <div className="outcome-saving"><strong>{delta}<small> sec</small></strong><p>vs. {formatTime(plan.course.constantSeconds)}<br />at constant power</p></div>
  </div>;
}

function MomentCards({ plan, selected, onSelect, compact = false }: Pick<WorkspaceProps, 'plan' | 'selected' | 'onSelect'> & { compact?: boolean }) {
  return <div className={`moment-cards ${compact ? 'moment-cards-compact' : ''}`} aria-label="Select a riding decision">
    {plan.moments.map((moment, index) => <button key={moment.id} onClick={() => onSelect(index)}
      className={`moment-card ${selected === index ? 'is-selected' : ''}`}
      style={{ borderColor: selected === index ? moment.color : undefined }}
      aria-pressed={selected === index} data-testid={`moment-card-${moment.number}`}>
      <span className="moment-card-heading"><span className="moment-number" style={{ backgroundColor: moment.color }}>{moment.number}</span><span>{moment.name}</span>{compact && <Icon name="chevron" size={13} />}</span>
      <strong>{moment.power}<small> W</small></strong>
      <span className="moment-card-distance">{moment.start.toFixed(1)}–{moment.end.toFixed(1)} km</span>
      {!compact && <p>{moment.instruction}</p>}
    </button>)}
  </div>;
}

function CoachingPanel({ plan, selected, onOpen, onDownload }: Pick<WorkspaceProps, 'plan' | 'selected' | 'onOpen' | 'onDownload'>) {
  const moment = plan.moments[selected];
  const delta = moment.power - plan.rider.cp;
  return <aside className="coaching-panel" aria-live="polite" aria-atomic="true" data-testid="coaching-panel">
    <div className="coach-kicker"><span className="section-tag" style={{ color: moment.color }}><span style={{ backgroundColor: moment.color }}>{moment.number}</span>YOUR RIDING CUE</span><Icon name="mountain" size={20} /></div>
    <h2>{moment.action}</h2><p className="coach-instruction">{moment.instruction}</p>
    <div className="target-power"><strong>{moment.power}</strong><span>watts<br /><span>target effort</span></span></div>
    <div className="cp-reference"><span className="cp-marker" style={{ backgroundColor: moment.color }} /><strong>{Math.abs(delta)} W {delta >= 0 ? 'above' : 'below'} CP</strong><span>CP {plan.rider.cp} W</span></div>
    <div className="coach-location"><span><Icon name="route" size={15} />{moment.start.toFixed(1)}–{moment.end.toFixed(1)} km</span><span>{moment.grade > 0 ? '+' : ''}{moment.grade}% grade</span></div>
    <div className="coach-why"><span className="small-rule" style={{ backgroundColor: moment.color }} /><p>{moment.why}</p></div>
    <div className="coach-footer"><button className="primary-button" onClick={onDownload}>Take the demo plan <Icon name="download" size={16} /></button><button className="text-button" onClick={() => onOpen('details')}>See the assumptions <Icon name="chevron" size={12} /></button></div>
  </aside>;
}

function Studio(props: WorkspaceProps) {
  const { plan, onOpen, onDownload, selected, onSelect } = props;
  return <div className="studio-shell">
    <aside className="studio-rail" aria-label="Preview navigation"><Brand compact /><span className="rail-divider" /><button className="rail-item" onClick={() => onOpen('course')}><Icon name="route" /><span>Course</span></button><button className="rail-item" onClick={() => onOpen('rider')}><Icon name="rider" /><span>Rider</span></button><span className="rail-item rail-active" aria-current="page"><Icon name="plan" /><span>Plan</span></span><button className="rail-item rail-settings" onClick={() => onOpen('details')}><Icon name="tune" /><span>Details</span></button><button className="rail-avatar avatar" onClick={() => onOpen('rider')} aria-label="Edit the demo rider">DR</button></aside>
    <div className="studio-body">
      <header className="studio-top"><Brand /><span className="breadcrumb">Your race workspace <span>/</span> {plan.course.name}</span><button className="rider-chip" onClick={() => onOpen('rider')}><span className="avatar">DR</span>Demo rider<Icon name="chevron" size={12} /></button></header>
      <div className="studio-content">
        <div className="studio-title-row"><div><p className="eyebrow">YOUR COURSE. YOUR ENGINE. YOUR PLAN.</p><h1>A little less everywhere.<br /><em>A little more where it counts.</em></h1></div><div className="studio-actions"><button className="secondary-button" onClick={() => onOpen('rider')}><Icon name="tune" size={15} />Adjust setup</button><button className="icon-button" onClick={onDownload} aria-label="Download synthetic demo CSV"><Icon name="download" size={18} /></button></div></div>
        <PlanStatus stale={props.stale} onRefresh={props.onRefresh} />
        <div className="studio-workspace">
          <section className="studio-map-card">
            <header className="map-card-header"><div><button className="course-heading" onClick={() => onOpen('course')}>{plan.course.name}<Icon name="chevron" size={14} /></button><p>{plan.course.distance.toFixed(1)} km <span>·</span> {plan.course.ascent} m ascent <span>·</span> 3 riding decisions</p></div><span className="terrain-badge"><Icon name="layers" size={13} />Terrain-aware</span></header>
            <CourseMap plan={plan} selected={selected} onSelect={onSelect} />
            <div className="map-card-footer"><TerrainLegend /><span>Choose a number to explore the plan</span></div>
            <MomentCards plan={plan} selected={selected} onSelect={onSelect} compact />
          </section>
          <CoachingPanel plan={plan} selected={selected} onOpen={onOpen} onDownload={onDownload} />
        </div>
        <div className="studio-summary"><p><Icon name="check" size={15} /><strong>Your takeaway:</strong> Push on the ridge, recover on the descent, then hold your rhythm home.</p><span><strong>{formatTime(plan.course.variableSeconds)}</strong> example finish <span className="summary-separator">/</span><strong>{plan.course.constantSeconds - plan.course.variableSeconds}s</strong> vs. constant power</span></div>
        <PacingProfile plan={plan} selected={selected} onSelect={onSelect} />
        <div className="workspace-footnote"><span>Manual demo profile · CP {plan.rider.cp} W · W′ {plan.rider.wPrime} kJ</span><span>Synthetic fixtures, not a model prediction.</span></div>
      </div>
    </div>
  </div>;
}

function FieldNotes(props: WorkspaceProps) {
  const { plan, selected, onSelect, onOpen, onDownload } = props;
  const active = plan.moments[selected];
  return <div className="fieldnotes-shell">
    <TopNav onOpen={onOpen} />
    <div className="fieldnotes-body">
      <div className="fieldnotes-meta"><span>YOUR RACE BRIEFING <span className="meta-line" /> NO. 001</span><button onClick={() => onOpen('course')}>{plan.course.name} <Icon name="chevron" size={12} /></button></div>
      <section className="fieldnotes-hero">
        <div className="editorial-story"><p className="eyebrow">A BETTER WAY TO SPEND YOUR EFFORT.</p><h1>Save your legs.<br /><em>Spend them<br />on the ridge.</em></h1><p className="editorial-lede">You don’t have to ride hard everywhere.<br />Just know where your effort matters.</p><Outcome plan={plan} /><div className="editorial-actions"><button className="primary-button" onClick={onDownload}>Take your demo plan <Icon name="arrow" size={16} /></button><button className="text-button" onClick={() => onOpen('rider')}>Refine your setup</button></div></div>
        <div className="editorial-map-wrap"><div className="editorial-map"><CourseMap plan={plan} selected={selected} onSelect={onSelect} /><div className="editorial-map-label"><div><strong>{plan.course.name}</strong><p>{plan.course.distance.toFixed(1)} km · {plan.course.ascent} m up · Schematic</p></div><MiniProfile /></div></div><div className="editorial-map-note"><span>THE COURSE IS THE STORY.</span><TerrainLegend /></div></div>
      </section>
      <PlanStatus stale={props.stale} onRefresh={props.onRefresh} />
      <div className="editorial-section-heading"><div><p className="eyebrow">SIMPLE ENOUGH TO REMEMBER.</p><h2>Three decisions. One better ride.</h2></div><span>Select a card or a map marker.<br />The story follows you.</span></div>
      <MomentCards plan={plan} selected={selected} onSelect={onSelect} />
      <div className="editorial-selected-note" aria-live="polite"><span className="moment-number" style={{ backgroundColor: active.color }}>{active.number}</span><div><h3>{active.action}</h3><p>{active.instruction} {active.why}</p></div><span className="editorial-cp">{active.power} W<small>{Math.abs(active.power - plan.rider.cp)} W {active.power >= plan.rider.cp ? 'above' : 'below'} CP</small></span></div>
      <PacingProfile plan={plan} selected={selected} onSelect={onSelect} />
      <footer className="fieldnotes-footer"><span>A plan built around the road. And around you.</span><button className="text-button" onClick={() => onOpen('details')}>Model details & demo limitations <Icon name="chevron" size={12} /></button></footer>
    </div>
  </div>;
}

function CourseRoom(props: WorkspaceProps) {
  const { plan, selected, onSelect, onOpen, onDownload } = props;
  const [mobileView, setMobileView] = useState<'map' | 'briefing'>('map');
  const active = plan.moments[selected];
  return <div className="courseroom-shell">
    <TopNav onOpen={onOpen} minimal />
    <div className="room-command-bar"><div><span className="live-dot" />YOUR COURSE ROOM <span className="command-separator">/</span><button onClick={() => onOpen('course')}>{plan.course.name} <Icon name="chevron" size={11} /></button><span className="room-route-meta">{plan.course.distance.toFixed(1)} km · {plan.course.ascent} m ascent</span></div><div><button className="room-setup" onClick={() => onOpen('rider')}><Icon name="tune" size={14} />Rider & setup</button><button className="primary-button" onClick={onDownload}>Export demo <Icon name="arrow" size={14} /></button></div></div>
    <PlanStatus stale={props.stale} onRefresh={props.onRefresh} />
    <div className="room-mobile-toggle" aria-label="Course Room mobile view"><button aria-pressed={mobileView === 'map'} onClick={() => setMobileView('map')}><Icon name="route" size={15} />Map</button><button aria-pressed={mobileView === 'briefing'} onClick={() => setMobileView('briefing')}><Icon name="plan" size={15} />Briefing</button></div>
    <div className={`room-stage room-view-${mobileView}`}>
      <div className="room-map"><CourseMap plan={plan} selected={selected} onSelect={onSelect} immersive /></div>
      <section className="room-briefing"><p className="eyebrow">KNOW THE ROAD BEFORE YOU RIDE IT.</p><h1>The course.<br /><em>A clear plan.</em></h1><p>Put your effort into the climb.<br />Let the descent give something back.</p><Outcome plan={plan} /><div className="room-section-label"><span>Your riding decisions</span><span>CP {plan.rider.cp} W</span></div><MomentCards plan={plan} selected={selected} onSelect={onSelect} compact /></section>
      <div className="room-map-note" aria-live="polite"><span className="moment-number" style={{ backgroundColor: active.color }}>{active.number}</span><div><p>{active.name.toUpperCase()} · {active.start.toFixed(1)}–{active.end.toFixed(1)} KM</p><h3>{active.action}</h3><span>{active.power} W target · {Math.abs(active.power - plan.rider.cp)} W {active.power >= plan.rider.cp ? 'above' : 'below'} CP</span></div><button className="icon-button" onClick={() => onSelect((selected + 1) % plan.moments.length)} aria-label="Explore the next course section"><Icon name="arrow" size={16} /></button></div>
      <div className="room-map-legend"><TerrainLegend /><span>Original route illustration · No map tiles</span></div>
    </div>
    <div className="room-timeline"><PacingProfile plan={plan} selected={selected} onSelect={onSelect} compact /></div>
    <div className="room-bottom-note"><span>Demo profile · Manual CP {plan.rider.cp} W</span><span>Illustrative fixtures. No forecast or optimizer is connected.</span><button onClick={() => onOpen('details')}>Details <Icon name="info" size={12} /></button></div>
  </div>;
}

function PreviewDrawer({ drawer, onClose, course, rider, plan, onCourse, onRider }: {
  drawer: Exclude<Drawer, null>;
  onClose: () => void;
  course: Course;
  rider: Rider;
  plan: DemoPlan;
  onCourse: (course: Course) => void;
  onRider: (rider: Rider) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);
  return <dialog ref={dialog} className="preview-drawer" onCancel={event => { event.preventDefault(); onClose(); }}
    aria-labelledby="drawer-heading" onClick={event => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="drawer-inner"><header className="drawer-header"><span className="eyebrow">DESIGN PREVIEW / LOCAL DEMO</span><button className="icon-button" aria-label="Close preview panel" onClick={onClose}><Icon name="close" size={20} /></button></header>
      {drawer === 'course' && <CoursePicker course={course} onCourse={onCourse} />}
      {drawer === 'rider' && <RiderEditor rider={rider} onRider={onRider} />}
      {drawer === 'details' && <DemoDetails plan={plan} />}
    </div>
  </dialog>;
}

function CoursePicker({ course, onCourse }: { course: Course; onCourse: (course: Course) => void }) {
  const [index, setIndex] = useState(COURSES.findIndex(item => item.id === course.id));
  return <><h2 id="drawer-heading">Start with the road.</h2><p className="drawer-lede">Three fictional courses for exploring this frontend. These are not imported rides or the production course library.</p><div className="course-options">{COURSES.map((item, itemIndex) => <button key={item.id} className={`course-option ${index === itemIndex ? 'selected' : ''}`} aria-pressed={index === itemIndex} onClick={() => setIndex(itemIndex)}><div className="course-option-top"><span className="eyebrow">{item.location}</span>{index === itemIndex && <Icon name="check" size={18} />}</div><h3>{item.name}</h3><p>{item.description}</p><div className="course-option-bottom"><span>{item.distance.toFixed(1)} km · {item.ascent} m up</span><MiniProfile variant={itemIndex} /></div></button>)}</div><p className="drawer-hint"><Icon name="info" size={15} />Applying a course marks the old preview stale. It does not fetch or optimize anything.</p><button className="primary-button drawer-submit" onClick={() => onCourse(COURSES[index])}>Use this demo course <Icon name="arrow" size={16} /></button></>;
}

function RiderEditor({ rider, onRider }: { rider: Rider; onRider: (rider: Rider) => void }) {
  const [cp, setCp] = useState(rider.cp);
  const [error, setError] = useState('');
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const weight = Number(data.get('weight'));
    const wPrime = Number(data.get('wPrime'));
    const bike = data.get('bike');
    if (!Number.isFinite(weight) || weight < 40 || weight > 150
      || !Number.isFinite(wPrime) || wPrime < 5 || wPrime > 40
      || (bike !== 'Road' && bike !== 'TT / Tri' && bike !== 'Gravel')) {
      setError('Use a weight of 40–150 kg and an energy reserve of 5–40 kJ, and choose a bike.');
      return;
    }
    onRider({ cp, weight, wPrime, bike });
  }
  const curve = [1, 2, 5, 10, 20, 40, 60].map((minutes, index) => `${index ? 'L' : 'M'}${30 + index * 49} ${128 - Math.min(1, (cp + rider.wPrime * 1000 / (minutes * 60)) / 650) * 100}`).join(' ');
  return <><h2 id="drawer-heading">Your engine.<br /><em>Your starting point.</em></h2><p className="drawer-lede">Edit a manual demo profile. Applying it changes the setup; the old plan stays visible until you update the preview.</p><form onSubmit={submit}><div className="cp-input-header"><label htmlFor="cp">Critical power</label><span>{cp}<small> W</small></span></div><input id="cp" aria-describedby="cp-help" name="cp" className="cp-range" type="range" min="150" max="420" step="5" value={cp} onChange={event => setCp(Number(event.target.value))} /><p className="input-hint" id="cp-help">The reference line for understanding when effort goes above or below your sustainable power.</p><div className="rider-form-grid"><label>Rider weight<span className="input-unit"><input name="weight" type="number" min="40" max="150" step=".5" defaultValue={rider.weight} required /><span>kg</span></span></label><label>Energy reserve, W′<span className="input-unit"><input name="wPrime" type="number" min="5" max="40" step=".5" defaultValue={rider.wPrime} required /><span>kJ</span></span></label></div><label className="bike-select-label">Your bike<select name="bike" defaultValue={rider.bike}><option>Road</option><option>TT / Tri</option><option>Gravel</option></select></label><div className="power-curve-preview"><span className="eyebrow">LOCAL CP + W′ ILLUSTRATION</span><svg viewBox="0 0 360 150" role="img" aria-label={`Illustrative power-duration curve with ${cp} watt CP reference, using the currently saved energy capacity`}><path d={`M25 ${128 - cp / 650 * 100}H340`} stroke="#b65c42" strokeDasharray="3 4" /><path d={curve} fill="none" stroke="#3b6447" strokeWidth="2" /><g fill="#697763" fontSize="9"><text x="25" y="146">1 min</text><text x="306" y="146">60 min</text></g></svg></div>{error && <p className="form-error" role="alert">{error}</p>}<p className="drawer-hint"><Icon name="info" size={15} />Demo targets scale with CP to illustrate editing. Times remain fixed examples—not recalculated predictions. No Strava connection or API call.</p><button className="primary-button drawer-submit" type="submit">Apply demo setup <Icon name="arrow" size={16} /></button></form></>;
}

function DemoDetails({ plan }: { plan: DemoPlan }) {
  return <><h2 id="drawer-heading">A real frontend.<br /><em>A design preview.</em></h2><p className="drawer-lede">These are three working React + TypeScript layouts built with Vite. They are not Streamlit screens or static screenshots.</p><div className="detail-block"><h3>Try the interactions</h3><p>Choose sections on the map, timeline, or cards. Change a demo course or rider, inspect the previous-plan warning, and explicitly update the preview. Export the displayed synthetic targets as CSV.</p></div><div className="detail-block"><h3>What is not connected</h3><p>The Python optimizer, FastAPI, PostgreSQL, Strava, real course uploads, account management, and durable saved plans. Nothing here requests your rides or credentials. Refreshing the page resets the local demo.</p></div><div className="detail-block"><h3>Current displayed demo</h3><dl><div><dt>Course</dt><dd>{plan.course.name} · fictional</dd></div><div><dt>Power reference</dt><dd>{plan.rider.cp} W CP</dd></div><div><dt>Energy capacity</dt><dd>{plan.rider.wPrime} kJ W′</dd></div><div><dt>Rider</dt><dd>{plan.rider.weight} kg · {plan.rider.bike}</dd></div><div><dt>Comparison</dt><dd>{formatTime(plan.course.variableSeconds)} vs. {formatTime(plan.course.constantSeconds)}</dd></div></dl></div><div className="detail-block"><h3>The design principle</h3><p>Explain what the rider should do, show where on the course, and illustrate how hard. Keep the technical numbers behind that story. Original schematic graphics; no third-party map tiles, fonts, tracking, or affiliation implied.</p></div></>;
}
