"""
Utility for coordinating multiple Blackbox controllers in one process.
"""

from __future__ import annotations

import threading
from typing import Dict, Iterable, Iterator, Optional

from .controller import BlackboxX32


class BlackboxFleet:
    """
    Registry of lazily connected :class:`BlackboxX32` instances keyed by port.

    Example usage::

        fleet = BlackboxFleet()
        mixer = fleet.connect("COM15")
        robot = fleet.connect("COM16")
        mixer.move_to(x=100, y=0, z=-10)
        robot.home()
        fleet.close_all()
    """

    def __init__(self) -> None:
        self._controllers: Dict[str, BlackboxX32] = {}
        self._lock = threading.Lock()

    def connect(self, port: str, **kwargs) -> BlackboxX32:
        """
        Get a controller for ``port``.  Creates and opens a new connection if
        none exists yet or if the previous one was closed.
        """
        with self._lock:
            controller = self._controllers.get(port)
            if controller and controller.is_connected:
                return controller
            controller = BlackboxX32(port, **kwargs).open()
            self._controllers[port] = controller
            return controller

    def get(self, port: str) -> Optional[BlackboxX32]:
        """Return the controller for ``port`` if present, else ``None``."""
        with self._lock:
            return self._controllers.get(port)

    def release(self, port: str) -> None:
        """
        Close and forget the controller registered under ``port`` (if any).
        """
        with self._lock:
            controller = self._controllers.pop(port, None)
        if controller:
            controller.close()

    def close_all(self) -> None:
        """Close every managed controller."""
        with self._lock:
            controllers = list(self._controllers.values())
            self._controllers.clear()
        for controller in controllers:
            controller.close()

    def __iter__(self) -> Iterator[BlackboxX32]:
        with self._lock:
            return iter(list(self._controllers.values()))

    def __len__(self) -> int:
        with self._lock:
            return len(self._controllers)

