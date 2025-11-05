"""
Custom exception hierarchy for the Blackbox X32 controller module.

The controller reports errors via textual responses (e.g. ``error:`` or
``ALARM:`` prefixes).  We convert those into rich Python exceptions so callers
can react programmatically.
"""

from __future__ import annotations

from dataclasses import dataclass


class BlackboxError(RuntimeError):
    """Base class for all Blackbox specific failures."""


class BlackboxTimeout(TimeoutError, BlackboxError):
    """Raised when we do not receive an expected response fast enough."""


@dataclass(slots=True)
class BlackboxFault(BlackboxError):
    """
    Represents ``error:NN`` or ``ALARM:NN`` conditions reported by the
    controller firmware.

    Attributes:
        code: Numeric code supplied by the controller.
        category: Either ``"error"`` or ``"alarm"``.
        message: Best effort human readable description (may be ``None`` if we
            do not know the meaning of ``code``).
        raw: The original response line.
    """

    code: int
    category: str
    message: str | None
    raw: str

    def __str__(self) -> str:
        if self.message:
            return f"{self.category.upper()} {self.code}: {self.message}"
        return f"{self.category.upper()} {self.code} (raw={self.raw!r})"


class BlackboxProtocolError(BlackboxError):
    """Raised when we cannot interpret data coming back from the controller."""

