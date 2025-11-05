from __future__ import annotations
from dataclasses import dataclass
from math import pi
from typing import Final, Literal
import math

def deg2rad(values: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(math.radians(v) for v in values)

Pose = tuple[float, float, float, float, float, float]
JointPosition = tuple[float, float, float, float, float, float]
MoveType = Literal["joint", "cartesian"]

@dataclass(frozen=True)
class Waypoint:
    kind: MoveType
    target: JointPosition | Pose
    speed: float = 1.0     # rad/s or m/s
    accel: float = 1.0     # rad/s^2 or m/s^2

JOINT_HOME = Waypoint(
    kind="joint",
    target=deg2rad((90.0, -90, -135, -135.0, -90.0, 0.0)),
)

JOINT_ABOVE_CUP_START = Waypoint(
    kind="joint",
    target=deg2rad((37.67, -108.15, -116.05, -135.71, -142.34, 0.03)),
)

CART_CUP_PICK_DOWN_START: Final[Waypoint] = Waypoint(
    kind="cartesian",
    target=(0.0, 0.0, -0.100, pi, 0.0, 0.0),
    speed=0.1,
    accel=0.1,
)


