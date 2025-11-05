"""
Helpers for interpreting textual responses from a Blackbox X32 (GRBL-based)
controller.

The firmware speaks the same dialect as upstream GRBL: commands are plain
G-code lines terminated with ``\\n`` and responses are short ASCII tokens such
as ``ok``, ``error:1`` or ``<Idle|MPos:0.000,0.000,0.000|FS:0,0>`` snapshots.
"""

from __future__ import annotations

import dataclasses
import enum
import re
from typing import Dict, Iterable, Optional, Tuple

from .exceptions import BlackboxFault, BlackboxProtocolError


# -- Error/alarm dictionaries -------------------------------------------------

# These tables are intentionally small and human readable.  They cover the most
# common error codes emitted by GRBL / Blackbox.  Unknown codes are still raised
# as BlackboxFault with ``message=None``.
ALARM_MESSAGES: Dict[int, str] = {
    1: "Hard limit triggered; machine position likely lost.",
    2: "Motion target exceeds machine travel.",
    3: "Reset while in motion; re-home recommended.",
    4: "Probe fail: initial state incorrect.",
    5: "Probe fail: target not reached in allotted travel.",
    6: "Homing fail: reset during cycle.",
    7: "Homing fail: safety door opened.",
    8: "Homing fail: could not clear limit switch.",
    9: "Homing fail: failed to find limit switch within range.",
    10: "Homing fail: switch still engaged after pull-off.",
}

ERROR_MESSAGES: Dict[int, str] = {
    1: "Malformed G-code word (missing letter).",
    2: "Invalid or missing numeric value.",
    3: "Unknown system command.",
    4: "Negative value where positive required.",
    5: "Homing cycle not enabled.",
    6: "Minimum step pulse too short.",
    7: "EEPROM read failed; defaults restored.",
    8: "System command blocked unless machine is idle.",
    9: "G-code locked out during alarm or jog state.",
    10: "Soft limits require homing to be enabled.",
    11: "Line too long for controller buffer.",
    12: "Configured step rate exceeds firmware limits.",
    13: "Safety door opened and door state initiated.",
    15: "Jog target exceeds machine travel.",
    21: "Feed rate not set.",
    24: "Missing required axis words.",
    25: "Repeated G-code word in block.",
    33: "Impossible arc (check coordinates).",
    34: "Arc radius error; try breaking into smaller moves.",
    35: "Missing IJK offsets for arc.",
}


# -- High level response types ------------------------------------------------


class ResponseType(str, enum.Enum):
    """Categorises the messages we receive from the controller."""

    WELCOME = "welcome"
    OK = "ok"
    STATUS = "status"
    MESSAGE = "message"
    ERROR = "error"
    ALARM = "alarm"
    OTHER = "other"


@dataclasses.dataclass(slots=True)
class StatusReport:
    """
    Structured representation of ``<...>`` status snapshots.

    Attributes:
        state: Primary machine state (Idle, Run, Hold, Alarm, ...).
        machine_position: Machine coordinates (tuple of 3 floats) or ``None``.
        work_position: Work coordinates (tuple of 3 floats) or ``None``.
        feed_rate: Active feed rate (float) or ``None``.
        spindle_speed: Active spindle speed (float) or ``None``.
        overrides: Dictionary with keys such as ``"feed"``, ``"rapid"``,
            ``"spindle"`` when reported by the firmware.
        raw_tokens: Remaining key/value tokens (strings) for callers that need
            low-level details.
        raw: Original ``<...>`` string.
    """

    state: str
    machine_position: Optional[Tuple[float, float, float]]
    work_position: Optional[Tuple[float, float, float]]
    feed_rate: Optional[float]
    spindle_speed: Optional[float]
    overrides: Dict[str, int]
    raw_tokens: Dict[str, str]
    raw: str


@dataclasses.dataclass(slots=True)
class Response:
    """Container returned by :func:`parse_response`."""

    type: ResponseType
    raw: str
    payload: object | None = None


# -- Parsing utilities --------------------------------------------------------


STATUS_RE = re.compile(r"^<(?P<body>.+)>$")


def parse_response(line: str) -> Response:
    """
    Convert a raw ASCII line into a :class:`Response`.

    ``line`` should NOT contain the trailing newline characters.
    """
    line = line.strip()
    if not line:
        raise BlackboxProtocolError("Received empty line from controller.")

    if STATUS_RE.match(line):
        report = parse_status(line)
        return Response(ResponseType.STATUS, line, report)

    if line.lower().startswith("grbl"):
        # Welcome banners sometimes include build info after a colon.
        return Response(ResponseType.WELCOME, line, line)

    if line == "ok":
        return Response(ResponseType.OK, line)

    if line.startswith("[MSG:"):
        message = line[5:-1] if line.endswith("]") else line[5:]
        return Response(ResponseType.MESSAGE, line, message)

    if line.startswith("ALARM:"):
        fault = _parse_fault(line, category="alarm")
        return Response(ResponseType.ALARM, line, fault)

    if line.startswith("error:"):
        fault = _parse_fault(line, category="error")
        return Response(ResponseType.ERROR, line, fault)

    return Response(ResponseType.OTHER, line, line)


def parse_status(line: str) -> StatusReport:
    """
    Parse a ``<Idle|...>`` style status message emitted by GRBL.
    """
    match = STATUS_RE.match(line)
    if not match:
        raise BlackboxProtocolError(f"Not a status line: {line!r}")

    body = match.group("body")
    tokens = body.split("|")
    state = tokens[0]
    remaining_tokens = tokens[1:]

    extras: Dict[str, str] = {}
    machine_pos: Optional[Tuple[float, float, float]] = None
    work_pos: Optional[Tuple[float, float, float]] = None
    feed_rate: Optional[float] = None
    spindle_speed: Optional[float] = None
    overrides: Dict[str, int] = {}

    for token in remaining_tokens:
        if ":" not in token:
            # Some firmware versions emit standalone flags such as "Pn:P".
            extras.setdefault(token, "")
            continue
        key, value = token.split(":", 1)
        key = key.strip()
        value = value.strip()
        extras[key] = value

        if key == "MPos":
            machine_pos = _parse_coordinates(value)
        elif key == "WPos":
            work_pos = _parse_coordinates(value)
        elif key == "FS":
            feed_rate, spindle_speed = _parse_feed_spindle(value)
        elif key == "Ov":
            overrides = _parse_overrides(value)

    return StatusReport(
        state=state,
        machine_position=machine_pos,
        work_position=work_pos,
        feed_rate=feed_rate,
        spindle_speed=spindle_speed,
        overrides=overrides,
        raw_tokens=extras,
        raw=line,
    )


def _parse_coordinates(text: str) -> Tuple[float, float, float]:
    parts = text.split(",")
    if len(parts) != 3:
        raise BlackboxProtocolError(f"Expected three coordinates, got {text!r}")
    try:
        return tuple(float(p) for p in parts)  # type: ignore[return-value]
    except ValueError as exc:  # pragma: no cover - defensive
        raise BlackboxProtocolError(f"Invalid coordinate payload {text!r}") from exc


def _parse_feed_spindle(text: str) -> Tuple[Optional[float], Optional[float]]:
    feed_str, _, spindle_str = text.partition(",")
    feed_rate = float(feed_str) if feed_str else None
    spindle_speed = float(spindle_str) if spindle_str else None
    return feed_rate, spindle_speed


def _parse_overrides(text: str) -> Dict[str, int]:
    values = text.split(",")
    overrides = {}
    for label, key in zip(values, ("feed", "rapid", "spindle")):
        try:
            overrides[key] = int(label)
        except ValueError:
            continue
    return overrides


def _parse_fault(line: str, *, category: str) -> BlackboxFault:
    payload = line.split(":", 1)[1]
    try:
        code = int(payload)
    except ValueError:
        raise BlackboxProtocolError(f"Unrecognised {category} payload: {line!r}")

    lookup = ALARM_MESSAGES if category == "alarm" else ERROR_MESSAGES
    return BlackboxFault(
        code=code,
        category=category,
        message=lookup.get(code),
        raw=line,
    )

