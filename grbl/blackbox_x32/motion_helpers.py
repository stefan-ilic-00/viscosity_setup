"""
Helper routines for repetitive Blackbox X32 motion patterns.
"""

from __future__ import annotations

import time
from typing import Mapping, TYPE_CHECKING

from blackbox_config import DEFAULT_FEED_RATE, DEFAULT_IDLE_TIMEOUT

from .exceptions import BlackboxTimeout

if TYPE_CHECKING:
    from .controller import BlackboxX32
    from .protocol import StatusReport


def move_and_report(
    controller: BlackboxX32,
    *,
    label: str,
    coords: Mapping[str, float],
    feed_rate: float = DEFAULT_FEED_RATE,
    idle_timeout: float = DEFAULT_IDLE_TIMEOUT,
    settle_after_s: float = 0.4,
) -> "StatusReport":
    """
    Issue a move, print the resulting status, and return the final status snapshot.
    """
    controller.move_to(
        **coords,
        feed_rate=feed_rate,
        idle_timeout=idle_timeout,
    )
    fallback_status = controller.last_status

    queried_status = None
    if settle_after_s > 0:
        time.sleep(settle_after_s)

    try:
        queried_status = controller.query_status()
    except BlackboxTimeout:
        queried_status = None

    status = None
    if queried_status is not None and queried_status.state.lower() == "idle":
        status = queried_status
    elif fallback_status is not None:
        status = fallback_status
    else:
        status = queried_status

    if status is None:
        raise RuntimeError("Controller did not return a status report after move.")

    print(
        f"{label}: {status.state} "
        f"MPos={status.machine_position} "
        f"WPos={status.work_position}"
    )
    return status
