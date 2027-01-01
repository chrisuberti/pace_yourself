import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CourseAtlas } from "./CourseAtlas";
import { CourseMap } from "./CourseMap";
import { ElevationDock } from "./ElevationDock";
import { PlanResults } from "./PlanResults";
import { WorkflowPanel } from "./WorkflowPanel";
import {
  getOptimizationJob,
  getSession,
  getStarterCourse,
  getStarterCourses,
  previewCourseSegmentation,
  previewManualRider,
  submitOptimization,
  uploadCourse,
} from "./api/client";
import type {
  CourseDetail,
  ManualRiderInput,
  ManualRiderPreview,
  OptimizationJob,
  RacePlanResult,
  SegmentationInput,
  SegmentationSummary,
  SessionResponse,
} from "./domain";
import {
  DEFAULT_RIDER,
  DEFAULT_SEGMENTATION,
  formatDistance,
  formatElevation,
  nearestPointIndex,
} from "./domain";
import "leaflet/dist/leaflet.css";
import "./styles.css";

const DEFAULT_COURSE = "mercer-island-loop-ccw";
const STEPS = ["Course", "Segmentation", "Rider", "Plan"];

interface LoadedWorkspace {
  session: SessionResponse;
  courses: CourseDetail[];
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "The course workspace could not load.";
}

export default function App() {
  const [workspace, setWorkspace] = useState<LoadedWorkspace | null>(null);
  const [selectedSlug, setSelectedSlug] = useState(DEFAULT_COURSE);
  const [selectedPointIndex, setSelectedPointIndex] = useState(0);
  const [activeStep, setActiveStep] = useState(0);
  const [segmentation, setSegmentation] = useState<SegmentationInput>({
    ...DEFAULT_SEGMENTATION,
  });
  const [segmentationSummary, setSegmentationSummary] =
    useState<SegmentationSummary | null>(null);
  const [rider, setRider] = useState<ManualRiderPreview>({ ...DEFAULT_RIDER });
  const [riderReady, setRiderReady] = useState(false);
  const [job, setJob] = useState<OptimizationJob | null>(null);
  const [result, setResult] = useState<RacePlanResult | null>(null);
  const [busy, setBusy] = useState<
    "segmentation" | "rider" | "optimization" | null
  >(null);
  const [workflowError, setWorkflowError] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const workflowGeneration = useRef(0);

  useEffect(() => {
    let active = true;
    setError(null);
    setWorkspace(null);

    async function loadWorkspace() {
      try {
        const [session, catalog] = await Promise.all([
          getSession(),
          getStarterCourses(),
        ]);
        const courses = await Promise.all(
          catalog.map((course) => getStarterCourse(course.slug)),
        );
        if (courses.length === 0) {
          throw new Error("No guest starter courses are available.");
        }
        if (!active) return;
        const preferredCourse = courses.find(
          (course) => course.slug === DEFAULT_COURSE,
        );
        setSelectedSlug(preferredCourse?.slug ?? courses[0]?.slug ?? "");
        setWorkspace({ session, courses });
      } catch (loadError) {
        if (active) setError(errorMessage(loadError));
      }
    }

    void loadWorkspace();
    return () => {
      active = false;
    };
  }, [loadAttempt]);

  const selectedCourse = useMemo(
    () => workspace?.courses.find((course) => course.slug === selectedSlug)
      ?? workspace?.courses[0]
      ?? null,
    [selectedSlug, workspace],
  );

  const selectCourse = useCallback((slug: string) => {
    const nextCourse = workspace?.courses.find((course) => course.slug === slug);
    if (!nextCourse) return;
    workflowGeneration.current += 1;
    setSelectedSlug(slug);
    setSelectedPointIndex(nearestPointIndex(nextCourse.points, 0.35));
    setActiveStep(0);
    setSegmentationSummary(null);
    setJob(null);
    setBusy(null);
    setResult(null);
    setWorkflowError(null);
    setUploadError(null);
  }, [workspace]);

  useEffect(() => {
    if (!selectedCourse) return;
    setSelectedPointIndex(nearestPointIndex(selectedCourse.points, 0.35));
  }, [selectedCourse]);

  useEffect(() => {
    if (!job || (job.status !== "queued" && job.status !== "running")) return;
    let active = true;
    const generation = workflowGeneration.current;
    const timer = window.setInterval(async () => {
      try {
        const next = await getOptimizationJob(job.job_id);
        if (!active || generation !== workflowGeneration.current) return;
        setJob(next);
        if (next.status === "succeeded" && next.result) {
          setResult(next.result);
          setBusy(null);
          window.clearInterval(timer);
        } else if (next.status === "failed") {
          setBusy(null);
          setWorkflowError(next.error ?? "The optimizer could not build this plan.");
          window.clearInterval(timer);
        }
      } catch (pollError) {
        if (!active || generation !== workflowGeneration.current) return;
        setBusy(null);
        setJob(null);
        setWorkflowError(errorMessage(pollError));
        window.clearInterval(timer);
      }
    }, 700);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [job]);

  const canNavigate = (step: number) => (
    step === 0
    || step === 1
    || (step === 2 && segmentationSummary !== null)
    || (step === 3 && segmentationSummary !== null && riderReady)
  );

  const navigate = (step: number) => {
    if (!canNavigate(step)) return;
    setWorkflowError(null);
    setActiveStep(step);
  };

  const applySegmentation = async (input: SegmentationInput) => {
    if (!selectedCourse) return;
    const generation = ++workflowGeneration.current;
    setJob(null);
    setResult(null);
    setBusy("segmentation");
    setWorkflowError(null);
    try {
      const next = await previewCourseSegmentation(selectedCourse, input);
      if (generation !== workflowGeneration.current) return;
      setSegmentation({ ...input });
      setSegmentationSummary(next);
      setJob(null);
      setResult(null);
      const firstSegment = next.segments[0];
      const pointIndex = firstSegment
        ? selectedCourse.points.findIndex(
          (point) => point.distance_m >= firstSegment.start_m,
        )
        : 0;
      setSelectedPointIndex(Math.max(0, pointIndex));
    } catch (previewError) {
      if (generation !== workflowGeneration.current) return;
      setWorkflowError(errorMessage(previewError));
    } finally {
      if (generation === workflowGeneration.current) setBusy(null);
    }
  };

  const saveRider = async (input: ManualRiderInput) => {
    const generation = ++workflowGeneration.current;
    setJob(null);
    setResult(null);
    setBusy("rider");
    setWorkflowError(null);
    try {
      const next = await previewManualRider(input);
      if (generation !== workflowGeneration.current) return;
      setRider(next);
      setRiderReady(true);
      setJob(null);
      setResult(null);
    } catch (previewError) {
      if (generation !== workflowGeneration.current) return;
      setWorkflowError(errorMessage(previewError));
    } finally {
      if (generation === workflowGeneration.current) setBusy(null);
    }
  };

  const optimize = async () => {
    if (!selectedCourse || !segmentationSummary || !riderReady) return;
    const generation = ++workflowGeneration.current;
    setBusy("optimization");
    setWorkflowError(null);
    try {
      const riderInput: ManualRiderInput = {
        height_m: rider.height_m,
        weight_kg: rider.weight_kg,
        bike_type: rider.bike_type,
        bike_mass_kg: rider.bike_mass_kg,
        position: rider.position,
        crr: rider.crr,
        critical_power_w: rider.critical_power_w,
        w_prime_j: rider.w_prime_j,
      };
      const next = await submitOptimization({
        course: selectedCourse,
        rider: riderInput,
        segmentation,
      });
      if (generation !== workflowGeneration.current) return;
      setJob(next);
      if (next.status === "succeeded" && next.result) {
        setResult(next.result);
        setBusy(null);
      } else if (next.status === "failed") {
        setResult(null);
        setBusy(null);
        setWorkflowError(next.error ?? "The optimizer could not build this plan.");
      } else {
        setResult(null);
      }
    } catch (optimizationError) {
      if (generation !== workflowGeneration.current) return;
      setBusy(null);
      setWorkflowError(errorMessage(optimizationError));
    }
  };

  const handleCourseUpload = async (
    file: File | undefined,
    input: HTMLInputElement,
  ) => {
    if (!file) return;
    setUploadError(null);
    if (file.size > 5_000_000) {
      setUploadError("CSV file is too large. Choose a file under 5 MB.");
      input.value = "";
      return;
    }
    setUploading(true);
    try {
      const name = file.name.replace(/\.csv$/i, "").trim() || "Uploaded course";
      const nextCourse = await uploadCourse(name, await file.text());
      workflowGeneration.current += 1;
      setWorkspace((current) => current
        ? { ...current, courses: [...current.courses, nextCourse] }
        : current);
      setSelectedSlug(nextCourse.slug);
      setSelectedPointIndex(nearestPointIndex(nextCourse.points, 0.35));
      setActiveStep(0);
      setSegmentationSummary(null);
      setJob(null);
      setBusy(null);
      setResult(null);
      setWorkflowError(null);
    } catch (uploadFailure) {
      setUploadError(errorMessage(uploadFailure));
    } finally {
      setUploading(false);
      input.value = "";
    }
  };

  if (error) {
    return (
      <main className="load-state load-state--error">
        <span className="brand-mark" aria-hidden="true" />
        <p className="eyebrow">Pace Yourself</p>
        <h1>The course room is temporarily unavailable.</h1>
        <p>{error}</p>
        <button type="button" onClick={() => setLoadAttempt((attempt) => attempt + 1)}>
          Try again
        </button>
      </main>
    );
  }

  if (!workspace || !selectedCourse) {
    return (
      <main className="load-state" aria-live="polite">
        <span className="loading-map" aria-hidden="true" />
        <p className="eyebrow">Pace Yourself</p>
        <h1>Opening the course room.</h1>
        <p>Loading real starter-course geometry and elevation…</p>
      </main>
    );
  }

  const guestMode = !workspace.session.authenticated;
  const atlasLabel = guestMode ? "Guest starter courses" : "Your courses";
  const modeLabel = guestMode ? "Guest preview" : "Your course room";

  return (
    <main className="app-shell">
      <section className={`map-stage step-${activeStep}`} aria-label="Course workspace">
        <div className="map-viewport">
          <CourseMap
            course={selectedCourse}
            selectedPointIndex={selectedPointIndex}
            onSelectPoint={setSelectedPointIndex}
            segmentation={segmentationSummary}
            result={result}
            hasRightPanel={activeStep > 0}
          />
        </div>

        <nav className="workflow-rail" aria-label="Race plan workflow">
          <a className="wordmark" href="/" aria-label="Pace Yourself home">
            <span className="brand-mark" aria-hidden="true" />
            <span>Pace Yourself</span>
          </a>
          <ol>
            {STEPS.map((step, index) => (
              <li key={step}>
                <button
                  type="button"
                  className={index === activeStep ? "active" : ""}
                  aria-current={index === activeStep ? "step" : undefined}
                  disabled={!canNavigate(index)}
                  onClick={() => navigate(index)}
                >
                  <span>{index + 1}</span>
                  {step}
                </button>
              </li>
            ))}
          </ol>
          <span className="mode-pill">
            <span aria-hidden="true" />
            {modeLabel}
          </span>
        </nav>

        {activeStep === 0 && <article className="course-card">
          <div className="card-kicker">
            <span>Course</span>
            <span className="course-index">
              {workspace.courses.findIndex(
                (course) => course.slug === selectedCourse.slug,
              ) + 1}
              /{workspace.courses.length}
            </span>
          </div>
          <h1>{selectedCourse.name}</h1>
          <p className="course-location">{selectedCourse.location}</p>
          <div className="course-facts" aria-label="Course summary">
            <span>{formatDistance(selectedCourse.distance_m)}</span>
            <span>↑ {formatElevation(selectedCourse.elevation_gain_m)}</span>
            <span>{selectedCourse.is_loop ? "Loop" : "Point to point"}</span>
          </div>
          <p className="course-description">{selectedCourse.description}</p>
          <div className="course-status">
            <span className="status-dot" aria-hidden="true" />
            <div>
              <strong>Course ready</strong>
              <small>
                {selectedCourse.elevation_source === "normalized"
                  ? "Normalized demonstration elevation; not measured terrain data."
                  : `Geometry and ${selectedCourse.elevation_source} elevation loaded.`}
              </small>
            </div>
          </div>
          <button className="course-continue" type="button" onClick={() => navigate(1)}>
            Segment this course <span aria-hidden="true">→</span>
          </button>
          <div className="course-upload">
            <label htmlFor="course-csv-upload">Upload a course CSV</label>
            <input
              id="course-csv-upload"
              type="file"
              accept=".csv,text/csv"
              disabled={uploading}
              onChange={(event) => {
                void handleCourseUpload(
                  event.currentTarget.files?.[0],
                  event.currentTarget,
                );
              }}
            />
            {uploading && <p role="status">Validating course CSV…</p>}
            {uploadError && <p role="alert">{uploadError}</p>}
            <small>Session-only · no account or database required.</small>
          </div>
          <div className="atlas-heading">
            <span>{atlasLabel}</span>
            <small>Choose a route</small>
          </div>
          <CourseAtlas
            courses={workspace.courses}
            selectedSlug={selectedCourse.slug}
            onSelect={selectCourse}
            label={atlasLabel}
            className="atlas-desktop"
          />
        </article>}

        <div className="map-context">
          <strong>{selectedCourse.is_loop ? "Loop course · start and finish align" : "Follow the course direction"}</strong>
          <span>Click the route or scrub the elevation profile to inspect the course.</span>
        </div>
        {activeStep > 0 && (
          <WorkflowPanel
            step={activeStep}
            segmentation={segmentation}
            segmentationSummary={segmentationSummary}
            rider={rider}
            riderReady={riderReady}
            job={job}
            result={result}
            busy={busy}
            error={workflowError}
            onPreviewSegmentation={applySegmentation}
            onSaveRider={saveRider}
            onOptimize={optimize}
            onNavigate={navigate}
          />
        )}
      </section>

      {!result && (
        <ElevationDock
          course={selectedCourse}
          selectedPointIndex={selectedPointIndex}
          onSelectPoint={setSelectedPointIndex}
          segmentation={segmentationSummary}
        />
      )}

      {result && (
        <PlanResults
          result={result}
          course={selectedCourse}
          selectedPointIndex={selectedPointIndex}
          onSelectPoint={setSelectedPointIndex}
          segmentation={segmentationSummary}
        />
      )}

      {activeStep === 0 && <section className="mobile-atlas" aria-labelledby="mobile-atlas-title">
        <div className="mobile-atlas-heading">
          <div>
            <span className="eyebrow" id="mobile-atlas-title">{atlasLabel}</span>
            <h2>Switch courses without losing the map.</h2>
          </div>
          <span>{workspace.courses.length} ready</span>
        </div>
        <CourseAtlas
          courses={workspace.courses}
          selectedSlug={selectedCourse.slug}
          onSelect={selectCourse}
          label={atlasLabel}
        />
      </section>}
    </main>
  );
}
