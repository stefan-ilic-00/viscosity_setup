from __future__ import annotations

"""
Experiment-level parameters for dispensing targets and timing.
Import these UPPERCASE constants from application code.
"""

# Target dispense masses (grams). Tweak per experiment.
WATER_TARGET_G = 350
ENZYME_TARGET_G = 0.075
SALTY_WATER_TARGET_G = 5.0
TOTAL_SOLIDS_TARGET = 0.300
TOTAL_SOLIDS_DILUTION_TARGET = 0.125

# Timing knobs for procedures (seconds)
DISPENSE_SETTLE_SECONDS = 0.0          # pause after positioning under dispensers
POST_DISPENSE_DELAY_SECONDS = 0.0      # pause after each dispense for flow to finish

__all__ = [
    "WATER_TARGET_G",
    "ENZYME_TARGET_G",
    "SALTY_WATER_TARGET_G",
    "DISPENSE_SETTLE_SECONDS",
    "POST_DISPENSE_DELAY_SECONDS",
]
