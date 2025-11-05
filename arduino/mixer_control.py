import serial
import time
from typing import Union

from arduino.arduino_config import ARD_HIGH_SHEAR, BAUD_HIGH_SHEAR

TIMEOUT = 2.0  # seconds
DEFAULT_ATTEMPTS = 3


def set_mixer(
    state: Union[int, bool],
    *,
    port: str = ARD_HIGH_SHEAR,
    baud: int = BAUD_HIGH_SHEAR,
    attempts: int = DEFAULT_ATTEMPTS,
    retry_delay: float = 0.5,
) -> None:
    """
    Control the mixer via Arduino serial.

    Args:
        state: 1/True = ON, 0/False = OFF.
        port: Serial port to use (defaults to `ARD_HIGH_SHEAR`).
        baud: Baud rate for the serial link (defaults to `BAUD_HIGH_SHEAR`).
        attempts: Number of times to resend the command before giving up.
        retry_delay: Pause between attempts (seconds).
    """
    if int(bool(state)) not in (0, 1):
        raise ValueError("State must be 0 (OFF) or 1 (ON)")
    if attempts < 1:
        raise ValueError("attempts must be at least 1")

    try:
        with serial.Serial(port=port, baudrate=baud, timeout=TIMEOUT) as ser:
            # Allow Arduino to reset after opening the port; most boards reboot on new connections.
            time.sleep(2.0)
            try:
                ser.reset_input_buffer()
            except Exception:
                pass
            payload = f"{int(bool(state))}\n".encode("ascii")

            for attempt in range(1, attempts + 1):
                # Flush stale bytes so each attempt starts clean.
                ser.reset_output_buffer()
                ser.write(payload)
                ser.flush()

                response = ser.readline().decode(errors="replace").strip()
                if response:
                    print(f"Arduino response (attempt {attempt}): {response}")
                    return

                print(
                    f"No response from Arduino on attempt {attempt}/{attempts}. "
                    "Retrying..."
                )
                time.sleep(retry_delay)

            print(
                "Command sent but no response received after "
                f"{attempts} attempt(s). Check wiring/port."
            )
    except serial.SerialException as e:
        print(f"Error opening port {port}: {e}")
    except Exception as e:
        print(f"Unexpected error: {e}")
