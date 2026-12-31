import { useCallback, useEffect, useMemo, useState } from "react";
import { CourseAtlas } from "./CourseAtlas";
import { CourseMap } from "./CourseMap";
import { ElevationDock } from "./ElevationDock";
import { getSession, getStarterCourse, getStarterCourses } from "./api/client";
import type { SessionResponse, StarterCourseDetail } from "./domain";
import { formatDistance, formatElevation, nearestPointIndex } from "./domain";
import "leaflet/dist/leaflet.css";
import "./styles.css";

const DEFAULT_COURSE = "mercer-island-loop-ccw";
const STEPS = ["Course", "Segmentation", "Rider", "Plan"];

interface LoadedWorkspace {
  session: SessionResponse;
  courses: StarterCourseDetail[];
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "The course workspace could not load.";
}

export default function App() {
  const [workspace, setWorkspace] = useState<LoadedWorkspace | null>(null);
  const [selectedSlug, setSelectedSlug] = useState(DEFAULT_COURSE);
  const [selectedPointIndex, setSelectedPointIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loadAttempt, setLoadAttempt] = useState(0);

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
    setSelectedSlug(slug);
    setSelectedPointIndex(nearestPointIndex(nextCourse.points, 0.35));
  }, [workspace]);

  useEffect(() => {
    if (!selectedCourse) return;
    setSelectedPointIndex(nearestPointIndex(selectedCourse.points, 0.35));
  }, [selectedCourse]);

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
      <section className="map-stage" aria-label="Course workspace">
        <CourseMap
          course={selectedCourse}
          selectedPointIndex={selectedPointIndex}
          onSelectPoint={setSelectedPointIndex}
        />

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
                  className={index === 0 ? "active" : ""}
                  aria-current={index === 0 ? "step" : undefined}
                  aria-disabled={index !== 0}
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

        <article className="course-card">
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
              <small>Geometry and elevation loaded from the production starter data.</small>
            </div>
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
        </article>

        <div className="map-context">
          <strong>{selectedCourse.is_loop ? "Loop course · start and finish align" : "Follow the course direction"}</strong>
          <span>Click the route or scrub the elevation profile to inspect the course.</span>
        </div>
      </section>

      <ElevationDock
        course={selectedCourse}
        selectedPointIndex={selectedPointIndex}
        onSelectPoint={setSelectedPointIndex}
      />

      <section className="mobile-atlas" aria-labelledby="mobile-atlas-title">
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
      </section>
    </main>
  );
}
