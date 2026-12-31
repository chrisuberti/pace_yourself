import type { StarterCourseDetail } from "./domain";
import { compactCourseName, routePath } from "./domain";

interface CourseAtlasProps {
  courses: StarterCourseDetail[];
  selectedSlug: string;
  onSelect: (slug: string) => void;
  label: string;
  className?: string;
}

export function CourseAtlas({
  courses,
  selectedSlug,
  onSelect,
  label,
  className = "",
}: CourseAtlasProps) {
  return (
    <div
      className={`course-atlas ${className}`.trim()}
      role="group"
      aria-label={label}
    >
      {courses.map((course) => (
        <button
          className="course-postcard"
          key={course.slug}
          type="button"
          aria-pressed={course.slug === selectedSlug}
          onClick={() => onSelect(course.slug)}
        >
          <svg viewBox="0 0 132 72" preserveAspectRatio="none" aria-hidden="true">
            <path className="postcard-shadow" d={routePath(course.points, 132, 72)} />
            <path className="postcard-route" d={routePath(course.points, 132, 72)} />
          </svg>
          <span>
            <strong>{compactCourseName(course.name)}</strong>
            <small>{(course.distance_m / 1000).toFixed(1)} km</small>
          </span>
        </button>
      ))}
    </div>
  );
}
