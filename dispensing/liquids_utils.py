from __future__ import annotations

from typing import Dict, Optional, Callable
import time

from blackbox_config import DISPENSER_FEED_RATE
from grbl.blackbox_x32 import BlackboxTimeout, BlackboxX32, move_and_report
from other_equipment import tapo_plug
from dispensing.weighing_utils import (
    read_weight_with_retry,
    tare_with_retry,
    ensure_weight_within_tolerance,
)
from arduino.weight_raw_readings import WeightStream

__all__ = [
    "dispense_liquid",
    "dispense_oil",
    "dispense_with_plug_to_weight_streaming",
]


# Calibration coefficients (grams dispensed per millimeter of actuator travel).
LIQUID_GRAMS_PER_MM: Dict[str, float] = {
    "enzyme": 0.0242,
    "salty_water": 1.17,
    "water": 1.24,
    "sunflower_oil": 1.14,
    "oil": 1.14,  # Generic alias for oil dispensers that share calibration.
}


def _resolve_grams_per_mm(ingredient: str | None, override: float | None) -> float:
    """
    Get the grams/mm calibration factor for the given ingredient.

    override: If not None, this value takes precedence over any table lookup
    and is returned directly. Use it for one-off tuning, different syringe
    diameters, or ingredients not yet in the table. If override is None,
    the factor is looked up by `ingredient`; if that's missing or unknown,
    an error is raised.
    """
    if override is not None:
        return override
    if ingredient:
        grams_per_mm = LIQUID_GRAMS_PER_MM.get(ingredient.lower())
        if grams_per_mm is not None:
            return grams_per_mm

    raise ValueError(
        "No calibration available. Provide a known ingredient name "
        "or an explicit grams_per_mm override."
    )


def dispense_liquid(
    controller: BlackboxX32,
    *,
    axis: str,
    grams: float,
    ingredient: str | None = None,
    feed_rate: float = DISPENSER_FEED_RATE,
    reset_origin: bool = True,
    label: str | None = None,
    grams_per_mm: float | None = None,
) -> float:
    """
    Dispense ``grams`` of liquid by commanding a calibrated absolute move.

    Args:
        controller: Active connection to the dispensing stepper.
        axis: Axis identifier (``"x"``, ``"y"``, or ``"z"``).
        grams: Target mass to dispense.
        ingredient: Optional ingredient key to select a calibration curve.
        feed_rate: Motion feed rate for the dispense move.
        reset_origin: Whether to zero the work coordinate before the move.
        label: Optional label for logging via ``move_and_report``.
        grams_per_mm: Optional manual override for the calibration factor (grams per mm).

    Returns:
        The absolute position (in mm) commanded for the dispense move.
    """
    if grams < 0:
        raise ValueError("grams must be non-negative")

    axis_key = axis.lower()
    if axis_key not in {"x", "y", "z"}:
        raise ValueError(f"Unsupported axis {axis!r}. Expected 'x', 'y', or 'z'.")

    if grams == 0:
        if reset_origin:
            controller.reset_origin()
        return 0.0

    calibration_g_per_mm = _resolve_grams_per_mm(ingredient, grams_per_mm)
    if calibration_g_per_mm <= 0:
        raise ValueError("grams_per_mm calibration must be positive.")
    target_position = grams / calibration_g_per_mm

    if reset_origin:
        controller.reset_origin()

    try:
        move_and_report(
            controller=controller,
            label=label or f"Dispense {grams:g} g",
            coords={axis_key: target_position},
            feed_rate=feed_rate,
        )
    except BlackboxTimeout as exc:
        status = controller.query_status()
        if status is not None and status.state.lower() == "idle":
            print(
                f"{label or 'Dispense'}: controller reported Idle after timeout; "
                "continuing."
            )
        else:
            status_info = (
                f"{status.state} MPos={status.machine_position} WPos={status.work_position}"
                if status is not None
                else "no status available"
            )
            raise BlackboxTimeout(
                f"{exc}. Last reported status: {status_info}"
            ) from exc

    return target_position


def dispense_oil(
    controller: BlackboxX32,
    *,
    axis: str,
    grams: float,
    label: str | None = None,
) -> float:
    """
    Convenience wrapper for oil dispensers that share the generic oil calibration.
    """
    return dispense_liquid(
        controller=controller,
        axis=axis,
        grams=grams,
        ingredient="oil",
        label=label or f"Dispense Oil ({grams:g} g)",
    )


# Progress callback signature: (delivered_g, target_g, elapsed_seconds)
ProgressCb = Optional[Callable[[float, float, float], None]]


def _check_tolerance_or_warn(
    measured: float,
    target: float,
    tolerance: float,
    *,
    enforce: bool,
    descriptor: str,
) -> None:
    """Enforce tolerance or print a warning without raising."""
    try:
        ensure_weight_within_tolerance(measured, target, tolerance=tolerance)
    except ValueError as exc:
        if enforce:
            raise
        print(f"{descriptor}: WARNING {exc}")


def dispense_with_plug_to_weight_streaming(
    *,
    plug_number: int,
    scale: str = "ingredients",
    target_g: float,
    tolerance_g: float = 0.5,
    tare_before: bool = True,
    sample_delay_s: float = 0.2,
    samples: int | None = 3,
    timeout_s: float = 120.0,
    cutoff_margin_g: float = 0.0,
    settle_after_off_s: float = 1.0,
    verify_plug: bool = False,
    label: str | None = None,
    on_progress: ProgressCb = None,
    raise_on_timeout: bool = False,
    enforce_tolerance: bool = False,
    live_echo: bool = False,
    final_precise_total_samples: int | None = None,
    final_precise_per_read_samples: int = 1,
    final_precise_sample_delay_s: float = 0.05,
    final_precise_outlier_pct: float = 0.2,
    final_precise_live: bool = False,
) -> float:
    """
    Streaming variant: keeps the scale serial connection open while pumping,
    eliminating repeated Arduino resets and ensuring monotonic readings.
    """
    if target_g < 0:
        raise ValueError("target_g must be non-negative")

    descriptor = label or f"Plug {plug_number}"

    if on_progress is None:
        def _default_progress(d: float, tgt: float, elapsed: float) -> None:
            print(f"{descriptor}: {d:.2f} g / {tgt:.2f} g (t={elapsed:.1f}s)")
        on_progress = _default_progress

    baseline_value = 0.0
    with WeightStream(scale) as stream:
        # One-time tare and baseline
        if tare_before:
            stream.tare()
            baseline = 0.0
            baseline_value = baseline

        else:
            baseline = stream.read(samples=samples or 1)
            baseline_value = baseline

        stream.flush()


        start_t = time.monotonic()
        delivered = 0.0

        tapo_plug.turn_on(plug_number, label=descriptor, verify=verify_plug)
        try:
            timed_out = False
            while True:
                if time.monotonic() - start_t > timeout_s:
                    if raise_on_timeout:
                        raise TimeoutError(f"Timeout dispensing to {target_g:g} g on {scale}")
                    else:
                        elapsed = time.monotonic() - start_t
                        print(f"{descriptor}: timeout after {elapsed:.1f}s; stopping at current reading.")
                        timed_out = True
                        break

                eff_samples = 1 if live_echo else (samples or 1)
                current = stream.read(samples=eff_samples)
                delivered = current - baseline

                if on_progress:
                    on_progress(delivered, target_g, time.monotonic() - start_t)
                if live_echo:
                    print(f"{descriptor} RAW: {current:.2f} g (delivered {delivered:.2f} g)")

                threshold = max(0.0, target_g - cutoff_margin_g)
                if delivered >= threshold:
                    break

                time.sleep(sample_delay_s)
        finally:
            try:
                tapo_plug.turn_off(plug_number, label=descriptor, verify=False)
            except Exception:
                pass

        if settle_after_off_s > 0:
            time.sleep(settle_after_off_s)
        stream.flush()

        final = stream.read(samples=samples or 1)
        final_delivered = final - baseline

        if not 'timed_out' in locals() or not timed_out:
            _check_tolerance_or_warn(
                final_delivered,
                target_g,
                tolerance_g,
                enforce=enforce_tolerance,
                descriptor=descriptor,
            )
            # Precise final measurement (mean ± stdev with outlier rejection)
            prec_total = final_precise_total_samples if final_precise_total_samples is not None else 30
            prec_per_read = max(1, final_precise_per_read_samples)
            prec_delay = max(0.0, final_precise_sample_delay_s)
            prec_outlier = max(0.0, final_precise_outlier_pct)

            if prec_total > 0:
                print(
                    f"{descriptor}: collecting {prec_total} precise samples "
                    f"({prec_per_read} per read) before reporting final weight..."
                )
                vals = []
                for _ in range(prec_total):
                    v = stream.read(samples=prec_per_read)
                    vals.append(v)
                    if prec_delay > 0:
                        time.sleep(prec_delay)

                import statistics as _stats
                median = _stats.median(vals)
                baseline_abs = abs(median) if median != 0 else (abs(_stats.mean(vals)) or 1.0)
                kept = [v for v in vals if abs(v - median) <= prec_outlier * baseline_abs]
                if not kept:
                    kept = vals[:]
                precise_mean = _stats.mean(kept)
                precise_sd = _stats.pstdev(kept) if len(kept) > 1 else 0.0
                precise_delivered = precise_mean - baseline

                print(
                    f"{descriptor}: delivered {precise_delivered:.2f} g +/- {precise_sd:.2f} g "
                    f"(target {target_g:.2f} +/-{tolerance_g:.2f})"
                )
                return precise_delivered

            print(f"{descriptor}: delivered {final_delivered:.2f} g (target {target_g:.2f} +/-{tolerance_g:.2f})")
        else:
            print(f"{descriptor}: delivered {final_delivered:.2f} g (timed out before reaching {target_g:.2f} g)")
        return final_delivered

# Prefer the streaming implementation for the public API name
# Legacy name removed; use `dispense_with_plug_to_weight_streaming` directly.
