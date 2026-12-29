"""Distance-based elevation smoothing shared by courses and recorded replay."""

import numpy as np
import pandas as pd
from scipy.ndimage import median_filter
from scipy.signal import savgol_filter


def distance_elevation_profile(
    distance_m: np.ndarray,
    altitude_m: np.ndarray,
    *,
    window_m: float = 40.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Return smoothed elevation and interval grade (%) for one contiguous block.

    Duplicate distances share median elevation. Blocks shorter than 2 m return
    explicit unavailable values; callers decide whether to reject or report them.
    """
    if not np.isfinite(window_m) or not 4 <= window_m <= 1000:
        raise ValueError("Grade window must be finite and between 4 and 1000 m")
    distance = np.asarray(distance_m, dtype=float)
    altitude = np.asarray(altitude_m, dtype=float)
    if (
        distance.ndim != 1 or altitude.shape != distance.shape
        or not np.isfinite(distance).all() or not np.isfinite(altitude).all()
        or (np.diff(distance) < 0).any()
    ):
        raise ValueError("Grade requires aligned finite elevation and nondecreasing distance")
    elevations = pd.Series(altitude).groupby(distance, sort=True).median()
    if len(elevations) < 2 or distance[-1] - distance[0] < 2:
        unavailable = np.full(len(distance), np.nan)
        return unavailable.copy(), unavailable
    x = elevations.index.to_numpy(dtype=float)
    grid = np.linspace(x[0], x[-1], int(np.ceil(x[-1] - x[0])) + 1)
    spacing = grid[1] - grid[0]
    interpolated = np.interp(grid, x, elevations.to_numpy())
    median_points = max(3, int(window_m / (2 * spacing)) // 2 * 2 + 1)
    smoothed = median_filter(interpolated, size=median_points, mode="nearest")
    polynomial_points = min(
        int(window_m / spacing) // 2 * 2 + 1,
        (len(grid) - 1) // 2 * 2 + 1,
    )
    smoothed = savgol_filter(smoothed, polynomial_points, polyorder=2, mode="interp")
    lo = np.searchsorted(grid, grid - 2, side="left")
    hi = np.searchsorted(grid, grid + 2, side="right") - 1
    local_grade = (smoothed[hi] - smoothed[lo]) / (grid[hi] - grid[lo]) * 100
    sample_altitude = np.interp(distance, grid, smoothed)
    sample_grade = np.interp(distance, grid, local_grade)
    run = np.diff(distance)
    sample_grade[1:] = np.divide(
        np.diff(sample_altitude) * 100, run,
        out=sample_grade[1:].copy(), where=run > 0,
    )
    return sample_altitude, sample_grade
