from __future__ import annotations
import logging
from typing import Optional

from blackbox_config import (
    STEPPER_1, STEPPER_2, STEPPER_3, STEPPER_4, STEPPER_5,
    BAUDRATE, DEFAULT_FEED_RATE, SECONDARY_FEED_RATE,
    HIGH_SHEAR_MIX, HIGH_SHEAR_CLEAN_SHALLOW, HIGH_SHEAR_CLEAN_DEEP, RESET_HIGH_SHEAR,
    PH_MEASURE, PH_CLEAN_DEEP, PH_CLEAN_SHALLOW, RESET_PH,
    PIPETTE_DISPENSE,
    DIL_SCALE_MIX, DIL_SCALE_DISP_WATER, DIL_SCALE_PIPETTE, RESET_DIL_SCALE,
    DIL_MIX, RESET_DIL_MIX,
)
from grbl.blackbox_x32 import BlackboxFault, BlackboxTimeout, BlackboxX32, move_and_report
from homing import home_initial_steppers, grip, release
from dispensing.procedure_liquid_ingredients import run_liquid_ingredient_sequence
from experiment_parameters import (
    WATER_TARGET_G,
    ENZYME_TARGET_G,
    SALTY_WATER_TARGET_G,
    DISPENSE_SETTLE_SECONDS,
    POST_DISPENSE_DELAY_SECONDS,
)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    controller: Optional[BlackboxX32] = None
    try:
        home_initial_steppers() # Home STEPPER_2, STEPPER_3, STEPPER_4, STEPPER_5

        grip()
        print(f"Connecting to Blackbox on {STEPPER_2} @ {BAUDRATE} ...")
        with BlackboxX32(port=STEPPER_2, baudrate=BAUDRATE) as controller:
            print("Connection established.")

            run_liquid_ingredient_sequence(
                controller,
                water_g=WATER_TARGET_G,
                enzyme_g=ENZYME_TARGET_G,
                salty_water_g=SALTY_WATER_TARGET_G,
                settle_seconds=DISPENSE_SETTLE_SECONDS,
                post_dispense_delay=POST_DISPENSE_DELAY_SECONDS,
            )

        controller = None




        # move_and_report(controller, label="Go to High Shear Mixing", coords=HIGH_SHEAR_MIX, feed_rate=DEFAULT_FEED_RATE)
        # move_and_report(controller, label="Go to High Shear Mixer Shallow Cleaning", coords=HIGH_SHEAR_CLEAN_SHALLOW, feed_rate=DEFAULT_FEED_RATE)
        # move_and_report(controller, label="Go to High Shear Mixer Deep Cleaning", coords=HIGH_SHEAR_CLEAN_DEEP, feed_rate=DEFAULT_FEED_RATE)
        # move_and_report(controller, label="Reset High Shear Actuator", coords=RESET_HIGH_SHEAR, feed_rate=DEFAULT_FEED_RATE)
        
        # print("Closing connection to primary controller...")
        # controller.close()
        # controller = None
        # print("Primary connection closed.")

        # print(f"Connecting to Blackbox on {STEPPER_2} @ {BAUDRATE} ...")
        # controller = BlackboxX32(port=STEPPER_2, baudrate=BAUDRATE).open()
        # print("Connection established.")

        # move_and_report(controller, label="Go to pH Measure", coords=PH_MEASURE, feed_rate=DEFAULT_FEED_RATE)
        # move_and_report(controller, label="Go to pH Clean Shallow", coords=PH_CLEAN_SHALLOW, feed_rate=DEFAULT_FEED_RATE)
        # move_and_report(controller, label="Go to pH Clean Deep", coords=PH_CLEAN_DEEP, feed_rate=DEFAULT_FEED_RATE)
        # move_and_report(controller, label="Reset pH Actuator", coords=RESET_PH, feed_rate=DEFAULT_FEED_RATE)

        # print("Closing connection to primary controller...")
        # controller.close()
        # controller = None
        # print("Primary connection closed.")


        # print(f"Connecting to Blackbox on {STEPPER_3} @ {BAUDRATE} ...")
        # controller = BlackboxX32(port=STEPPER_3, baudrate=BAUDRATE).open()
        # print("Connection established.")

        # move_and_report(controller, label="Go to Water Dispenser", coords=DIL_SCALE_DISP_WATER, feed_rate=DEFAULT_FEED_RATE)
        # move_and_report(controller, label="Go to Dilution Mixer", coords=DIL_SCALE_MIX, feed_rate=DEFAULT_FEED_RATE)

        # move_and_report(controller, label="Go to Dillution Mixing", coords=DIL_MIX, feed_rate=DEFAULT_FEED_RATE)
        # move_and_report(controller, label="Reset Dillution Mixer Actuator", coords=RESET_DIL_MIX, feed_rate=DEFAULT_FEED_RATE)

        # move_and_report(controller, label="Go to Pipeting Position", coords=DIL_SCALE_PIPETTE, feed_rate=DEFAULT_FEED_RATE)
        # move_and_report(controller, label="Reset Dilution Actuator", coords=RESET_DIL_SCALE, feed_rate=DEFAULT_FEED_RATE)

        # print("Closing connection to primary controller...")
        # controller.close()
        # controller = None
        # print("Primary connection closed.")


    except BlackboxFault as fault:
        logging.error("Controller reported a fault: %s", fault)
        return 2
    except BlackboxTimeout as exc:
        logging.error("Timed out waiting for controller response: %s", exc)
        return 3
    finally:
        if controller and controller.is_connected:
            controller.close()
            print("Connection closed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
