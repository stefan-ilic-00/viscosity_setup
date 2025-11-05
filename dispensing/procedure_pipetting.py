
from __future__ import annotations

from blackbox_config import (
    BAUDRATE, DEFAULT_FEED_RATE, STEPPER_5,
    START_CA_SAMPLE_X, START_CA_SAMPLE_Z, TAKE_CA_SAMPLE_Y,
    ABOVE_CA_SAMPLE_XZ, ABOVE_CA_SAMPLE_Y,
    CUVETTE_1_3_Y, CUVETTE_1_CA_XZ, CUVETTE_2_CA_XZ,
    RESET_CA_X, RESET_CA_Y, RESET_CA_Z,
)
from grbl.blackbox_x32 import BlackboxX32, move_and_report

__all__ = ["run_cartesian_sampling_sequence"]


def run_cartesian_sampling_sequence(*, feed_rate: float = DEFAULT_FEED_RATE) -> None:
    """Acquire samples and dispense into cuvettes using the Cartesian arm."""
    with BlackboxX32(
        port=STEPPER_5,
        baudrate=BAUDRATE,
        read_timeout=0.5,
        command_timeout=3.0,
    ) as cartesian_arm:
        cartesian_arm.reset_origin()

        # Initial sample pickup
        move_and_report(cartesian_arm, label="Take Sample X", coords=START_CA_SAMPLE_X, feed_rate=feed_rate)
        move_and_report(cartesian_arm, label="Take Sample Z", coords=START_CA_SAMPLE_Z, feed_rate=feed_rate)
        move_and_report(cartesian_arm, label="Take Sample Y", coords=TAKE_CA_SAMPLE_Y, feed_rate=feed_rate)
        move_and_report(cartesian_arm, label="Go Above Cup Y", coords=ABOVE_CA_SAMPLE_Y, feed_rate=feed_rate)

        # Dispense into first cuvette
        move_and_report(cartesian_arm, label="Go Above Cuvette 1", coords=CUVETTE_1_CA_XZ, feed_rate=feed_rate)
        move_and_report(cartesian_arm, label="Go to Dispensing Position Cuvette 1", coords=CUVETTE_1_3_Y, feed_rate=feed_rate)
        move_and_report(cartesian_arm, label="Exit Vision Box", coords=ABOVE_CA_SAMPLE_Y, feed_rate=feed_rate)

        # Re-sample and dispense into second cuvette
        move_and_report(cartesian_arm, label="Go Above Sample", coords=ABOVE_CA_SAMPLE_XZ, feed_rate=feed_rate)
        move_and_report(cartesian_arm, label="Take Sample Y", coords=TAKE_CA_SAMPLE_Y, feed_rate=feed_rate)
        move_and_report(cartesian_arm, label="Go Above Cup Y", coords=ABOVE_CA_SAMPLE_Y, feed_rate=feed_rate)
        move_and_report(cartesian_arm, label="Go Above Cuvette 2", coords=CUVETTE_2_CA_XZ, feed_rate=feed_rate)
        move_and_report(cartesian_arm, label="Go to Dispensing Position Cuvette 2", coords=CUVETTE_1_3_Y, feed_rate=feed_rate)
        move_and_report(cartesian_arm, label="Exit Vision Box", coords=ABOVE_CA_SAMPLE_Y, feed_rate=feed_rate)

        # Park the arm
        move_and_report(cartesian_arm, label="Reset Cartesian Arm Y", coords=RESET_CA_Y, feed_rate=feed_rate)
        move_and_report(cartesian_arm, label="Reset Cartesian Arm Z", coords=RESET_CA_Z, feed_rate=feed_rate)
        move_and_report(cartesian_arm, label="Reset Cartesian Arm X", coords=RESET_CA_X, feed_rate=feed_rate)

