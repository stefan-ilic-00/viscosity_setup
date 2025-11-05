from __future__ import annotations

from typing import Iterable, Tuple

from blackbox_config import (
    BAUDRATE, GRIPPER_FEED_RATE,
    GRIP_POS, RELEASE_POS,
    STEPPER_2, STEPPER_3, STEPPER_4, STEPPER_5
)
from grbl.blackbox_x32 import BlackboxX32, move_and_report


def home_initial_steppers(
    steppers: Iterable[Tuple[str, str]] = ((STEPPER_2, "STEPPER_2"), (STEPPER_3, "STEPPER_3"), (STEPPER_4, "STEPPER_4"), (STEPPER_5, "STEPPER_5")),
    baudrate: int = BAUDRATE,
) -> None:
    """
    Home the primary steppers that must be reset before the rest of the sequence begins.

    Args:
        steppers: Iterable of (port, label) tuples for each stepper to home.
        baudrate: Serial baud rate for the controller.
    """
    for port, label in steppers:
        controller: BlackboxX32 | None = None
        try:
            print(f"Connecting to Blackbox on {port} @ {baudrate} ...")
            controller = BlackboxX32(port=port, baudrate=baudrate).open()
            print("Connection established.")

            print(f"Homing Blackbox {label}...")
            controller.home()
            # controller.reset_origin()
            status = controller.last_status or controller.query_status()
            print(f"Homing complete: {status.state} MPos={status.machine_position}")
        finally:
            if controller is not None:
                print("Closing connection to primary controller...")
                controller.close()
                print("Primary connection closed.")


def grip(*, baudrate: int = BAUDRATE, feed_rate: float = GRIPPER_FEED_RATE) -> None:
    """Close the gripper by moving STEPPER_4 to the GRIP position."""
    controller = BlackboxX32(port=STEPPER_4, baudrate=baudrate).open()
    try:
        controller.reset_origin() # Ensures that jaw goes in the proper direction (doesn't hit limit switch)
        move_and_report(controller, label="Grip", coords=GRIP_POS, feed_rate=feed_rate)
    finally:
        controller.close()
        controller = None


def release(*, baudrate: int = BAUDRATE, feed_rate: float = GRIPPER_FEED_RATE) -> None:
    """Open the gripper by moving STEPPER_4 to the RELEASE position."""
    controller = BlackboxX32(port=STEPPER_4, baudrate=baudrate).open()
    try:
        controller.reset_origin() # Ensures that jaw goes in the proper direction (doesn't hit limit switch)
        move_and_report(controller, label="Release", coords=RELEASE_POS, feed_rate=feed_rate)
    finally:
        controller.close()
        controller = None

