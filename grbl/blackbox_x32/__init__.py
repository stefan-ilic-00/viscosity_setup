"""
Friendly Blackbox X32 control API.

This subpackage provides:

* :class:`BlackboxX32` – high level controller for a single device.
* :class:`BlackboxFleet` – helper to coordinate multiple controllers.
* Exception classes for structured error handling.
"""

from __future__ import annotations

from .controller import BlackboxX32, CommandResult
from .exceptions import BlackboxError, BlackboxFault, BlackboxProtocolError, BlackboxTimeout
from .fleet import BlackboxFleet
from .motion_helpers import move_and_report
from .protocol import Response, ResponseType, StatusReport

__all__ = [
    "BlackboxX32",
    "BlackboxFleet",
    "CommandResult",
    "BlackboxError",
    "BlackboxFault",
    "BlackboxProtocolError",
    "BlackboxTimeout",
    "Response",
    "ResponseType",
    "StatusReport",
    "move_and_report",
]
