from __future__ import annotations

import time

from blackbox_config import (
    STEPPER_1, BAUDRATE,
    DEFAULT_FEED_RATE,
    ING_SCALE_ENZ, ING_SCALE_SYR_SALT, ING_SCALE_WATER, 
    RESET_ING_SCALE,
)
from grbl.blackbox_x32 import BlackboxX32, move_and_report
from dispensing.liquids_utils import dispense_liquid, dispense_with_plug_to_weight_streaming
from dispensing.weighing_utils import read_weight_with_retry, tare_with_retry, read_precise_weight
from homing import release

__all__ = ["dispense_liquid", "run_liquid_ingredient_sequence"]


def run_liquid_ingredient_sequence(
    stage_controller: BlackboxX32,
    *,
    water_g: float,
    enzyme_g: float,
    salty_water_g: float,
    settle_seconds: float = 0.0,
    post_dispense_delay: float = 0.0,
) -> None:
    """
    Perform the fixed liquid ingredient dispensing routine.

    Args:
        stage_controller: Open controller for STEPPER_2 (ingredient positioning).
        water_g: Mass of water to dispense.
        enzyme_g: Mass of enzyme to dispense.
        salty_water_g: Mass of salty water to dispense.
        settle_seconds: Optional pause after positioning under the dispenser.
        post_dispense_delay: Optional pause after each dispense to allow liquid to finish flowing.
    """
    with BlackboxX32(
        port=STEPPER_1,
        baudrate=BAUDRATE,
        read_timeout=0.5,
        command_timeout=3.0,
    ) as dispenser:
        
        start_weight = read_weight_with_retry("ingredients")
        print(f"Start weight: {start_weight:.1f} g")
        if settle_seconds > 0:
            time.sleep(settle_seconds)

        release() # Release cup
        if settle_seconds > 0:
            time.sleep(settle_seconds)
        cup_weight_start = read_weight_with_retry("ingredients")
        print(f"Cup Weight Start: {cup_weight_start:.1f} g")

        # Bulk water dispensing
        move_and_report(stage_controller, label="Go Water Dispense", coords=ING_SCALE_WATER, feed_rate=DEFAULT_FEED_RATE)
        if settle_seconds > 0:
            time.sleep(settle_seconds)

        bulk_water_dispensed = dispense_with_plug_to_weight_streaming(
            plug_number=1, # TAPO plug number
            scale="ingredients", # Which scale (ingredients or dilution)
            target_g=water_g-50, # Targer grams to deliver (target_value - 50g)
            tolerance_g=50, # Raises if it dispenses more or less than the target_value - 50g
            tare_before=True,
            sample_delay_s=0.4, # Weight polling cadence
            samples=2,  # Samples for measurement
            timeout_s=15, # Max dispensing duration (time)
            cutoff_margin_g=10.0, # Early stop margin to account for run-on
            settle_after_off_s=10.0, # How much to wait for water drip
            verify_plug=False, # Verification for the plug
            raise_on_timeout=False, # On timeout, turn off and continue
            enforce_tolerance=False, # Warn only; continue sequence
            live_echo=True,
            label="Water Dispensing Bulk",
            final_precise_total_samples=10,
        )

        # Water Syringe Dispensing (top up any remaining to reach water_g)
        remaining_water_g = max(0.0, water_g - bulk_water_dispensed)
        if remaining_water_g > 0:
            dispense_liquid(
                dispenser,
                axis="z",
                grams=remaining_water_g,
                ingredient="water",
                label=f"Dispense Water Top-up ({remaining_water_g:g} g)",
            )
        if post_dispense_delay > 0:
            time.sleep(post_dispense_delay)


        # Enzyme Dispensing
        move_and_report(stage_controller, label="Go to Enzyme Dispense", coords=ING_SCALE_ENZ, feed_rate=DEFAULT_FEED_RATE)
        if settle_seconds > 0:
            time.sleep(settle_seconds)
        dispense_liquid(dispenser, axis="x", grams=enzyme_g, ingredient="enzyme", label=f"Dispense Enzyme ({enzyme_g:g} g)")
        if post_dispense_delay > 0:
            time.sleep(post_dispense_delay)

        # Salty Water Dispensing
        move_and_report(stage_controller, label="Go to Salty Water Dispense", coords=ING_SCALE_SYR_SALT, feed_rate=DEFAULT_FEED_RATE)
        if settle_seconds > 0:
            time.sleep(settle_seconds)
        dispense_liquid(dispenser, axis="y", grams=salty_water_g, ingredient="salty_water", label=f"Dispense Salty Water ({salty_water_g:g} g)")
        if post_dispense_delay > 0:
            time.sleep(post_dispense_delay)

        # Reset Ingredient Actuator
        move_and_report(stage_controller, label="Reset Ingredient Actuator", coords=RESET_ING_SCALE, feed_rate=DEFAULT_FEED_RATE)
