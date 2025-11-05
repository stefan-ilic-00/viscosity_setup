from __future__ import annotations

import argparse
import logging
from collections.abc import Iterable

from ur_rtde import rtde_control, rtde_receive  # type: ignore[import-untyped]

rtde_c = rtde_control.RTDEControlInterface("192.168.1.10")
rtde_r = rtde_receive.RTDEReceiveInterface("192.168.1.10")


from ur5_robot.ur5_robot_config import (
    CART_CUP_PICK_DOWN_START,
    JOINT_ABOVE_CUP_START,
    JOINT_HOME,
    Waypoint,
)

LOGGER = logging.getLogger(__name__)


def move_waypoint(controller: rtde_control.RTDEControlInterface, waypoint: Waypoint) -> None:
    LOGGER.info("Moving in %s space to %s", waypoint.kind, waypoint.target)
    if waypoint.kind == "joint":
        controller.moveJ(waypoint.target, waypoint.speed, waypoint.accel)
    else:
        controller.moveL(waypoint.target, waypoint.speed, waypoint.accel)


def run_sequence(
    controller: rtde_control.RTDEControlInterface,
    waypoints: Iterable[Waypoint],
) -> None:
    for waypoint in waypoints:
        move_waypoint(controller, waypoint)


def main() -> int:
    parser = argparse.ArgumentParser(description="Simple UR5 motion test.")
    parser.add_argument("--host", default="192.168.0.10", help="Robot controller IP")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    controller = rtde_control.RTDEControlInterface(args.host)
    try:
        run_sequence(
            controller,
            (
                JOINT_HOME,
                JOINT_ABOVE_CUP_START,
                CART_CUP_PICK_DOWN_START,
                JOINT_ABOVE_CUP_START,
            ),
        )
    finally:
        controller.stopScript()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())