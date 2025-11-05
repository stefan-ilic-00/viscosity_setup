"""
Utility helpers for interacting with Arduino-based load-cell readers.

Each scale streams a single floating-point number (in grams) over the serial
port once per second.  Only one scale is ever in use at a time, so we open the
port on demand, read a handful of samples, and aggregate them for a stable
reading.
"""

from __future__ import annotations

import statistics
import time
from typing import Dict, Optional
import serial

from arduino.arduino_config import (
    ARD_SCALES_ING, BAUD_SCALES_ING,
    ARD_SCALES_DIL, BAUD_SCALES_DIL,
)

DEFAULT_TIMEOUT = 2.0  # seconds
DEFAULT_SAMPLE_DELAY = 0.05  # seconds between samples
DEFAULT_SAMPLES = 5  # Averaging of arduino readings, on Arduino we average already 10 readings, and here 5 additional ones

SCALE_CONFIG: Dict[str, Dict[str, object]] = {
    "ingredients": {"port": ARD_SCALES_ING, "baud": BAUD_SCALES_ING},
    "dilution": {"port": ARD_SCALES_DIL, "baud": BAUD_SCALES_DIL},
}


def read_weight(
    scale: str,
    *,
    samples: int = DEFAULT_SAMPLES,
    sample_delay: float = DEFAULT_SAMPLE_DELAY,
    timeout: float = DEFAULT_TIMEOUT,
) -> float:
    """
    Read and average `samples` measurements from the specified scale.

    Args:
        scale: Either ``"ingredients"`` or ``"dilution"`` (extends via SCALE_CONFIG).
        samples: Number of readings to average for noise reduction.
        sample_delay: Pause between consecutive samples (seconds).
        timeout: Serial read timeout (seconds). Increase if Arduino outputs slowly.

    Returns:
        Averaged weight in grams as reported by the load cell firmware.

    Raises:
        ValueError: If the scale name is unknown or no numeric samples were received.
        serial.SerialException: If the port cannot be opened.
    """
    cfg = _resolve_scale(scale)
    if samples <= 0:
        raise ValueError("samples must be > 0")

    port = cfg["port"]
    baud = cfg["baud"]

    values = []

    with serial.Serial(port=port, baudrate=baud, timeout=timeout) as ser:
        # Most Arduinos reset on new connections; give the bootloader a moment.
        time.sleep(2.0)
        try:
            ser.reset_input_buffer()
        except Exception:
            pass

        for _ in range(samples):
            line = ser.readline()
            if not line:
                continue

            decoded = line.decode("utf-8", errors="replace").strip()
            value = _parse_weight(decoded)
            if value is not None:
                values.append(value)
            time.sleep(sample_delay)

    if not values:
        raise ValueError(f"No numeric samples received from {scale!r} scale.")

    return statistics.mean(values)


class WeightStream:
    """
    Stream weights from a scale over a single persistent serial connection.

    Use this for control loops to avoid repeated Arduino resets from
    opening/closing the port on every read.
    """

    def __init__(self, scale: str, *, timeout: float = DEFAULT_TIMEOUT) -> None:
        cfg = _resolve_scale(scale)
        self._port = cfg["port"]
        self._baud = cfg["baud"]
        self._timeout = timeout
        self._ser: Optional[serial.Serial] = None

    def __enter__(self) -> "WeightStream":
        self._ser = serial.Serial(port=self._port, baudrate=self._baud, timeout=self._timeout)
        # Give the bootloader time on (re)connect.
        time.sleep(2.0)
        try:
            self._ser.reset_input_buffer()
        except Exception:
            pass
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._ser and self._ser.is_open:
            self._ser.close()
        self._ser = None

    def read(self, *, samples: int = DEFAULT_SAMPLES, sample_delay: float = DEFAULT_SAMPLE_DELAY) -> float:
        if self._ser is None:
            raise RuntimeError("WeightStream not entered; use 'with WeightStream(...) as ws:'")
        if samples <= 0:
            raise ValueError("samples must be > 0")

        values = []
        for _ in range(samples):
            line = self._ser.readline()
            if not line:
                continue
            decoded = line.decode("utf-8", errors="replace").strip()
            value = _parse_weight(decoded)
            if value is not None:
                values.append(value)
            time.sleep(sample_delay)

        if not values:
            raise ValueError("No numeric samples received from stream.")
        return statistics.mean(values)

    def tare(self, *, ack_timeout: float = 2.0) -> None:
        if self._ser is None:
            raise RuntimeError("WeightStream not entered; use 'with WeightStream(...) as ws:'")
        self._ser.write(b"t\n")
        self._ser.flush()

        deadline = time.time() + ack_timeout
        while time.time() < deadline:
            line = self._ser.readline()
            if not line:
                continue
            decoded = line.decode("utf-8", errors="replace").strip().lower()
            if "tare" in decoded:
                print("Tare complete (stream):", decoded)
                return
        raise RuntimeError("Tare acknowledgement not received from stream.")

    def flush(self) -> None:
        if self._ser is None:
            raise RuntimeError("WeightStream not entered; use 'with WeightStream(...) as ws:'")
        try:
            self._ser.reset_input_buffer()
        except Exception:
            pass


def tare_scale(scale: str, *, timeout: float = DEFAULT_TIMEOUT, ack_timeout: float = 2.0) -> None:
    """
    Issue a tare command to the specified scale and wait for acknowledgement.

    Raises:
        ValueError: If the scale name is unknown.
        RuntimeError: If acknowledgement is not received before ack_timeout.
        serial.SerialException: On connection errors.
    """
    cfg = _resolve_scale(scale)
    port = cfg["port"]
    baud = cfg["baud"]

    with serial.Serial(port=port, baudrate=baud, timeout=timeout) as ser:
        time.sleep(2.0)
        try:
            ser.reset_input_buffer()
        except Exception:
            pass
        ser.write(b"t\n")
        ser.flush()

        deadline = time.time() + ack_timeout
        while time.time() < deadline:
            line = ser.readline()
            if not line:
                continue
            decoded = line.decode("utf-8", errors="replace").strip().lower()
            if "tare" in decoded:
                print(f"Tare complete on {scale}: {decoded}")
                return
        raise RuntimeError(f"Tare acknowledgement not received from {scale!r} scale.")


def _resolve_scale(name: str) -> Dict[str, object]:
    try:
        return SCALE_CONFIG[name.lower()]
    except KeyError:
        raise ValueError(f"Unknown scale {name!r}. Expected one of {sorted(SCALE_CONFIG)}") from None


def _parse_weight(token: str) -> Optional[float]:
    try:
        return float(token)
    except ValueError:
        return None
