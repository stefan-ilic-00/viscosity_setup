from __future__ import annotations

import logging

from blackbox_config import BAUDRATE, DEFAULT_FEED_RATE, RESET_DIL_SCALE, STEPPER_3
from grbl.blackbox_x32 import BlackboxFault, BlackboxTimeout, BlackboxX32, move_and_report
from homing import home_initial_steppers
from dispensing.procedure_dilution import run_dilution_sequence, reset_dilution_stage
from dispensing.procedure_pipetting import run_cartesian_sampling_sequence
from experiment_parameters import (
    DISPENSE_SETTLE_SECONDS,
    POST_DISPENSE_DELAY_SECONDS,
    TOTAL_SOLIDS_DILUTION_TARGET,
    TOTAL_SOLIDS_TARGET,
)





def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        home_initial_steppers()

        run_dilution_sequence(
            total_solids_processing_actual=TOTAL_SOLIDS_TARGET,
            total_solids_dilution_target=TOTAL_SOLIDS_DILUTION_TARGET,
            settle_seconds=DISPENSE_SETTLE_SECONDS,
            post_dispense_delay=POST_DISPENSE_DELAY_SECONDS,
        )
        run_cartesian_sampling_sequence(feed_rate=DEFAULT_FEED_RATE)
        reset_dilution_stage()
    except BlackboxFault as fault:
        logging.error("Controller reported a fault: %s", fault)
        return 2
    except BlackboxTimeout as exc:
        logging.error("Timed out waiting for controller response: %s", exc)
        return 3
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
