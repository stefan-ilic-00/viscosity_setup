from __future__ import annotations

import logging
import statistics
import time
from contextlib import ExitStack
from typing import Tuple

from arduino.weight_raw_readings import WeightStream
from blackbox_config import (
    BAUDRATE, DEFAULT_FEED_RATE,
    DIL_MIXER, DIL_MIXER_DRAIN, DIL_SCALE_DISP_WATER, DIL_SCALE_MIX, DIL_SCALE_PIPETTE, DIL_SCALE_POUR,
    RESET_DIL_MIXER, RESET_DIL_SCALE, STEPPER_3,
    STEPPER_6,
)
from dispensing.liquids_utils import dispense_liquid, dispense_with_plug_to_weight_streaming
from grbl.blackbox_x32 import BlackboxX32, move_and_report
from other_equipment import tapo_plug


__all__ = ["run_dilution_sequence", "reset_dilution_stage"]

def _open_controller(stack: ExitStack, port: str) -> BlackboxX32:
    """Register a controller context with the provided exit stack."""
    return stack.enter_context(
        BlackboxX32(
            port=port,
            baudrate=BAUDRATE,
            read_timeout=0.5,
            command_timeout=3.0,
        )
    )


def _sample_stream_weight(
    stream: WeightStream,
    *,
    total_samples: int = 10,
    per_read_samples: int = 1,
    sample_delay_s: float = 0.05,
    outlier_pct: float = 0.2,
    debug: bool = False,
) -> Tuple[float, float, int, int]:
    """Collect weight readings from an already-open stream with simple outlier rejection."""
    if total_samples <= 0:
        raise ValueError("total_samples must be > 0")
    if per_read_samples <= 0:
        raise ValueError("per_read_samples must be > 0")

    values = []
    for idx in range(total_samples):
        sample = stream.read(samples=per_read_samples)
        if debug:
            print(f"Raw sample {idx + 1:02d}: {sample:.3f} g")
        values.append(sample)
        if sample_delay_s > 0:
            time.sleep(sample_delay_s)

    median_val = statistics.median(values)
    if median_val == 0:
        baseline = abs(statistics.mean(values)) or 1.0
    else:
        baseline = abs(median_val)

    kept = [v for v in values if abs(v - median_val) <= outlier_pct * baseline]
    if not kept:
        kept = values[:]

    mean_val = statistics.mean(kept)
    stdev_val = statistics.pstdev(kept) if len(kept) > 1 else 0.0
    return mean_val, stdev_val, len(kept), len(values) - len(kept)


def _collect_manual_pour_weight(
    scale_stream: WeightStream,
    *,
    settle_seconds: float = 2.0,
    max_attempts: int = 3,
    show_raw_samples: bool = False,
) -> Tuple[float, float, int, int]:
    """Prompt the operator, sample the pour weight, and retry if the result is not positive.

    If ``show_raw_samples`` is True, each individual reading from the scale is printed.
    """
    attempt = 0
    while attempt < max_attempts:
        attempt += 1
        if settle_seconds > 0:
            time.sleep(settle_seconds)

        if attempt == 1:
            print("Please pour the concentrate onto the dilution scale.")
        else:
            print(f"Retry pour measurement ({attempt}/{max_attempts}).")

        input("Press Enter once the pour is complete and the weight is stable...")
        scale_stream.flush()
        poured_mean, poured_sd, kept, rejected = _sample_stream_weight(
            scale_stream,
            debug=show_raw_samples,
        )
        print(
            f"Poured weight: {poured_mean:.2f} g "
            f"(stdev={poured_sd:.2f} g, samples kept={kept}, rejected={rejected})"
        )

        if poured_mean > 0:
            return poured_mean, poured_sd, kept, rejected

        print(
            "Warning: measured pour weight is <= 0 g. The dilution scale may have been tared again "
            "or the pour was not detected."
        )
        if attempt == max_attempts:
            raise RuntimeError(
                "Unable to obtain a positive pour weight after multiple attempts. "
                "Please check the scale and restart the dilution sequence."
            )

        print("Re-taring the dilution scale before retrying.")
        scale_stream.tare()


def reset_dilution_stage(*, feed_rate: float = DEFAULT_FEED_RATE) -> None:
    """Best-effort park of the dilution Y-axis after the main sequence finishes."""
    try:
        with BlackboxX32(port=STEPPER_3, baudrate=BAUDRATE) as controller:
            move_and_report(controller, label="Reset Dilution Stage",  coords=RESET_DIL_SCALE, feed_rate=feed_rate)
    except Exception as exc:
        logging.warning("Skipping dilution stage reset: %s", exc)


def run_dilution_sequence(
    *,
    total_solids_processing_actual: float,
    total_solids_dilution_target: float,
    settle_seconds: float = 0.0,
    post_dispense_delay: float = 0.0,
) -> None:
    """Human-assisted dilution routine measuring the manual pour before automated dispensing."""
    with ExitStack() as stack:
        dilution_controller = _open_controller(stack, STEPPER_3)
        syringe_controller = _open_controller(stack, STEPPER_6)
        poured_weight = 0.0

        dilution_controller.reset_origin()

        move_and_report(dilution_controller, label="Go to Pour Position", coords=DIL_SCALE_POUR, feed_rate=DEFAULT_FEED_RATE)

        with WeightStream("dilution") as scale_stream:
            scale_stream.tare()

            poured_mean, poured_sd, kept, rejected = _collect_manual_pour_weight(
                scale_stream,
                settle_seconds=settle_seconds,
                show_raw_samples=True,
            )
            poured_weight = poured_mean

        solids_ratio = total_solids_processing_actual / total_solids_dilution_target
        target_water_g = max(0.0, poured_weight * (solids_ratio - 1.0))
        print(f"Calculated water target: {target_water_g:.2f} g")

        move_and_report(dilution_controller, label="Go to Dilution Water Dispense", coords=DIL_SCALE_DISP_WATER, feed_rate=DEFAULT_FEED_RATE)
        time.sleep(2) # Give it time to settle when it arrives at the location
        bulk_dispensed_g = 0.0
        if target_water_g >= 100:
            bulk_target_g = max(0.0, target_water_g - 120)
            if bulk_target_g > 0:
                bulk_dispensed_g = dispense_with_plug_to_weight_streaming(
                    plug_number=5,
                    scale="dilution",
                    target_g=bulk_target_g,
                    tolerance_g=100,
                    tare_before=True,
                    sample_delay_s=0.4,
                    samples=2,
                    timeout_s=20.0,
                    cutoff_margin_g=10.0,
                    settle_after_off_s=10.0,
                    verify_plug=False,
                    raise_on_timeout=False,
                    enforce_tolerance=False,
                    live_echo=True,
                    label="Water Dispensing Bulk",
                    final_precise_total_samples=10,
                )
            else:
                print("Bulk target after buffer <= 0 g; skipping bulk dispense.")
        else:
            print("Bulk target is < 50 g; skipping bulk dispense.")

        remaining_water_g = max(0.0, target_water_g - bulk_dispensed_g)
        print(f"bulk target={bulk_target_g:.1f}, actual={bulk_dispensed_g:.1f}, remaining={remaining_water_g:.1f}")
        if remaining_water_g > 0:
            if remaining_water_g > 60:
                print(
                    f"Skipping syringe top-up: requested {remaining_water_g:.1f} g exceeds 50 g limit. "
                    "Please rerun the bulk dispense or adjust the target."
                )
            else:
                dispense_liquid(
                    syringe_controller,
                    axis="y",
                    grams=remaining_water_g,
                    ingredient="water",
                    label=f"Dispense Water Top-up ({remaining_water_g:g} g)",
                )
                if post_dispense_delay > 0:
                    time.sleep(post_dispense_delay)
        move_and_report(dilution_controller, label="Go to Dilution Mixer", coords=DIL_SCALE_MIX, feed_rate=DEFAULT_FEED_RATE)
        move_and_report(dilution_controller, label="Lower Dilution Mixer", coords=DIL_MIXER, feed_rate=DEFAULT_FEED_RATE)
        tapo_plug.turn_on(3, label="Test Plug", verify=False) # Run dillution mixer
        time.sleep(20) # Mixing in space for 2 minutes, add 10s for mixer to turn on
        tapo_plug.turn_off(3, label="Test Plug", verify=False)
        move_and_report(dilution_controller, label="Drain Dilution Mixer", coords=DIL_MIXER_DRAIN, feed_rate=DEFAULT_FEED_RATE)
        time.sleep(5) # Drain liquid from the mixer for 10s
        move_and_report(dilution_controller, label="Raise Dilution Mixer", coords=RESET_DIL_MIXER, feed_rate=DEFAULT_FEED_RATE)

        move_and_report(dilution_controller, label="Go to Pipetting Position",  coords=DIL_SCALE_PIPETTE, feed_rate=DEFAULT_FEED_RATE)

        if settle_seconds > 0:
            time.sleep(settle_seconds)
