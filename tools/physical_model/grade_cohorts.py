"""Freeze and replay local grade-quality cohorts without fetching or fitting."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.optimization import CourseOptimizer
from app.physical_model_evaluation import (
    build_activity_stream_frame,
    preprocess_activity_grade,
    replay_recorded_power_dynamic,
    replay_recorded_power_steady_state,
)
from tools.physical_model.evaluate_activity_streams import _load_streams


KEYS = ["activity_id", "segment_number"]
WINDOWS_M = (20, 40, 75, 100)
MODEL_ASSUMPTIONS = {
    "mass": 88.5, "cda": 0.32, "crr": 0.004,
    "rotational_mass": 1.5, "integration_time_step": 0.25,
}
ANNOTATION_VALUES = {
    "weather_cohort": {"calm", "moderate", "adverse", "unknown"},
    "surface_cohort": {
        "paved", "rough_paved", "gravel", "trail", "mixed", "unknown"},
    "confidence": {"high", "medium", "low", "unknown"},
}
REPO = Path(__file__).resolve().parents[2]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _outside_repo(path: Path) -> Path:
    path = path.resolve()
    if path == REPO or REPO in path.parents:
        raise ValueError("Athlete datasets and reports must stay outside the repository")
    return path


def _unique_keys(frame: pd.DataFrame, label: str) -> None:
    if frame[KEYS].isna().any().any() or frame.duplicated(KEYS).any():
        raise ValueError(f"{label} must have unique non-null segment keys")


def validate_annotations(
    annotations: pd.DataFrame, cohorts: pd.DataFrame,
) -> pd.DataFrame:
    """Require one explicit, auditable annotation per locked segment."""
    required = KEYS + list(ANNOTATION_VALUES) + ["annotation_source", "notes"]
    missing = sorted(set(required).difference(annotations.columns))
    if missing:
        raise ValueError(f"Missing annotation columns: {', '.join(missing)}")
    _unique_keys(annotations, "Annotations")
    membership = cohorts[KEYS].merge(
        annotations[KEYS], on=KEYS, how="outer", indicator=True)
    if membership["_merge"].ne("both").any():
        raise ValueError("Annotations must match locked segment membership exactly")
    for column, allowed in ANNOTATION_VALUES.items():
        if not annotations[column].isin(allowed).all():
            raise ValueError(f"Invalid annotation {column}; allowed: {sorted(allowed)}")
    if annotations["annotation_source"].fillna("").str.strip().eq("").any():
        raise ValueError("Every annotation requires an annotation_source")
    known = annotations[["weather_cohort", "surface_cohort"]].ne("unknown").any(axis=1)
    if (
        annotations.loc[known, "confidence"].eq("unknown").any()
        or annotations.loc[known, "annotation_source"].eq("unannotated").any()
    ):
        raise ValueError("Known cohorts require a source and explicit confidence")
    return annotations[required].copy()


def _route_cells(samples: pd.DataFrame) -> set[tuple[int, int]]:
    coordinates = np.asarray(samples["latlng"].tolist(), dtype=float)
    if (
        coordinates.shape != (len(samples), 2)
        or not np.isfinite(coordinates).all()
        or (np.abs(coordinates[:, 0]) > 90).any()
        or (np.abs(coordinates[:, 1]) > 180).any()
    ):
        raise ValueError("Route grouping requires valid aligned GPS coordinates")
    return set(map(tuple, np.floor(coordinates * 100).astype(int)))


def group_routes(
    routes: dict[int, set[tuple[int, int]]],
) -> pd.DataFrame:
    """Conservatively keep similar coarse GPS footprints in the same split.

    Connected components also group transitive matches. This is a reviewable
    leakage precaution, not map matching or proof that two routes are identical.
    """
    parents = {activity_id: activity_id for activity_id in routes}

    def root(activity_id: int) -> int:
        while parents[activity_id] != activity_id:
            activity_id = parents[activity_id]
        return activity_id

    ids = sorted(routes)
    for offset, left in enumerate(ids):
        if not routes[left]:
            raise ValueError("Empty route footprint cannot establish a split")
        for right in ids[offset + 1:]:
            overlap = len(routes[left] & routes[right])
            smaller = min(len(routes[left]), len(routes[right]))
            larger = max(len(routes[left]), len(routes[right]))
            if (
                overlap / len(routes[left] | routes[right]) >= 0.75
                or (overlap / smaller >= 0.9 and smaller / larger >= 0.6)
            ):
                a, b = root(left), root(right)
                parents[max(a, b)] = min(a, b)
    return pd.DataFrame([
        {"activity_id": key, "route_group": f"route-{root(key)}"}
        for key in ids
    ])


def assign_splits(groups: pd.DataFrame) -> pd.DataFrame:
    """Freeze whole route groups into a deterministic 60/20/20 partition."""
    if groups["activity_id"].isna().any() or groups["activity_id"].duplicated().any():
        raise ValueError("Route groups require one row per activity")
    if groups["route_group"].fillna("").str.strip().eq("").any():
        raise ValueError("Route group labels cannot be empty")
    labels = sorted(
        groups["route_group"].unique(),
        key=lambda label: hashlib.sha256(label.encode("utf-8")).hexdigest(),
    )
    train_count = max(1, int(len(labels) * 0.6))
    validation_count = max(1, int(len(labels) * 0.2)) if len(labels) >= 3 else 0
    split = {
        label: (
            "training" if rank < train_count else
            "validation" if rank < train_count + validation_count else "holdout"
        )
        for rank, label in enumerate(labels)
    }
    return groups.assign(split=groups["route_group"].map(split))


def lock_cohorts(
    segments_path: Path, moderate_path: Path, stress_path: Path,
    archive_path: Path, checksums_path: Path, output: Path,
    *, route_groups_path: Path | None = None,
) -> None:
    output = _outside_repo(output)
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite locked cohort directory: {output}")
    segments = pd.read_csv(segments_path)
    moderate = pd.read_csv(moderate_path)
    preserved_stress = pd.read_csv(stress_path)
    for frame, label in (
        (segments, "Segments"), (moderate, "Moderate cohort"),
        (preserved_stress, "Stress examples"),
    ):
        _unique_keys(frame, label)
    stress = segments.loc[
        segments["grade_std_percent"].gt(6)
        & segments["distance_m"].ge(1500)
        & segments["duration_s"].ge(180)
    ].sort_values(
        ["grade_std_percent"] + KEYS, ascending=[False, True, True]
    ).head(60)
    stress_keys = pd.concat(
        [preserved_stress[KEYS], stress[KEYS]], ignore_index=True
    ).drop_duplicates()
    members = pd.concat([
        moderate[KEYS].assign(cohort="moderate"),
        stress_keys.assign(cohort="sensor_stress"),
    ], ignore_index=True)
    _unique_keys(members, "Disjoint cohorts")
    cohorts = members.merge(
        segments, on=KEYS, how="left", validate="one_to_one", indicator=True)
    if cohorts["_merge"].ne("both").any():
        raise ValueError("A preserved cohort segment is absent from the clean catalog")
    cohorts = cohorts.drop(columns="_merge")
    archive = pd.read_csv(archive_path)
    archive = archive.loc[archive["status"].eq("completed")].copy()
    if archive["activity_id"].duplicated().any():
        raise ValueError("Archive activity IDs must be unique")
    if not set(cohorts["activity_id"]).issubset(set(archive["activity_id"])):
        raise ValueError("Cohort activity is absent from the completed archive")
    checksums = {}
    for line in checksums_path.read_text().splitlines():
        digest, filename = line.split(maxsplit=1)
        name = Path(filename.lstrip("*")).name
        if name in checksums:
            raise ValueError(f"Duplicate stream checksum: {name}")
        checksums[name] = digest
    routes = {}
    digests = []
    for activity in archive.itertuples(index=False):
        path = Path(activity.raw_stream_path)
        actual = _sha256(path)
        if checksums.get(path.name) != actual:
            raise ValueError(f"Raw stream checksum mismatch: {path.name}")
        digests.append(actual)
        routes[int(activity.activity_id)] = _route_cells(
            build_activity_stream_frame(_load_streams(path)))
    archive["raw_stream_sha256"] = digests
    if route_groups_path is None:
        groups = group_routes(routes)
    else:
        groups = pd.read_csv(route_groups_path)[["activity_id", "route_group"]]
        if set(groups["activity_id"]) != set(routes):
            raise ValueError("Manual route groups must cover every archived activity")
    groups = assign_splits(groups)
    cohorts = cohorts.merge(groups, on="activity_id", validate="many_to_one")
    annotations = cohorts[KEYS].copy()
    for column in ANNOTATION_VALUES:
        annotations[column] = "unknown"
    annotations["annotation_source"] = "unannotated"
    annotations["notes"] = ""
    output.mkdir(parents=True)
    cohorts.to_csv(output / "cohorts.csv", index=False)
    groups.to_csv(output / "route_groups.csv", index=False)
    archive.to_csv(output / "archive.csv", index=False)
    annotations.to_csv(output / "annotations.csv", index=False)
    shutil.copyfile(moderate_path, output / "moderate_source.csv")
    shutil.copyfile(stress_path, output / "stress_source.csv")
    sources = [segments_path, moderate_path, stress_path, archive_path, checksums_path]
    if route_groups_path is not None:
        sources.append(route_groups_path)
    manifest = {
        "schema_version": 1,
        "selection": {
            "moderate": "Exact supplied membership, unchanged",
            "sensor_stress": (
                "Preserved examples plus top 60 raw grade SD >6%, >=1500m, "
                ">=180s; ties by activity and segment; no model-outcome selection"),
        },
        "route_grouping": (
            "manual" if route_groups_path else
            "0.01-degree GPS cells; Jaccard >=0.75 or containment >=0.9 "
            "with size ratio >=0.6; transitive components; review required"
        ),
        "split_policy": "Whole activity/route groups, hash-ordered 60/20/20; no sample splits",
        "sources": {str(path.resolve()): _sha256(path) for path in sources},
        "files": {
            name: _sha256(output / name) for name in (
                "cohorts.csv", "route_groups.csv", "archive.csv",
                "moderate_source.csv", "stress_source.csv",
            )
        },
    }
    (output / "lock.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Locked {len(cohorts)} segments; splits: "
          f"{cohorts.groupby(['cohort', 'split']).size().to_dict()}", flush=True)


def load_lock(directory: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    manifest = json.loads((directory / "lock.json").read_text())
    if manifest["schema_version"] != 1:
        raise ValueError("Unsupported cohort lock schema")
    for name, digest in manifest["files"].items():
        if _sha256(directory / name) != digest:
            raise ValueError(f"Locked file checksum mismatch: {name}")
    return pd.read_csv(directory / "cohorts.csv"), pd.read_csv(directory / "archive.csv")


def activity_weighted_metrics(results: pd.DataFrame) -> pd.DataFrame:
    """Give each activity equal weight, also within each context stratum."""
    dimensions = [
        "cohort", "split", "weather_cohort", "surface_cohort", "variant", "model",
    ]
    values = [
        "speed_mae_mps", "absolute_time_error_s", "distance_coverage",
        "failed_samples", "powered_speed_mae_mps", "absolute_time_error_percent",
    ]
    per_activity = results.groupby(dimensions + ["activity_id"])[values].mean()
    summary = per_activity.groupby(dimensions).mean().reset_index()
    counts = per_activity.groupby(dimensions).size().rename("activities").reset_index()
    return summary.merge(counts, on=dimensions, validate="one_to_one")


def compare_windows(results: pd.DataFrame) -> pd.DataFrame:
    """Report development gates within splits and weather/surface strata.

    Material regression means >2% (or 0.02 m/s) speed MAE, >0.5 percentage
    points absolute time error, >0.5 points lost coverage, or more failures.
    These are declared research gates, not permission to promote defaults.
    """
    summary = activity_weighted_metrics(results)
    summary = summary.loc[summary["model"].eq("dynamic")]
    keys = ["cohort", "split", "weather_cohort", "surface_cohort"]
    values = [
        "speed_mae_mps", "absolute_time_error_percent",
        "distance_coverage", "failed_samples",
    ]
    comparison = summary.loc[summary["variant"].ne("raw")].merge(
        summary.loc[summary["variant"].eq("raw"), keys + values],
        on=keys, suffixes=("", "_raw"), validate="many_to_one",
    )
    comparison["speed_preserved"] = comparison["speed_mae_mps"].le(
        comparison["speed_mae_mps_raw"]
        + np.maximum(0.02, comparison["speed_mae_mps_raw"] * 0.02))
    comparison["time_preserved"] = comparison["absolute_time_error_percent"].le(
        comparison["absolute_time_error_percent_raw"] + 0.5)
    comparison["coverage_preserved"] = comparison["distance_coverage"].ge(
        comparison["distance_coverage_raw"] - 0.005)
    comparison["failures_preserved"] = comparison["failed_samples"].le(
        comparison["failed_samples_raw"])
    comparison["passes_non_regression"] = comparison[[
        "speed_preserved", "time_preserved", "coverage_preserved", "failures_preserved",
    ]].all(axis=1)
    comparison["speed_improved"] = comparison["speed_mae_mps"].lt(
        comparison["speed_mae_mps_raw"])
    return comparison


def evaluate_cohorts(directory: Path, annotations_path: Path, output: Path) -> None:
    output = _outside_repo(output)
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite an experiment: {output}")
    cohorts, archive = load_lock(directory)
    annotations = validate_annotations(pd.read_csv(annotations_path), cohorts)
    cohorts = cohorts.merge(annotations, on=KEYS, validate="one_to_one")
    # Holdout stays unopened; window comparisons are development evidence only.
    development = cohorts.loc[cohorts["split"].ne("holdout")]
    if development.empty:
        raise ValueError("No development segments; review locked route-group partition")
    optimizer = CourseOptimizer(critical_power=250, w_prime=20000, **MODEL_ASSUMPTIONS)
    output.mkdir(parents=True)
    annotations.to_csv(output / "annotations_snapshot.csv", index=False)
    rows = []
    diagnostics = []
    archive = archive.set_index("activity_id")
    for activity_id, members in development.groupby("activity_id", sort=True):
        activity = archive.loc[activity_id]
        path = Path(activity["raw_stream_path"])
        if _sha256(path) != activity["raw_stream_sha256"]:
            raise ValueError(f"Raw stream checksum mismatch: {path.name}")
        frame = build_activity_stream_frame(_load_streams(path))
        variants = {"raw": frame}
        variants.update({
            f"{window}m": preprocess_activity_grade(frame, window_m=window)
            for window in WINDOWS_M
        })
        for member in members.to_dict("records"):
            start, end = int(member["start_index"]), int(member["end_index"])
            if not 0 <= start < end < len(frame):
                raise ValueError("Locked segment indices do not match archived samples")
            observed = frame.iloc[start:end + 1]
            if (
                not np.isclose(
                    observed["distance"].iloc[-1] - observed["distance"].iloc[0],
                    member["distance_m"], atol=0.01, rtol=0)
                or not np.isclose(
                    observed["time"].iloc[-1] - observed["time"].iloc[0],
                    member["duration_s"], atol=0.01, rtol=0)
            ):
                raise ValueError("Locked segment distance/time disagrees with raw archive")
            for variant, prepared in variants.items():
                chunk = prepared.iloc[start:end + 1].copy().reset_index(drop=True)
                if variant != "raw":
                    chunk["grade_smooth"] = chunk["grade_corrected_percent"]
                    diagnostics.append({
                        **{key: member[key] for key in KEYS}, "variant": variant,
                        "raw_grade_peak_percent": chunk["grade_smooth_raw"].abs().max(),
                        "corrected_grade_peak_percent": chunk["grade_smooth"].abs().max(),
                        "corrected_fraction": chunk["grade_smooth"].notna().mean(),
                        **{
                            name: int(chunk[name].sum())
                            for name in chunk if name.startswith("flag_")
                        },
                    })
                for model, replay_function in (
                    ("steady", replay_recorded_power_steady_state),
                    ("dynamic", replay_recorded_power_dynamic),
                ):
                    replay, summary = replay_function(optimizer, chunk)
                    powered = (
                        replay["evaluation_status"].eq("eligible")
                        & replay["watts"].gt(0)
                    )
                    rows.append({
                        **member, "variant": variant, "model": model, **summary,
                        "absolute_time_error_s": abs(summary["signed_time_error_s"]),
                        "absolute_time_error_percent": (
                            100 * abs(summary["signed_time_error_s"])
                            / summary["modeled_observed_time_s"]
                            if summary["modeled_observed_time_s"] > 0 else np.nan
                        ),
                        "powered_speed_mae_mps": (
                            replay.loc[powered, "predicted_speed"]
                            - replay.loc[powered, "velocity_smooth"]
                        ).abs().mean(),
                    })
        pd.DataFrame(rows).to_csv(output / "segment_metrics.csv", index=False)
        print(f"Replayed {len(rows) // 10}/{len(development)} segments", flush=True)
    results = pd.DataFrame(rows)
    activity_weighted_metrics(results).to_csv(
        output / "stratified_metrics.csv", index=False)
    compare_windows(results).to_csv(output / "window_comparisons.csv", index=False)
    pd.DataFrame(diagnostics).to_csv(output / "grade_diagnostics.csv", index=False)
    from tools.physical_model.grade_report import write_report

    write_report(results, archive, optimizer, output)
    provenance = {
        "lock_sha256": _sha256(directory / "lock.json"),
        "annotations_sha256": _sha256(output / "annotations_snapshot.csv"),
        "assumptions": MODEL_ASSUMPTIONS,
        "windows_m": WINDOWS_M,
        "holdout_segments_unopened": int(cohorts["split"].eq("holdout").sum()),
        "route_grouping": json.loads((directory / "lock.json").read_text())["route_grouping"],
        "runtime": {
            "python": sys.version,
            "packages": {
                name: version(name)
                for name in ("numpy", "pandas", "scipy", "matplotlib")
            },
        },
        "code_sha256": {
            name: _sha256(REPO / name) for name in (
                "app/course.py", "app/physical_model_evaluation.py",
                "app/grade.py",
                "app/optimization.py", "app/cycling_physics.py",
                "tools/physical_model/grade_cohorts.py",
                "tools/physical_model/grade_report.py",
            )
        },
    }
    (output / "experiment.json").write_text(json.dumps(provenance, indent=2) + "\n")
    checksums = [
        f"{_sha256(path)}  {path.relative_to(output)}"
        for path in sorted(output.iterdir()) if path.is_file()
    ]
    (output / "checksums.sha256").write_text("\n".join(checksums) + "\n")
    print(f"Local report: {output / 'index.html'}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    lock = commands.add_parser("lock")
    for name in ("segments", "moderate-cohort", "stress-examples", "archive-manifest",
                 "stream-checksums", "output-dir"):
        lock.add_argument(f"--{name}", type=Path, required=True)
    lock.add_argument("--route-groups", type=Path)
    evaluate = commands.add_parser("evaluate")
    evaluate.add_argument("--lock-dir", type=Path, required=True)
    evaluate.add_argument("--annotations", type=Path, required=True)
    evaluate.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "lock":
        lock_cohorts(
            args.segments, args.moderate_cohort, args.stress_examples,
            args.archive_manifest, args.stream_checksums, args.output_dir,
            route_groups_path=args.route_groups,
        )
    else:
        evaluate_cohorts(args.lock_dir, args.annotations, args.output_dir)


if __name__ == "__main__":
    main()
