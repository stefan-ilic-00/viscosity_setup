"""
Thin wrapper around ``pyserial`` that provides a background reader thread and
thread-safe read/write helpers suitable for the Blackbox controller.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import List, Optional

try:
    import serial  # type: ignore
    from serial import SerialException  # type: ignore
except Exception as exc:  # pragma: no cover - import guard
    serial = None
    SerialException = Exception  # type: ignore
    _SERIAL_IMPORT_ERROR = exc
else:
    _SERIAL_IMPORT_ERROR = None

log = logging.getLogger(__name__)


class SerialTransport:
    """
    Provides high level, thread-safe access to a serial port.

    The transport is intentionally conservative: we only read line-delimited
    messages and expose them via a FIFO queue.  Writes are protected by a lock
    so multiple threads can issue commands without the responses interleaving.
    """

    def __init__(
        self,
        port: str,
        *,
        baudrate: int = 115_200,
        read_timeout: float = 0.25,
        write_timeout: float = 0.5,
        startup_delay: float = 2.0,
        queue_size: int = 1_024,
        encoding: str = "utf-8",
    ) -> None:
        if _SERIAL_IMPORT_ERROR is not None:  # pragma: no cover - import guard
            raise RuntimeError(
                "pyserial is required for SerialTransport. "
                "Install with `pip install pyserial`."
            ) from _SERIAL_IMPORT_ERROR

        self.port = port
        self.baudrate = baudrate
        self.read_timeout = read_timeout
        self.write_timeout = write_timeout
        self.startup_delay = startup_delay
        self.encoding = encoding

        self._serial: Optional[serial.Serial] = None  # type: ignore[attr-defined]
        self._reader: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._lines: "queue.Queue[str]" = queue.Queue(maxsize=queue_size)
        self._write_lock = threading.Lock()
        self._last_error: Optional[str] = None

    # -- Lifecycle ---------------------------------------------------------

    def open(self) -> None:
        if self._serial and self._serial.is_open:
            return

        log.debug("Opening serial port %s @ %s", self.port, self.baudrate)
        self._serial = serial.Serial(  # type: ignore[attr-defined]
            self.port,
            self.baudrate,
            timeout=self.read_timeout,
            write_timeout=self.write_timeout,
        )

        # Many GRBL-based controllers reset when the serial port opens; give
        # them time to boot and then flush any stale bootloader bytes.
        if self.startup_delay:
            time.sleep(self.startup_delay)
        try:
            self._serial.reset_input_buffer()
            self._serial.reset_output_buffer()
        except SerialException:
            pass

        self._stop.clear()
        self._reader = threading.Thread(
            target=self._read_loop,
            name=f"SerialTransport({self.port})",
            daemon=True,
        )
        self._reader.start()

    def close(self) -> None:
        self._stop.set()
        if self._reader and self._reader.is_alive():
            self._reader.join(timeout=1.0)
        self._reader = None

        if self._serial:
            try:
                if self._serial.is_open:
                    self._serial.close()
            except SerialException:
                pass
        self._serial = None

    def __enter__(self) -> "SerialTransport":
        self.open()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    # -- I/O ----------------------------------------------------------------

    def write_line(self, line: str) -> None:
        payload = line.strip() + "\n"
        self.write_bytes(payload.encode(self.encoding, errors="replace"))

    def write_bytes(self, data: bytes) -> None:
        if not self._serial or not self._serial.is_open:
            raise RuntimeError("SerialTransport.write_bytes called while closed.")
        with self._write_lock:
            self._serial.write(data)
            self._serial.flush()
        self._log_serial(">>", data)

    def read(self, timeout: Optional[float] = None) -> Optional[str]:
        if timeout is None:
            timeout = self.read_timeout
        try:
            line = self._lines.get(timeout=timeout)
        except queue.Empty:
            return None
        return line

    def drain(self) -> List[str]:
        drained: List[str] = []
        while True:
            try:
                drained.append(self._lines.get_nowait())
            except queue.Empty:
                break
        return drained

    # -- Introspection -----------------------------------------------------

    @property
    def is_open(self) -> bool:
        return bool(self._serial and self._serial.is_open)

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error

    # -- Internal helpers --------------------------------------------------

    def _read_loop(self) -> None:
        assert self._serial is not None
        while not self._stop.is_set():
            try:
                raw = self._serial.readline()
                if not raw:
                    continue
                text = raw.decode(self.encoding, errors="replace").strip()
                if not text:
                    continue
                self._enqueue(text, raw_bytes=raw)
            except SerialException as exc:
                self._last_error = str(exc)
                log.error("Serial error on %s: %s", self.port, exc)
                break
            except Exception as exc:  # pragma: no cover - defensive
                self._last_error = str(exc)
                log.exception("Unexpected reader exception: %s", exc)
                break

    def _enqueue(self, text: str, *, raw_bytes: bytes) -> None:
        try:
            self._lines.put_nowait(text)
        except queue.Full:
            # Drop the oldest line to make space; stale status snapshots are
            # preferable to blocking the reader thread.
            try:
                _ = self._lines.get_nowait()
            except queue.Empty:
                pass
            self._lines.put_nowait(text)
        self._log_serial("<<", raw_bytes)

    def _log_serial(self, prefix: str, payload: bytes) -> None:
        if not log.isEnabledFor(logging.DEBUG):
            return
        try:
            display = payload.decode(self.encoding, errors="replace").strip()
        except Exception:  # pragma: no cover - defensive
            display = repr(payload)
        if not display:
            display = repr(payload)
        log.debug("%s %s", prefix, display)
