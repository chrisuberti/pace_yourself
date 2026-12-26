import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import {
  getSession, getStarterCourse, getStarterCourses, previewManualRider,
  previewSegmentation, submitOptimization, getOptimizationJob, ApiError,
} from './api/client';
import {
  BIKE_OPTIONS, DEFAULT_RIDER, DEFAULT_SEGMENTATION, courseFromResult,
  formatElapsedTime, resultInsights,
  type BikeType, type ManualRiderInput, type ManualRiderPreview, type SessionResponse,
  type StarterCourseDetail, type StarterCourseSummary, type SegmentationInput,
  type SegmentationSummary, type RacePlanResult, type OptimizationJob,
} from './domain';
import { Brand, Icon, MiniProfile } from './graphics';
import { ElevationProfile, ResultProfile, TimeComparisonProfile } from './realGraphics';
import { GeographicCourseMap } from './GeographicCourseMap';

type ProductDrawer = 'course' | 'segment' | 'rider' | 'details' | null;
type ResultView = 'map' | 'analysis';
type MapHeight = 'compact' | 'expanded';

export default function ProductApp() {
  const [courses, setCourses] = useState<StarterCourseSummary[]>([]);
  const [course, setCourse] = useState<StarterCourseDetail | null>(null);
  const [rider, setRider] = useState<ManualRiderPreview>({ ...DEFAULT_RIDER });
  const [segmentation, setSegmentation] = useState<SegmentationInput>({ ...DEFAULT_SEGMENTATION });
  const [segmentationSummary, setSegmentationSummary] = useState<SegmentationSummary | null>(null);
  const [session, setSession] = useState<SessionResponse | null>(null);
  const [result, setResult] = useState<RacePlanResult | null>(null);
  const [job, setJob] = useState<OptimizationJob | null>(null);
  const [selected, setSelected] = useState(0);
  const [drawer, setDrawer] = useState<ProductDrawer>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [announcement, setAnnouncement] = useState('');
  const [resultView, setResultView] = useState<ResultView>('map');
  const [mapHeight, setMapHeight] = useState<MapHeight>('compact');
  const [planReady, setPlanReady] = useState(false);
  const interactedDuringRun = useRef(false);
  const pacingRef = useRef<HTMLDivElement>(null);
  const timeRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    async function initialize() {
      setLoading(true);
      setError('');
      try {
        const initialRider: ManualRiderInput = {
          height_m: DEFAULT_RIDER.height_m,
          weight_kg: DEFAULT_RIDER.weight_kg,
          bike_type: DEFAULT_RIDER.bike_type,
          bike_mass_kg: DEFAULT_RIDER.bike_mass_kg,
          position: DEFAULT_RIDER.position,
          crr: DEFAULT_RIDER.crr,
          critical_power_w: DEFAULT_RIDER.critical_power_w,
          w_prime_j: DEFAULT_RIDER.w_prime_j,
        };
        const [sessionPayload, catalog, riderPreview] = await Promise.all([
          getSession(),
          getStarterCourses(),
          previewManualRider(initialRider),
        ]);
        if (cancelled) return;
        if (!catalog.length) throw new Error('No starter courses are available.');
        const defaultSlug = catalog.find(item => item.slug === 'central-park-full-loop')?.slug ?? catalog[0].slug;
        const [detail, segmentPreview] = await Promise.all([
          getStarterCourse(defaultSlug),
          previewSegmentation(defaultSlug, DEFAULT_SEGMENTATION),
        ]);
        if (cancelled) return;
        setSession(sessionPayload);
        setCourses(catalog);
        setCourse(detail);
        setRider(riderPreview);
        setSegmentationSummary(segmentPreview);
      } catch (cause) {
        if (!cancelled) setError(cause instanceof Error ? cause.message : 'The course workspace could not start.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void initialize();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    const savedView = sessionStorage.getItem('pace-result-view');
    const savedHeight = sessionStorage.getItem('pace-map-height');
    if (savedView === 'map' || savedView === 'analysis') setResultView(savedView);
    if (savedHeight === 'compact' || savedHeight === 'expanded') setMapHeight(savedHeight);
  }, []);

  useEffect(() => {
    sessionStorage.setItem('pace-result-view', resultView);
  }, [resultView]);

  useEffect(() => {
    sessionStorage.setItem('pace-map-height', mapHeight);
  }, [mapHeight]);

  const isCourseStale = Boolean(result && result.course.slug !== course?.slug);
  const resultCourse = useMemo(
    () => result ? courseFromResult(result) : null,
    [result],
  );
  const displayedCourse = course;
  const resultInsightsForPlan = useMemo(
    () => result && resultCourse ? resultInsights(resultCourse, result) : [],
    [result, resultCourse],
  );
  const mapInsights = result && !isCourseStale ? resultInsightsForPlan : [];
  const insights = result && !isCourseStale ? resultInsightsForPlan : [];
  const insight = insights[selected] ?? insights[0];
  const isStale = Boolean(result && (
    result.course.slug !== course?.slug
    || !ridersEqual(result.rider, rider)
    || !segmentationMatchesResult(segmentation, result.segmentation)
  ));
  const activeResultView: ResultView = result ? resultView : 'map';

  useEffect(() => {
    if (!job || (job.status !== 'queued' && job.status !== 'running')) return;
    const jobId = job.job_id;
    let cancelled = false;
    let timer = 0;
    async function poll() {
      try {
        const next = await getOptimizationJob(jobId);
        if (cancelled) return;
        setJob(next);
        if (next.status === 'succeeded' && next.result) {
          setResult(next.result);
          setSelected(0);
          completeOptimization();
        } else if (next.status === 'failed') {
          setError(next.error ?? 'The optimization failed. The previous result is still available.');
        } else {
          timer = window.setTimeout(poll, 800);
        }
      } catch (cause) {
        if (!cancelled) {
          setError(cause instanceof Error ? cause.message : 'Could not read the optimization job.');
        }
      }
    }
    timer = window.setTimeout(poll, 500);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [job?.job_id, job?.status]);

  useEffect(() => {
    if (!job || (job.status !== 'queued' && job.status !== 'running')) return;
    const markInteraction = () => { interactedDuringRun.current = true; };
    window.addEventListener('pointerdown', markInteraction, { passive: true });
    window.addEventListener('keydown', markInteraction);
    window.addEventListener('wheel', markInteraction, { passive: true });
    window.addEventListener('touchstart', markInteraction, { passive: true });
    return () => {
      window.removeEventListener('pointerdown', markInteraction);
      window.removeEventListener('keydown', markInteraction);
      window.removeEventListener('wheel', markInteraction);
      window.removeEventListener('touchstart', markInteraction);
    };
  }, [job?.job_id, job?.status]);

  async function applyCourse(nextSlug: string) {
    setBusy('course');
    setError('');
    try {
      const [next, nextSegments] = await Promise.all([
        getStarterCourse(nextSlug),
        previewSegmentation(nextSlug, segmentation),
      ]);
      setCourse(next);
      setSegmentationSummary(nextSegments);
      setSelected(0);
      setDrawer(null);
      setAnnouncement(
        `${next.name} loaded. The map updated immediately; optimize to replace the previous plan.`,
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The course could not be loaded.');
      throw cause;
    } finally {
      setBusy(null);
    }
  }

  async function applyRider(next: ManualRiderPreview) {
    setRider(next);
    setDrawer(null);
    setAnnouncement('Rider setup applied. The current course and elevation remain visible.');
  }

  async function applySegmentation(
    nextInput: SegmentationInput,
    nextSummary: SegmentationSummary,
  ) {
    setSegmentation(nextInput);
    setSegmentationSummary(nextSummary);
    setDrawer(null);
    setAnnouncement(
      `${nextSummary.occurrence_count} course sections applied for optimization.`,
    );
  }

  async function optimize() {
    if (!course || !segmentationSummary || busy === 'optimization') return;
    setBusy('optimization');
    setError('');
    interactedDuringRun.current = false;
    setPlanReady(false);
    try {
      const nextJob = await submitOptimization({
        course_slug: course.slug,
        rider: riderInput(rider),
        segmentation,
      });
      setJob(nextJob);
      if (nextJob.status === 'succeeded' && nextJob.result) {
        setResult(nextJob.result);
        setSelected(0);
        completeOptimization(true);
      } else if (nextJob.status === 'failed') {
        setError(nextJob.error ?? 'The optimization failed.');
      } else {
        setAnnouncement('Optimization started. The course and rider will stay editable.');
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not start optimization.');
    } finally {
      setBusy(null);
    }
  }

  function completeOptimization(fromCache = false) {
    setPlanReady(true);
    if (!interactedDuringRun.current || fromCache) {
      setResultView('analysis');
      window.setTimeout(() => {
        pacingRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }, 120);
      setAnnouncement('Pacing plan ready. The analysis is open below.');
    } else {
      setAnnouncement('Pacing plan ready. Use View pacing analysis to open the charts.');
    }
  }

  function openAnalysis() {
    setResultView('analysis');
    window.setTimeout(() => pacingRef.current?.scrollIntoView({
      behavior: 'smooth',
      block: 'start',
    }), 50);
  }

  function openMap() {
    setResultView('map');
    window.setTimeout(() => stageRef.current?.scrollIntoView({
      behavior: 'smooth',
      block: 'start',
    }), 50);
  }

  function downloadResult() {
    if (!result) return;
    const csv = [
      'data_kind,input_status,strategy,distance_m,elevation_m,gradient_pct,power_w,speed_kmh,w_remaining_j,cumulative_time_s',
      ...result.recommended_points.map(point => [
        'pace_yourself_result',
        isStale ? 'stale' : 'current',
        result.recommended_strategy,
        point.distance_m.toFixed(2),
        point.elevation_m.toFixed(2),
        point.gradient_pct.toFixed(3),
        point.power_w.toFixed(2),
        point.speed_kmh.toFixed(2),
        point.w_remaining_j.toFixed(2),
        point.cumulative_time_s.toFixed(3),
      ].join(',')),
    ].join('\n') + '\n';
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `pace-yourself-${result.course.slug}-${isStale ? 'stale' : 'current'}.csv`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  if (loading) return <AppLoading />;
  if (error && !course) return <AppFailure message={error} onRetry={() => location.reload()} />;
  if (!course || !displayedCourse || !segmentationSummary) return <AppFailure message="The starter course response is missing." onRetry={() => location.reload()} />;

  return <div className={`product-app result-view-${activeResultView} map-height-${mapHeight}`}>
    <a className="skip-link" href="#product-main" onClick={event => {
      event.preventDefault();
      const target = document.getElementById('product-main');
      target?.focus();
      target?.scrollIntoView();
    }}>Skip to race workspace</a>
    <header className="product-header">
      <Brand />
      <button className="header-course-switcher" onClick={() => setDrawer('course')}>
        <span className="course-switcher-icon"><Icon name="route" size={16} /></span>
        <span><small>Active course</small><strong>{course.name}</strong></span>
        <Icon name="chevron" size={12} />
      </button>
      <div className="product-account">
        <span className="session-state"><span className="live-dot" />{session?.authenticated ? 'Connected rider' : 'Guest session'}</span>
        <button className="rider-chip" onClick={() => setDrawer('rider')}><span className="avatar">DR</span><span>Manual profile</span><Icon name="chevron" size={12} /></button>
      </div>
    </header>

    <section className="setup-accordions" aria-label="Plan setup">
      <details>
        <summary><span className="setup-icon"><Icon name="route" size={15} /></span><span><small>Course</small><strong>{course.name}</strong></span><Icon name="chevron" size={12} /></summary>
        <div className="setup-content"><p>{(course.distance_m / 1000).toFixed(1)} km · {course.elevation_gain_m.toFixed(0)} m ascent · {course.location}</p><button onClick={() => setDrawer('course')}>Choose another course <Icon name="arrow" size={13} /></button></div>
      </details>
      <details>
        <summary><span className="setup-icon"><Icon name="layers" size={15} /></span><span><small>Segmentation</small><strong>{segmentation.method === 'terrain' ? 'Terrain grouping' : segmentation.method === 'equal' ? `${segmentation.n_segments} equal sections` : 'Recurring patterns'}</strong></span><Icon name="chevron" size={12} /></summary>
        <div className="setup-content"><p>{segmentationSummary.segment_count} groups across {segmentationSummary.occurrence_count} contiguous sections.</p><button onClick={() => setDrawer('segment')}>Tune course segmentation <Icon name="arrow" size={13} /></button></div>
      </details>
      <details>
        <summary><span className="setup-icon"><Icon name="tune" size={15} /></span><span><small>Rider</small><strong>{rider.critical_power_w.toFixed(0)} W CP</strong></span><Icon name="chevron" size={12} /></summary>
        <div className="setup-content"><p>{rider.system_mass_kg.toFixed(1)} kg system · {rider.bike_type} · {rider.position}</p><button onClick={() => setDrawer('rider')}>Adjust rider profile <Icon name="arrow" size={13} /></button></div>
      </details>
      <details>
        <summary><span className="setup-icon"><Icon name="plan" size={15} /></span><span><small>Plan</small><strong>{result ? isStale ? 'Inputs changed' : 'Result ready' : 'Ready to optimize'}</strong></span><Icon name="chevron" size={12} /></summary>
        <div className="setup-content"><p>{result ? 'Your latest result stays visible while inputs change.' : 'Review the collapsed setup items, then build the pacing plan.'}</p><button onClick={() => void optimize()} disabled={busy === 'optimization' || job?.status === 'queued' || job?.status === 'running'}>{job?.status === 'queued' || job?.status === 'running' ? 'Optimizing…' : result ? isStale ? 'Re-optimize plan' : 'Run again' : 'Optimize plan'} <Icon name="arrow" size={13} /></button>{result && <button onClick={downloadResult}>Download plan <Icon name="download" size={13} /></button>}<a href="?design=1#courseroom">Design preview <Icon name="arrow" size={13} /></a></div>
      </details>
    </section>

    <main id="product-main" tabIndex={-1}>
      {error && <div className="product-error" role="alert"><strong>Action was not applied.</strong><span>{error}</span><button onClick={() => setError('')}>Dismiss</button></div>}
      <div className={`product-status ${isStale ? 'status-stale' : ''}`} role="status"><span className="live-dot" />
        {job && (job.status === 'queued' || job.status === 'running')
          ? `Building plan: ${job.stage}. This can take a moment.`
          : result && isStale
            ? 'Inputs changed. Showing the last successful plan until you run again.'
            : result
              ? 'Plan matches the current course, terrain, and rider setup.'
              : 'Course and rider are ready. Run the plan when you are ready to see target watts.'}
        {result && activeResultView === 'map' && <button className="status-jump" onClick={openAnalysis}>View pacing analysis ↓</button>}
      </div>

      {result && <nav className="result-section-nav" aria-label="Result sections">
        <button aria-pressed={activeResultView === 'map'} onClick={openMap}><Icon name="route" size={14} />Map</button>
        <button aria-pressed={activeResultView === 'analysis'} onClick={openAnalysis}><Icon name="plan" size={14} />Analysis</button>
        <button onClick={() => {
          setResultView('analysis');
          window.setTimeout(() => timeRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
        }}>Time comparison</button>
        <span className="nav-divider" />
        <button className="map-height-toggle" onClick={() => setMapHeight(value => value === 'compact' ? 'expanded' : 'compact')}>
          {mapHeight === 'compact' ? 'Expand map' : 'Compact map'}
        </button>
      </nav>}

      <div className="product-stage" ref={stageRef}>
        <div className="product-map">
          <GeographicCourseMap
            course={displayedCourse}
            insights={mapInsights}
            selected={selected}
            staleResult={isCourseStale}
          />
        </div>
        <section className="product-briefing">
          <p className="eyebrow">{result ? 'YOUR PACING PLAN' : 'COURSE READY'}</p>
          <p>{result
            ? `${isCourseStale ? `Previous plan: ${result.course.name}. ` : ''}${result.comparison}`
            : displayedCourse.description}</p>
          {!result && <button className="primary-button optimize-pending optimize-entry" onClick={() => void optimize()} disabled={busy === 'optimization' || job?.status === 'queued' || job?.status === 'running'}>
            {job?.status === 'queued' || job?.status === 'running' ? 'Optimizing…' : 'Optimize plan'}
          </button>}
          {result ? <div className="plan-outcome">
            <div><span>Recommended plan</span><strong>{formatElapsedTime(
              result.recommended_strategy === 'variable'
                ? result.variable.elapsed_seconds
                : result.constant.elapsed_seconds
            )}</strong></div>
            <div><span>Constant-power baseline</span><strong>{formatElapsedTime(result.constant.elapsed_seconds)}</strong></div>
            <div><span>{result.recommended_points.at(-1)!.w_remaining_j >= 0 ? 'Finish reserve' : 'Model overdraw'}</span><strong>{Math.abs(result.recommended_points.at(-1)!.w_remaining_j / 1000).toFixed(1)}<small> kJ</small></strong></div>
          </div> : null}
          <div className="product-course-facts">
            <div><span>Distance</span><strong>{(displayedCourse.distance_m / 1000).toFixed(1)}<small> km</small></strong></div>
            <div><span>Climbing</span><strong>{displayedCourse.elevation_gain_m.toFixed(0)}<small> m</small></strong></div>
            <div><span>{result ? 'Effort levels' : 'Course points'}</span><strong>{result && !isCourseStale ? insights.length : displayedCourse.point_count.toLocaleString()}</strong></div>
          </div>
          <div className="product-rider-row"><span>{result ? 'Plan rider' : 'Manual rider'}</span><strong>{(result?.rider.critical_power_w ?? rider.critical_power_w).toFixed(0)} W CP</strong><span>{(result?.rider.system_mass_kg ?? rider.system_mass_kg).toFixed(1)} kg system</span></div>
          <div className="product-section-label"><span>{result && !isCourseStale ? 'Select effort level' : 'Next action'}</span><span>{result && !isCourseStale ? `${result.segmentation.occurrence_count} terrain sections · highlight all matches` : isCourseStale ? 'New course · optimize to replace plan' : 'Review course and rider, then optimize'}</span></div>
          <div className={`product-insights ${result && !isCourseStale ? '' : 'no-result-insights'}`}>
            {insights.map((item, index) => <button key={item.id} aria-pressed={selected === index} onClick={() => setSelected(index)} data-testid={`course-insight-${item.id}`} data-occurrence-count={item.intervals?.length ?? 1}>
              <span className="moment-number" style={{ backgroundColor: item.color }}>{item.number}</span>
              <span><strong>{item.label}</strong><small>{item.intervals ? item.metric : `${(displayedCourse.points[item.pointIndex].distance_m / 1000).toFixed(1)} km · ${item.metric}`}</small></span>
              <Icon name="chevron" size={12} />
            </button>)}
          </div>
          {result && <button className="primary-button optimize-pending" onClick={() => void optimize()} disabled={busy === 'optimization' || job?.status === 'queued' || job?.status === 'running'}>
            {job?.status === 'queued' || job?.status === 'running' ? 'Optimizing…' : isStale ? 'Optimize plan' : 'Re-optimize plan'}
          </button>}
          <button className="text-button" onClick={() => setDrawer('segment')}>Tune course segments <Icon name="arrow" size={13} /></button>
          <button className="text-button" onClick={() => setDrawer('rider')}>Adjust the manual rider <Icon name="arrow" size={13} /></button>
        </section>
        {result && !isCourseStale && insight && <div className="product-map-callout" aria-live="polite" aria-atomic="true">
          <span className="moment-number" style={{ backgroundColor: insight.color }}>{insight.number}</span>
          <div><p>{insight.label.toUpperCase()} · {insight.intervals ? insight.metric.toUpperCase() : `${(displayedCourse.points[insight.pointIndex].distance_m / 1000).toFixed(1)} KM`}</p><span>{insight.explanation}</span></div>
          <button className="icon-button" onClick={() => setSelected((selected + 1) % insights.length)} aria-label="Select the next course context"><Icon name="arrow" size={16} /></button>
        </div>}
        <div className="product-map-note">Actual route geometry · {displayedCourse.is_virtual ? 'schematic course' : 'Muted OpenStreetMap basemap'} · {displayedCourse.location}</div>
      </div>

      <div className="product-profile">
        {result
          ? <>
              <div id="pacing-analysis" ref={pacingRef} className="result-anchor">
                <ResultProfile result={result} selected={selected} insights={resultInsightsForPlan} onSelect={setSelected} />
              </div>
              <div id="time-comparison" ref={timeRef} className="result-anchor">
                <TimeComparisonProfile result={result} />
              </div>
            </>
          : <ElevationProfile course={displayedCourse} selected={selected} insights={[]} onSelect={setSelected} />}
      </div>

      <footer className="product-assumptions">
        <span>Course source: {displayedCourse.elevation_source}. Geometry and elevation are processed from starter-course data.</span>
        <span>{result ? 'Detailed-model prediction, not a guarantee. Optimizer jobs use local course/rider inputs.' : `${segmentationSummary.occurrence_count} course segments are ready for optimization.`}</span>
        <button onClick={() => setDrawer('details')}>Data & model notes <Icon name="info" size={13} /></button>
      </footer>
    </main>

    {drawer && <ProductDrawerPanel
      drawer={drawer}
      course={course}
      courses={courses}
      rider={rider}
      segmentation={segmentation}
      segmentationSummary={segmentationSummary}
      busy={busy}
      onClose={() => setDrawer(null)}
      onApplyCourse={applyCourse}
      onApplyRider={applyRider}
      onApplySegmentation={applySegmentation}
    />}
    <div className={`announcement ${announcement ? 'visible' : ''}`} role="status" aria-live="polite">
      {announcement && <><Icon name="check" size={17} /><span>{announcement}</span>{planReady && activeResultView === 'map' && <button onClick={openAnalysis}>View charts ↓</button>}</>}
    </div>
  </div>;
}

function ProductDrawerPanel({
  drawer, course, courses, rider, segmentation, segmentationSummary,
  busy, onClose, onApplyCourse, onApplyRider, onApplySegmentation,
}: {
  drawer: Exclude<ProductDrawer, null>;
  course: StarterCourseDetail;
  courses: StarterCourseSummary[];
  rider: ManualRiderPreview;
  segmentation: SegmentationInput;
  segmentationSummary: SegmentationSummary;
  busy: string | null;
  onClose: () => void;
  onApplyCourse: (slug: string) => Promise<void>;
  onApplyRider: (rider: ManualRiderPreview) => Promise<void>;
  onApplySegmentation: (
    input: SegmentationInput,
    summary: SegmentationSummary,
  ) => Promise<void>;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState('');
  const [selectedSlug, setSelectedSlug] = useState(course.slug);
  const [riderDraft, setRiderDraft] = useState(rider);
  const [segmentDraft, setSegmentDraft] = useState<SegmentationInput>({ ...segmentation });
  const [courseSource, setCourseSource] = useState<'starter' | 'strava' | 'upload'>('starter');
  useEffect(() => { dialog.current?.showModal(); return () => dialog.current?.close(); }, []);

  async function submitRider(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    try {
      const form = new FormData(event.currentTarget);
      const bike = BIKE_OPTIONS.find(item => item.value === form.get('bike_type'));
      if (!bike) throw new Error('Choose a valid bike type.');
      const next = await previewManualRider({
        height_m: Number(form.get('height_m')),
        weight_kg: Number(form.get('weight_kg')),
        bike_type: bike.value,
        bike_mass_kg: Number(form.get('bike_mass_kg')),
        position: String(form.get('position')),
        crr: Number(form.get('crr')),
        critical_power_w: Number(form.get('critical_power_w')),
        w_prime_j: Number(form.get('w_prime_kj')) * 1000,
      });
      await onApplyRider(next);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : cause instanceof Error ? cause.message : 'The rider could not be applied.');
    }
  }

  async function submitCourse() {
    setError('');
    try {
      await onApplyCourse(selectedSlug);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The course could not be loaded.');
    }
  }

  async function submitSegmentation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    try {
      const summary = await previewSegmentation(course.slug, segmentDraft);
      await onApplySegmentation(segmentDraft, summary);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : cause instanceof Error ? cause.message : 'The terrain preview could not be applied.');
    }
  }

  return <dialog ref={dialog} className="preview-drawer product-drawer" onCancel={event => { event.preventDefault(); onClose(); }} onClick={event => { if (event.target === event.currentTarget) onClose(); }} aria-labelledby="product-drawer-title">
    <div className="drawer-inner">
      <header className="drawer-header"><span className="eyebrow">Pace Yourself / {drawer}</span><button className="icon-button" aria-label="Close panel" onClick={onClose}><Icon name="close" size={20} /></button></header>
      {error && <p className="form-error" role="alert">{error}</p>}
      {drawer === 'course' && <>
        <div className="course-drawer-heading">
          <span className="eyebrow">COURSE LIBRARY</span>
          <h2 id="product-drawer-title">Where are we riding?</h2>
          <p className="drawer-lede">Choose a starter route, import a Strava segment, or bring your own course file.</p>
        </div>
        <div className="course-source-tabs" role="tablist" aria-label="Course source">
          <button role="tab" aria-selected={courseSource === 'starter'} onClick={() => setCourseSource('starter')}><Icon name="mountain" size={15} />Starter courses</button>
          <button role="tab" aria-selected={courseSource === 'strava'} onClick={() => setCourseSource('strava')}><span className="source-strava-mark">S</span>Strava segment</button>
          <button role="tab" aria-selected={courseSource === 'upload'} onClick={() => setCourseSource('upload')}><Icon name="download" size={15} />Upload CSV</button>
        </div>
        {courseSource === 'starter' && <div className="course-options">
          {courses.map((item, index) => <button className={`course-option ${selectedSlug === item.slug ? 'selected' : ''}`} key={item.slug} aria-pressed={selectedSlug === item.slug} onClick={() => setSelectedSlug(item.slug)}>
            <div className="course-option-top"><span className="eyebrow">{item.location}</span>{selectedSlug === item.slug && <Icon name="check" size={18} />}</div>
            <h3>{item.name}</h3><p>{item.description}</p>
            <div className="course-option-bottom"><span>{(item.distance_m / 1000).toFixed(1)} km · {item.elevation_gain_m.toFixed(0)} m up</span><MiniProfile variant={index % 3} /></div>
            <span className="source-provenance">{item.elevation_source} · {item.is_virtual ? 'schematic' : 'real route geometry'}</span>
          </button>)}
        </div>}
        {courseSource === 'strava' && <div className="course-source-panel strava-source-panel">
          <div className="strava-source-header"><span className="source-strava-mark large">S</span><div><h3>Use a real Strava segment</h3><p>Fetch the exact segment geometry for a segment you can access.</p></div></div>
          <div className="source-gate">
            <strong>Connect Strava to continue</strong>
            <p>The React OAuth/session boundary is the next workstream. Until then, this clearly shows where segment import belongs without pretending it is connected.</p>
            <ol>
              <li>Connect your Strava account</li>
              <li>Paste a segment ID</li>
              <li>Explicitly fetch and save the private course</li>
            </ol>
          </div>
          <label className="disabled-segment-field">Strava segment ID<input type="text" placeholder="e.g. 1532085" disabled /></label>
          <button className="strava-connect-button" disabled>Connect with Strava <span>Not connected in this build</span></button>
          <button className="primary-button drawer-submit" disabled>Fetch segment</button>
        </div>}
        {courseSource === 'upload' && <div className="course-source-panel upload-source-panel">
          <div className="upload-dropzone"><Icon name="download" size={26} /><h3>Bring your own course</h3><p>CSV files with latitude, longitude, and elevation will be supported here.</p><span>Coming after the Strava/session boundary</span></div>
          <p className="drawer-hint"><Icon name="info" size={15} />Starter courses are processed today. Uploads remain a planned source so the UI does not silently accept a file it cannot save or optimize.</p>
        </div>}
        {courseSource === 'starter' && <button className="primary-button drawer-submit" disabled={busy === 'course'} onClick={() => void submitCourse()}>{busy === 'course' ? 'Loading course…' : 'Use this course'} <Icon name="arrow" size={16} /></button>}
      </>}
      {drawer === 'rider' && <>
        <h2 id="product-drawer-title">Your rider profile.</h2>
        <p className="drawer-lede">Manual physics inputs only. Apply sends one validation request; editing fields does not fetch Strava or change the visible course.</p>
        <form onSubmit={submitRider}>
          <div className="rider-form-grid">
            <label>Height<span className="input-unit"><input name="height_m" type="number" min="1.4" max="2.2" step=".01" defaultValue={riderDraft.height_m} required /><span>m</span></span></label>
            <label>Body weight<span className="input-unit"><input name="weight_kg" type="number" min="35" max="160" step=".5" defaultValue={riderDraft.weight_kg} required /><span>kg</span></span></label>
          </div>
          <label className="bike-select-label">Bike<select name="bike_type" value={riderDraft.bike_type} onChange={event => {
            const bike = BIKE_OPTIONS.find(item => item.value === event.target.value as BikeType)!;
            setRiderDraft(current => ({
              ...current, bike_type: bike.value, bike_mass_kg: bike.mass,
              crr: bike.crr, position: bike.positions[0],
            }));
          }}>{BIKE_OPTIONS.map(item => <option value={item.value} key={item.value}>{item.label}</option>)}</select></label>
          <div className="rider-form-grid">
            <label>Position<select className="full-select" name="position" value={riderDraft.position} onChange={event => setRiderDraft(current => ({ ...current, position: event.target.value }))}>{BIKE_OPTIONS.find(item => item.value === riderDraft.bike_type)?.positions.map(position => <option key={position}>{position}</option>)}</select></label>
            <label>Bike mass<span className="input-unit"><input name="bike_mass_kg" type="number" min="4" max="30" step=".5" value={riderDraft.bike_mass_kg} onChange={event => setRiderDraft(current => ({ ...current, bike_mass_kg: Number(event.target.value) }))} required /><span>kg</span></span></label>
          </div>
          <div className="rider-form-grid">
            <label>Rolling resistance<span className="input-unit"><input name="crr" type="number" min=".0005" max=".03" step=".0005" value={riderDraft.crr} onChange={event => setRiderDraft(current => ({ ...current, crr: Number(event.target.value) }))} required /><span>Crr</span></span></label>
            <label>Critical power<span className="input-unit"><input name="critical_power_w" type="number" min="50" max="800" step="5" defaultValue={riderDraft.critical_power_w} required /><span>W</span></span></label>
          </div>
          <label className="bike-select-label">W′ capacity<span className="input-unit"><input name="w_prime_kj" type="number" min="1" max="100" step=".5" defaultValue={riderDraft.w_prime_j / 1000} required /><span>kJ</span></span></label>
          <p className="drawer-hint"><Icon name="info" size={15} />The server validates this snapshot and applies the existing bike/position CdA baseline scaled to height. No Rider lookup or Strava operation occurs.</p>
          <button className="primary-button drawer-submit" type="submit">Validate & apply rider <Icon name="arrow" size={16} /></button>
        </form>
      </>}
      {drawer === 'segment' && <>
        <h2 id="product-drawer-title">Course segmentation.</h2>
        <p className="drawer-lede">Choose how the optimizer groups the course: by terrain, equal distance, or recurring course-direction patterns.</p>
        <form onSubmit={submitSegmentation}>
          <label className="bike-select-label">Method<select value={segmentDraft.method} onChange={event => setSegmentDraft(current => ({ ...current, method: event.target.value as SegmentationInput['method'] }))}>
            <option value="terrain">Terrain grouping</option>
            <option value="equal">Equal-distance sections</option>
            <option value="clustering">Recurring-pattern clustering</option>
          </select></label>
          {segmentDraft.method === 'terrain' && <div className="rider-form-grid">
            <label>Flat threshold<span className="input-unit"><input type="number" min=".5" max="14" step=".5" value={segmentDraft.flat_threshold} onChange={event => setSegmentDraft(current => ({ ...current, flat_threshold: Number(event.target.value) }))} required /><span>%</span></span></label>
            <label>Steep threshold<span className="input-unit"><input type="number" min="1" max="25" step=".5" value={segmentDraft.steep_threshold} onChange={event => setSegmentDraft(current => ({ ...current, steep_threshold: Number(event.target.value) }))} required /><span>%</span></span></label>
          </div>}
          {segmentDraft.method === 'equal' && <label className="bike-select-label">Sections<span className="input-unit"><input type="number" min="2" max="30" step="1" value={segmentDraft.n_segments} onChange={event => setSegmentDraft(current => ({ ...current, n_segments: Number(event.target.value) }))} required /><span>segments</span></span></label>}
          {segmentDraft.method === 'clustering' && <>
            <div className="rider-form-grid">
              <label>Terrain types<span className="input-unit"><input type="number" min="2" max="8" step="1" value={segmentDraft.max_clusters} onChange={event => setSegmentDraft(current => ({ ...current, max_clusters: Number(event.target.value) }))} required /><span>types</span></span></label>
              <label>Bearing influence<span className="input-unit"><input type="number" min="0" max=".75" step=".05" value={segmentDraft.bearing_weight} onChange={event => {
                const bearing = Number(event.target.value);
                setSegmentDraft(current => ({ ...current, bearing_weight: bearing, gradient_weight: 1 - bearing }));
              }} required /><span>share</span></span></label>
            </div>
            <label className="bike-select-label">Smoothing distance<span className="input-unit"><input type="number" min="25" max="1000" step="25" value={segmentDraft.smoothing_distance_m} onChange={event => setSegmentDraft(current => ({ ...current, smoothing_distance_m: Number(event.target.value) }))} required /><span>m</span></span></label>
          </>}
          <label className="bike-select-label">Minimum section<span className="input-unit"><input type="number" min="0" max="2000" step="25" value={segmentDraft.min_segment_distance_m} onChange={event => setSegmentDraft(current => ({ ...current, min_segment_distance_m: Number(event.target.value) }))} required /><span>m</span></span></label>
          <div className="segmentation-summary">
            <span>Currently applied</span>
            <strong>{segmentationSummary.segment_count} segment groups · {segmentationSummary.occurrence_count} sections</strong>
            <span>{segmentationSummary.segments.map(segment => `${segment.terrain} ${segment.distance_m.toFixed(0)}m`).slice(0, 3).join(' · ')}{segmentationSummary.occurrence_count > 3 ? ' · …' : ''}</span>
          </div>
          <button className="primary-button drawer-submit" type="submit">Preview & apply segmentation <Icon name="arrow" size={16} /></button>
        </form>
      </>}
      {drawer === 'details' && <>
        <h2 id="product-drawer-title">Real inputs.<br /><em>A real model result.</em></h2>
        <p className="drawer-lede">The local React/FastAPI path now runs the same Python optimizer and detailed simulator used by Streamlit.</p>
        <div className="detail-block"><h3>Connected</h3><p>Course catalog and geometry, explicit segmentation preview/apply, manual rider validation, guest-scoped optimization jobs, constant and terrain-aware simulations, result moments, target watts, elapsed times and W′.</p></div>
        <div className="detail-block"><h3>Still pending</h3><p>Durable job restart, authenticated persistence, uploads, the shared database library, Strava, and account privacy controls.</p></div>
        <div className="detail-block"><h3>Local job boundary</h3><p>Jobs currently live in one bounded in-process worker and are scoped to the guest cookie. They survive component changes, but not an API restart.</p></div>
        <a className="text-button" href="?design=1#courseroom">Review the synthetic design prototype <Icon name="arrow" size={13} /></a>
      </>}
    </div>
  </dialog>;
}

function AppLoading() {
  return <div className="product-app product-loading"><Brand /><div className="loading-layout"><div className="loading-map"><span>Loading real starter-course geometry…</span><i /><i /><i /></div><div className="loading-briefing"><span>Preparing your course workspace</span><i /><i /><i /></div></div></div>;
}

function AppFailure({ message, onRetry }: { message: string; onRetry: () => void }) {
  return <div className="product-app product-failure"><Brand /><div><Icon name="info" size={35} /><h1>The course workspace<br />could not start.</h1><p>{message}</p><button className="primary-button" onClick={onRetry}>Try again <Icon name="arrow" size={16} /></button><p className="failure-hint">Confirm FastAPI is running on port 8000 and Vite can proxy `/api` to it. No synthetic course replaced the failed request.</p></div></div>;
}

function riderInput(rider: ManualRiderPreview): ManualRiderInput {
  return {
    height_m: rider.height_m,
    weight_kg: rider.weight_kg,
    bike_type: rider.bike_type,
    bike_mass_kg: rider.bike_mass_kg,
    position: rider.position,
    crr: rider.crr,
    critical_power_w: rider.critical_power_w,
    w_prime_j: rider.w_prime_j,
  };
}

function ridersEqual(left: ManualRiderPreview, right: ManualRiderPreview): boolean {
  return (Object.keys(riderInput(left)) as (keyof ManualRiderInput)[])
    .every(key => riderInput(left)[key] === riderInput(right)[key]);
}

function segmentationMatchesResult(
  input: SegmentationInput,
  summary: SegmentationSummary,
): boolean {
  return (Object.keys(input) as (keyof SegmentationInput)[])
    .every(key => Number.isFinite(Number(input[key]))
      ? Math.abs(Number(input[key]) - Number(summary.params[key])) < 0.0001
      : input[key] === summary.params[key]);
}
