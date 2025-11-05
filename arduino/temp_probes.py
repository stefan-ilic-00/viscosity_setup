from __future__ import annotations

import re
import sys
import time
import threading
from typing import Dict, Optional, Tuple
import serial  # type: ignore

from arduino.arduino_config import ARD_TEMP_PROBES, BAUD_TEMP_PROBES

COM_PORT = ARD_TEMP_PROBES
BAUD_RATE = BAUD_TEMP_PROBES
READ_TIMEOUT_SECS = 2.0


LINE_RE = re.compile(r"^\s*([A-Za-z0-9 _\-]+):\s*(-?\d+(?:\.\d+)?)\s*$")

# Calibration offsets (degrees C) derived from manual calibration runs.
# Keys must match the canonical probe names returned by `_normalize_probe_key`.
CALIBRATION_OFFSETS: Dict[str, float] = {
    "ph": 0.3,
    "mixer": -0.1,
    "viscosity": 1.2,
    "silverson": -0.7,
}

# Allow callers to use human-friendly probe names.
PROBE_KEY_ALIASES: Dict[str, str] = {
    "ph": "ph",
    "ph probe": "ph",
    "mixer": "mixer",
    "mixing": "mixer",
    "viscometer": "viscosity",
    "viscosity": "viscosity",
    "silverson": "silverson",
}


def _parse_line(line: str) -> Optional[Tuple[str, float]]:
    m = LINE_RE.match(line)
    if not m:
        return None
    label_raw, value_str = m.group(1), m.group(2)
    try:
        value = float(value_str)
    except ValueError:
        return None

    key = label_raw.strip().lower()
    if key == "ph probe":
        key = "ph"
    elif key == "viscometer":
        key = "viscosity"
    elif key in {"mixer", "silverson"}:
        # keep as-is for canonical keys
        pass
    else:
        return None
    return key, value


class ArduinoSensorReader:
    def __init__(self, port: str = COM_PORT, baud: int = BAUD_RATE, timeout: float = READ_TIMEOUT_SECS) -> None:
        self.port = port
        self.baud = baud
        self.timeout = timeout
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._readings: Dict[str, float] = {}
        self._last_error: Optional[str] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="ArduinoSensorReader", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _run(self) -> None:
        ser = None
        while not self._stop.is_set():
            try:
                if ser is None or not ser.is_open:
                    # Lazily (re)open the serial connection so the loop can recover
                    # from USB disconnects or Arduino resets without tearing down the thread.
                    ser = serial.Serial(self.port, self.baud, timeout=self.timeout)
                    time.sleep(2.0)  # allow Arduino reset
                    try:
                        ser.reset_input_buffer()
                    except Exception:
                        pass

                raw = ser.readline()
                if not raw:
                    continue
                line = raw.decode("utf-8", errors="replace").strip()
                parsed = _parse_line(line)
                if parsed is None:
                    continue
                key, value = parsed
                with self._lock:
                    self._readings[key] = value
            except Exception as e:
                self._last_error = str(e)
                # Brief backoff, then try to reopen
                time.sleep(1.0)
                try:
                    if ser is not None:
                        ser.close()
                except Exception:
                    pass
                ser = None

        # Cleanup
        try:
            if ser is not None:
                ser.close()
        except Exception:
            pass

    # --- Pull APIs ---
    def get_all(self) -> Dict[str, Optional[float]]:
        with self._lock:
            return {
                "ph": self._apply_calibration("ph", self._readings.get("ph")),
                "mixer": self._apply_calibration("mixer", self._readings.get("mixer")),
                "viscosity": self._apply_calibration("viscosity", self._readings.get("viscosity")),
                "silverson": self._apply_calibration("silverson", self._readings.get("silverson")),
            }

    def get_ph(self) -> Optional[float]:
        with self._lock:
            return self._apply_calibration("ph", self._readings.get("ph"))

    def get_mixer(self) -> Optional[float]:
        with self._lock:
            return self._apply_calibration("mixer", self._readings.get("mixer"))

    def get_viscosity(self) -> Optional[float]:
        with self._lock:
            return self._apply_calibration("viscosity", self._readings.get("viscosity"))

    def get_silverson(self) -> Optional[float]:
        with self._lock:
            return self._apply_calibration("silverson", self._readings.get("silverson"))

    def get_temperature(self, probe: str) -> Optional[float]:
        """
        Fetch the latest calibrated temperature for the requested probe.

        Args:
            probe: Any recognised probe name/alias (e.g. "pH probe", "mixer").

        Returns:
            Calibrated temperature in degrees Celsius, or None if no reading yet.
        """
        canonical = _normalize_probe_key(probe)
        if canonical is None:
            raise ValueError(f"Unknown probe name {probe!r}. Expected one of {sorted(PROBE_KEY_ALIASES)}")
        with self._lock:
            return self._apply_calibration(canonical, self._readings.get(canonical))

    def last_error(self) -> Optional[str]:
        return self._last_error

    @staticmethod
    def _apply_calibration(key: str, value: Optional[float]) -> Optional[float]:
        if value is None:
            return None
        # Apply the per-probe offset (defaults to 0.0 for unknown keys so we can
        # safely extend the lookup table later without touching every call site).
        return value + CALIBRATION_OFFSETS.get(key, 0.0)


def _normalize_probe_key(name: str) -> Optional[str]:
    # Collapse user input to a canonical key so getters and calibration tables stay small.
    return PROBE_KEY_ALIASES.get(name.strip().lower())
