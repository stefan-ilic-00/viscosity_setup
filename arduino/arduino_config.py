"""
Configuration constants for exercising the Blackbox X32 controllers.
"""

from __future__ import annotations

from typing import Final

ARD_HIGH_SHEAR: Final[str] = "COM4" # High Shear Mixer
BAUD_HIGH_SHEAR: Final[int] = 9_600

ARD_TEMP_PROBES: Final[str] = "COM6" # DS18B20 Temperature Probes
BAUD_TEMP_PROBES: Final[int] = 9_600

ARD_TEMP_CUP: Final[str] = "COM7" # Temperature Cup
BAUD_TEMP_CUP: Final[int] = 115_200

ARD_SCALES_ING: Final[str] = "COM19" # Scales Ingredients
BAUD_SCALES_ING: Final[int] = 9_600

ARD_SCALES_DIL: Final[str] = "COM18" # Scales Dilution
BAUD_SCALES_DIL: Final[int] = 9_600