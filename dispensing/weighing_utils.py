"""
High-level helpers for interacting with the Arduino load-cell scales during
dispensing routines.

These wrappers add retry/backoff behaviour on top of `arduino.weight_utils`
so transient serial hiccups do not abort the overall process.
"""

from __future__ import annotations

import time
from typing import Callable, Optional, Tuple, List
import statistics

from arduino.weight_raw_readings import read_weight, tare_scale, WeightStream

RetryCallback = Optional[Callable[[Exception, int, int], None]]


def tare_with_retry(
    scale: str,
    *,
    retries: int = 3,
    delay: float = 1.0,
    on_retry: RetryCallback = None,
) -> None:
    """
    Tare the specified scale, retrying on transient failures.

    Args:
        scale: Name understood by `arduino.weight_utils`.
        retries: Maximum attempts (>=1).
        delay: Seconds to wait between attempts.
        on_retry: Optional callback invoked on failure before a retry. Signature:
                  `(exception, attempt_number, total_retries)`.

    Raises:
        Exception: Propagates the final error if all retries fail.
    """
    if retries < 1:
        raise ValueError("retries must be at least 1")

    for attempt in range(1, retries + 1):
        try:
            tare_scale(scale)
            return
        except Exception as exc:
            if on_retry:
                on_retry(exc, attempt, retries)
            if attempt == retries:
                raise
            time.sleep(delay)


def read_weight_with_retry(
    scale: str,
    *,
    retries: int = 3,
    delay: float = 0.5,
    samples: int | None = None,
    on_retry: RetryCallback = None,
) -> float:
    """
    Read the weight from the specified scale with retry/backoff.

    Args:
        scale: Name understood by `arduino.weight_utils`.
        retries: Maximum attempts (>=1).
        delay: Seconds to wait between attempts.
        samples: Optional override for the number of samples to average.
        on_retry: Optional callback invoked on failure before a retry.

    Returns:
        Averaged weight in grams.

    Raises:
        Exception: Propagates the final error if all retries fail.
    """
    if retries < 1:
        raise ValueError("retries must be at least 1")

    for attempt in range(1, retries + 1):
        try:
            if samples is None:
                return read_weight(scale)
            return read_weight(scale, samples=samples)
        except Exception as exc:
            if on_retry:
                on_retry(exc, attempt, retries)
            if attempt == retries:
                raise
            time.sleep(delay)


def ensure_weight_within_tolerance(
    measured: float,
    target: float,
    *,
    tolerance: float,
) -> None:
    """
    Validate that `measured` weight is within +/- `tolerance` of `target`.

    Raises:
        ValueError: If the measured value is outside the allowed band.
    """
    lower = target - tolerance
    upper = target + tolerance
    if not (lower <= measured <= upper):
        raise ValueError(
            f"Measured weight {measured:.3f} g outside tolerance "
            f"[{lower:.3f}, {upper:.3f}] g for target {target:.3f} g."
        )


def read_precise_weight(
    scale: str,
    *,
    total_samples: int = 15,
    per_read_samples: int = 1,
    sample_delay_s: float = 0.05,
    outlier_pct: float = 0.2,
) -> Tuple[float, float, int, int]:
    """
    Read a precise weight using a persistent stream, with simple outlier rejection.

    - Opens the scale once via WeightStream.
    - Collects `total_samples` readings, each as an average of `per_read_samples`.
    - Rejects values deviating more than `outlier_pct` (fraction) from the median.

    Returns (mean_kept, stdev_kept, kept_count, rejected_count).
    """
    if total_samples <= 0:
        raise ValueError("total_samples must be > 0")
    if per_read_samples <= 0:
        raise ValueError("per_read_samples must be > 0")
    vals: List[float] = []
    with WeightStream(scale) as stream:
        for _ in range(total_samples):
            vals.append(stream.read(samples=per_read_samples))
            time.sleep(sample_delay_s)

    if not vals:
        raise ValueError("no samples collected")

    median = statistics.median(vals)
    if median == 0:
        # Fall back to mean-based span if near zero
        baseline = abs(statistics.mean(vals)) or 1.0
    else:
        baseline = abs(median)

    kept = [v for v in vals if abs(v - median) <= outlier_pct * baseline]
    if not kept:
        kept = vals[:]  # if everything was rejected, keep all
    mean_val = statistics.mean(kept)
    stdev_val = statistics.pstdev(kept) if len(kept) > 1 else 0.0
    return mean_val, stdev_val, len(kept), (len(vals) - len(kept))
