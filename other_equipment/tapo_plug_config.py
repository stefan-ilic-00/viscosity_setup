"""
Static IP configuration for the Tapo smart plugs on the local network.

Feel free to edit to match your network. The keys correspond to the plug numbers
you pass to the helpers in `tapo_plug.py`.
"""

from __future__ import annotations

PLUG_IPS: dict[int, str] = {
    1: "192.168.0.177",
    2: "192.168.0.250",
    3: "192.168.0.6",
    4: "192.168.0.106",
    5: "192.168.0.249",
    6: "192.168.0.238",
    7: "192.168.0.81",
}


def get_plug_ip(plug_number: int) -> str:
    """
    Lookup the IP of a plug by the number used elsewhere in the codebase.
    """
    try:
        return PLUG_IPS[int(plug_number)]
    except (KeyError, ValueError) as exc:
        raise KeyError(f"No Tapo plug configured for slot {plug_number}") from exc
