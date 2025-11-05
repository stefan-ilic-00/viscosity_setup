"""
Configuration constants for exercising the Blackbox X32 controllers.
"""

from __future__ import annotations

from typing import Final

STEPPER_1: Final[str] = "COM13" # X = Enzyme, Y = Salt, Z = Water
STEPPER_2: Final[str] = "COM15" # X = High Shear Mixer, Y = pH probe, Z = Scales Ingredients
STEPPER_3: Final[str] = "COM16" # X = Pipette, Y = Scales Dillution, Z = Mixer Dillution
STEPPER_4: Final[str] = "COM14" # X = Oil Silverson, Y = Oil High Shear Mixer, Z = Gripper
STEPPER_5: Final[str] = "COM20" # X = Left & Right , Y = Up & Down, Z = Inward & Outward
STEPPER_6: Final[str] = "COM21" #  X = Camera closer (+) or Further (-), Y = Water Dilution

PRIMARY_PORT: Final[str] = STEPPER_2
SECONDARY_PORT: Final[str] = STEPPER_3
BAUDRATE: Final[int] = 115_200

DEFAULT_FEED_RATE: Final[float] = 4_000.0
SECONDARY_FEED_RATE: Final[float] = 1_500.0
DISPENSER_FEED_RATE: Final[float] = 500.0
GRIPPER_FEED_RATE: Final[float] = 1_000.0

DEFAULT_IDLE_TIMEOUT: Final[float] = 90.0


# Coordinates COM 15, STEPPER_2, X = Enzyme, Y = Salt, Z = Water
HIGH_SHEAR_MIX: Final[dict[str, float]] = {"x": 110.0}
HIGH_SHEAR_CLEAN_SHALLOW: Final[dict[str, float]] = {"x": 200.0}
HIGH_SHEAR_CLEAN_DEEP: Final[dict[str, float]] = {"x": 240.0}
RESET_HIGH_SHEAR: Final[dict[str, float]] = {"x": 5.0}

PH_MEASURE: Final[dict[str, float]] = {"y": 200.0}
PH_CLEAN_SHALLOW: Final[dict[str, float]] = {"y": 320.0}
PH_CLEAN_DEEP: Final[dict[str, float]] = {"y": 350.0}
RESET_PH: Final[dict[str, float]] = {"y": 5.0}

ING_SCALE_ENZ: Final[dict[str, float]] = {"z": 400.0}
ING_SCALE_SYR_SALT: Final[dict[str, float]] = {"z": 540.0}
ING_SCALE_WATER: Final[dict[str, float]] = {"z": 675.0}
RESET_ING_SCALE: Final[dict[str, float]] = {"z": 5.0}


# Coordinates COM 16, X = Pipette, Y = Scales Dillution, Z = Mixer Dillution
PIPETTE_PRESS: Final[dict[str, float]] = {"x": 26.0}
PIPETTE_RELEASE: Final[dict[str, float]] = {"x": 5.0}

DIL_SCALE_POUR: Final[dict[str, float]] = {"y": 500.0}
DIL_SCALE_DISP_WATER: Final[dict[str, float]] = {"y": 235.0}
DIL_SCALE_MIX: Final[dict[str, float]] = {"y": 60.0}
DIL_SCALE_PIPETTE: Final[dict[str, float]] = {"y": 770.0}
RESET_DIL_SCALE: Final[dict[str, float]] = {"y": -765}

DIL_MIXER: Final[dict[str, float]] = {"z": 300.0}
DIL_MIXER_DRAIN: Final[dict[str, float]] = {"z": 200.0}
RESET_DIL_MIXER: Final[dict[str, float]] = {"z": 5.0}


# Coordinates COM 14, Z = Gripper
GRIP_POS: Final[dict[str, float]] = {"z": 60.0}
RELEASE_POS: Final[dict[str, float]] = {"z": -60.0}




# Coordinates Cartesian arm
# Start Sample Location
START_CA_SAMPLE_X: Final[dict[str, float]] = {"x": 310.0}
START_CA_SAMPLE_Z: Final[dict[str, float]] = {"z": 690.0}

# Position Above Cup
ABOVE_CA_SAMPLE_XZ: Final[dict[str, float]] = {"x": 310, "z": 690}
ABOVE_CA_SAMPLE_Y: Final[dict[str, float]] = {"y": 20}

# Take Sample position
TAKE_CA_SAMPLE_Y: Final[dict[str, float]] = {"y": 170.0}

# Cuvettes XZ
CUVETTE_1_CA_XZ: Final[dict[str, float]] = {"x": 77, "z": 706}
CUVETTE_2_CA_XZ: Final[dict[str, float]] = {"x": 77, "z": 688}
CUVETTE_3_CA_XZ: Final[dict[str, float]] = {"x": 77, "z": 671}
CUVETTE_4_CA_XZ: Final[dict[str, float]] = {"x": 77, "z": 654}
CUVETTE_5_CA_XZ: Final[dict[str, float]] = {"x": 77, "z": 638}
CUVETTE_6_CA_XZ: Final[dict[str, float]] = {"x": 77, "z": 621}
CUVETTE_7_CA_XZ: Final[dict[str, float]] = {"x": 77, "z": 603}
CUVETTE_8_CA_XZ: Final[dict[str, float]] = {"x": 77, "z": 585}
CUVETTE_9_CA_XZ: Final[dict[str, float]] = {"x": 77, "z": 568}
CUVETTE_10_CA_XZ: Final[dict[str, float]] = {"x": 77, "z": 550}

# Cuvettes Y
CUVETTE_1_3_Y: Final[dict[str, float]] = {"y": 175}
CUVETTE_4_6_Y: Final[dict[str, float]] = {"y": 177}
CUVETTE_7_10_Y: Final[dict[str, float]] = {"y": 180}

# Pipette Exit Box
EXIT_BOX_CA_Y: Final[dict[str, float]] = {"y": 20}

# Reset Cartesian Arm
RESET_CA_X: Final[dict[str, float]] = {"x": 5.0}
RESET_CA_Y: Final[dict[str, float]] = {"y": 5.0}
RESET_CA_Z: Final[dict[str, float]] = {"z": 5.0}
