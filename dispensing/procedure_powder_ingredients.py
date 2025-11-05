from __future__ import annotations

import time

from blackbox_config import (
    STEPPER_1, BAUDRATE,
    DEFAULT_FEED_RATE,
    ING_SCALE_DISP_WATER, ING_SCALE_ENZ, ING_SCALE_SYR_SALT, ING_SCALE_SYR_WATER, 
    RESET_ING_SCALE,
)
from grbl.blackbox_x32 import BlackboxX32, move_and_report
from dispensing.liquids_utils import dispense_liquid
from dispensing.weighing_utils import read_weight_with_retry, tare_with_retry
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

        # Flour Dispenser
        move_and_report(stage_controller, label="Go to Flour Dispenser", coords=ING_SCALE_SYR_WATER, feed_rate=DEFAULT_FEED_RATE)
        if settle_seconds > 0:
            time.sleep(settle_seconds)


        # Reset Ingredient Actuator
        move_and_report(stage_controller, label="Reset Ingredient Actuator", coords=RESET_ING_SCALE, feed_rate=DEFAULT_FEED_RATE)
