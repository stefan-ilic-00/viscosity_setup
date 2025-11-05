"""
High level, user friendly interface for the Blackbox X32 controller.

Usage example::

    from hardware_control.blackbox_x32 import BlackboxX32

    with BlackboxX32(port="COM15") as cnc:
        cnc.home()
        cnc.move_to(x=10.0, y=0.0, z=-5.0, feed_rate=1_200)
        cnc.wait_for_idle()

The class is safe to use concurrently from multiple threads thanks to the
underlying :class:`~hardware_control.blackbox_x32.transport.SerialTransport`.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Iterable, List, Optional

from .exceptions import (
    BlackboxError,
    BlackboxFault,
    BlackboxProtocolError,
    BlackboxTimeout,
)
from .protocol import Response, ResponseType, StatusReport, parse_response
from .transport import SerialTransport

log = logging.getLogger(__name__)


@dataclass(slots=True)
class CommandResult:
    """
    Rich information produced by :meth:`BlackboxX32.send_command`.

    Attributes:
        responses: Raw ``Response`` objects observed while waiting for the
            command to finish.
    """

    responses: List[Response]


class BlackboxX32:
    """
    Represents a connection to a single Blackbox X32 controller.

    Parameters:
        port: Serial port (e.g. ``"COM15"`` or ``"/dev/ttyUSB0"``).
        baudrate: Baud rate for the serial link. Blackbox defaults to 115200.
        read_timeout: Base timeout (seconds) when waiting for responses.
        command_timeout: Safety timeout when expecting an ``ok`` acknowledgement.
        handshake_timeout: Timeout for the initial welcome banner after a reset.
    """

    def __init__(
        self,
        port: str,
        *,
        baudrate: int = 115_200,
        read_timeout: float = 0.25,
        command_timeout: float = 2.0,
        handshake_timeout: float = 5.0,
    ) -> None:
        self.port = port
        self.baudrate = baudrate
        self.read_timeout = read_timeout
        self.command_timeout = command_timeout
        self.handshake_timeout = handshake_timeout

        self._transport = SerialTransport(
            port,
            baudrate=baudrate,
            read_timeout=read_timeout,
        )
        self._last_status: Optional[StatusReport] = None
        self._absolute_mode = True  # assume G90 at start-up

    # -- Lifecycle ---------------------------------------------------------

    def open(self) -> "BlackboxX32":
        """
        Opens the serial connection and performs the startup handshake.
        """
        self._transport.open()
        self._handshake()
        return self

    def close(self) -> None:
        self._transport.close()

    def __enter__(self) -> "BlackboxX32":
        return self.open()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    @property
    def is_connected(self) -> bool:
        return self._transport.is_open

    # -- Basic operations ---------------------------------------------------

    def home(self) -> None:
        """Run the standard homing cycle (``$H``)."""
        # Homing can take considerable time; allow a generous timeout.
        self.send_command("$H", timeout=120.0)
        # Homing finishes asynchronously; wait until the controller reports
        # idle before returning.
        self.wait_for_idle(timeout=120.0)

    def unlock(self) -> None:
        """Clear alarm/lock states (``$X``)."""
        self.send_command("$X")

    def reset_origin(self) -> None:
        """Zero the current work coordinate system (``G10 P0 L20 X0 Y0 Z0``)."""
        self.send_command("G10 P0 L20 X0 Y0 Z0")

    def soft_reset(self) -> None:
        """Issue a soft-reset (Ctrl+X)."""
        self._transport.write_bytes(b"\x18")
        self._handshake(expect_reset=True)

    def feed_hold(self) -> None:
        """Pause motion immediately (``!``)."""
        self._transport.write_line("!")

    def cycle_start(self) -> None:
        """Resume motion after :meth:`feed_hold` (``~``)."""
        self._transport.write_line("~")

    # -- Motion helpers -----------------------------------------------------

    def move_to(
        self,
        *,
        x: Optional[float] = None,
        y: Optional[float] = None,
        z: Optional[float] = None,
        feed_rate: Optional[float] = None,
        rapid: bool = False,
        wait: bool = True,
        idle_timeout: float = 30.0,
    ) -> None:
        """
        Perform an absolute move to ``x/y/z`` at the specified feed rate.

        Set ``rapid=True`` to use ``G0`` (rapid positioning) instead of ``G1``.
        """
        self.ensure_absolute_mode()
        command = self._format_motion_command(
            modal="G0" if rapid else "G1",
            x=x,
            y=y,
            z=z,
            feed_rate=feed_rate,
        )
        self.send_command(command)
        if wait:
            self.wait_for_idle(timeout=idle_timeout)

    def move_relative(
        self,
        *,
        dx: Optional[float] = None,
        dy: Optional[float] = None,
        dz: Optional[float] = None,
        feed_rate: Optional[float] = None,
        rapid: bool = False,
        wait: bool = True,
        idle_timeout: float = 30.0,
    ) -> None:
        """
        Move relative to the current position using incremental coordinates.
        """
        self.set_relative_mode()
        command = self._format_motion_command(
            modal="G0" if rapid else "G1",
            x=dx,
            y=dy,
            z=dz,
            feed_rate=feed_rate,
        )
        self.send_command(command)
        self.ensure_absolute_mode()
        if wait:
            self.wait_for_idle(timeout=idle_timeout)

    def set_absolute_mode(self) -> None:
        """Send ``G90`` to force absolute positioning."""
        self.send_command("G90")
        self._absolute_mode = True

    def set_relative_mode(self) -> None:
        """Send ``G91`` to force incremental positioning."""
        self.send_command("G91")
        self._absolute_mode = False

    def ensure_absolute_mode(self) -> None:
        if not self._absolute_mode:
            self.set_absolute_mode()

    # -- Status / polling ---------------------------------------------------

    def query_status(self) -> StatusReport:
        """
        Request and return an up-to-date status snapshot (``?`` command).
        """
        self._transport.write_line("?")
        deadline = time.monotonic() + self.command_timeout

        while time.monotonic() < deadline:
            line = self._transport.read(timeout=self.read_timeout)
            if line is None:
                continue
            response = parse_response(line)
            if response.type == ResponseType.STATUS:
                assert isinstance(response.payload, StatusReport)
                self._last_status = response.payload
                return response.payload
            if response.type in (ResponseType.ERROR, ResponseType.ALARM):
                fault = response.payload
                if isinstance(fault, BlackboxFault):
                    raise fault
                raise BlackboxError(f"Unexpected fault payload: {response.raw}")
            # Ignore other message types (e.g. welcome banners) during status
        raise BlackboxTimeout("Timed out waiting for status response.")

    def wait_for_idle(self, *, timeout: float = 30.0, poll_interval: float = 0.5) -> StatusReport:
        """
        Poll ``?`` until the controller reports ``Idle``.
        """
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            last = self.query_status()
            if last.state.lower() == "idle":
                return last
            time.sleep(poll_interval)
        raise BlackboxTimeout("Machine did not return to Idle state in time.")

    @property
    def last_status(self) -> Optional[StatusReport]:
        return self._last_status

    # -- Low level command handling ----------------------------------------

    def send_command(
        self,
        command: str,
        *,
        expect_ok: bool = True,
        timeout: Optional[float] = None,
    ) -> CommandResult:
        """
        Send a raw G-code/system command and wait for completion.
        """
        log.debug("[%s] %s", self.port, command)
        self._transport.write_line(command)
        responses: List[Response] = []
        if not expect_ok:
            return CommandResult(responses)

        effective_timeout = timeout if timeout is not None else self.command_timeout
        deadline = time.monotonic() + effective_timeout
        while time.monotonic() < deadline:
            line = self._transport.read(timeout=self.read_timeout)
            if line is None:
                continue
            response = parse_response(line)
            responses.append(response)

            if response.type == ResponseType.OK:
                return CommandResult(responses)
            if response.type == ResponseType.STATUS:
                assert isinstance(response.payload, StatusReport)
                self._last_status = response.payload
                continue
            if response.type in (ResponseType.ERROR, ResponseType.ALARM):
                fault = response.payload
                if isinstance(fault, BlackboxFault):
                    raise fault
                raise BlackboxError(f"Unexpected fault payload: {response.raw}")
            # Messages and welcomes are informative; continue waiting.
        raise BlackboxTimeout(
            f"Command `{command}` did not complete in time "
            f"(timeout={effective_timeout:.1f}s)."
        )

    def stream(
        self,
        commands: Iterable[str],
        *,
        stop_on_error: bool = True,
        timeout: Optional[float] = None,
    ) -> None:
        """
        Send a sequence of commands, aborting on the first failure by default.
        """
        for line in commands:
            try:
                self.send_command(line, timeout=timeout)
            except BlackboxError:
                if stop_on_error:
                    raise
                log.warning("Command failed but continuing: %s", line, exc_info=True)

    # -- Internal helpers ---------------------------------------------------

    def _handshake(self, *, expect_reset: bool = False) -> None:
        """
        Consume the welcome banner emitted after opening/resetting the port.
        """
        # Drop anything residual from a previous session.
        self._transport.drain()

        # Some controllers require an explicit soft reset to get into a known
        # state.  Only send it if we are opening a brand-new connection.
        if not expect_reset:
            self._transport.write_bytes(b"\x18")

        deadline = time.monotonic() + self.handshake_timeout
        while time.monotonic() < deadline:
            line = self._transport.read(timeout=self.read_timeout)
            if line is None:
                continue
            response = parse_response(line)
            if response.type == ResponseType.WELCOME:
                log.info("Connected to %s: %s", self.port, response.raw)
                self._absolute_mode = True
                return
            if response.type in (ResponseType.ERROR, ResponseType.ALARM):
                fault = response.payload
                if isinstance(fault, BlackboxFault):
                    raise fault
                raise BlackboxError(f"Failed handshake: {response.raw}")
        raise BlackboxTimeout("Timed out waiting for controller welcome banner.")

    def _format_motion_command(
        self,
        *,
        modal: str,
        x: Optional[float],
        y: Optional[float],
        z: Optional[float],
        feed_rate: Optional[float],
    ) -> str:
        coords = []
        if x is not None:
            coords.append(f"X{x:.4f}")
        if y is not None:
            coords.append(f"Y{y:.4f}")
        if z is not None:
            coords.append(f"Z{z:.4f}")
        if not coords:
            raise ValueError("At least one of x/y/z must be specified.")

        parts = [modal] + coords
        if feed_rate is not None and modal != "G0":
            parts.append(f"F{feed_rate:.2f}")
        return " ".join(parts)
