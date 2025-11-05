"""
Helpers for controlling TP-Link Tapo smart plugs on the local network using
the python-kasa library.

Usage example::

    >>> from other_equipment import tapo_plug
    >>> tapo_plug.turn_on(plug_number=1, label="Heat")
    >>> tapo_plug.turn_off(plug_number=1, label="Heat")

The plug IPs are defined in ``other_equipment.tapo_plug_config``. Username and
password are supplied via environment variables to keep secrets out of source
control::

    TAPO_PLUG_USERNAME=<your_email>
    TAPO_PLUG_PASSWORD=<your_password>
"""

from __future__ import annotations

import asyncio
import inspect
import os
from contextlib import asynccontextmanager
from typing import AsyncIterator, Awaitable, Callable, Optional

from other_equipment.tapo_plug_config import get_plug_ip

try:  # pragma: no cover - optional dependency
    from kasa import Credentials as KasaCredentials  # type: ignore
    from kasa import Discover as KasaDiscover  # type: ignore
    from kasa import SmartPlug as KasaSmartPlug  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    KasaSmartPlug = None  # type: ignore
    KasaCredentials = None  # type: ignore
    KasaDiscover = None  # type: ignore

USERNAME_ENV = "TAPO_PLUG_USERNAME"
PASSWORD_ENV = "TAPO_PLUG_PASSWORD"
DEBUG_ENV = "TAPO_PLUG_DEBUG"
PRINT_PASSWORD_ENV = "TAPO_PLUG_PRINT_PASSWORD"

__all__ = [
    "TapoCredentialsError",
    "set_state",
    "turn_on",
    "turn_off",
    "toggle",
]


class TapoCredentialsError(RuntimeError):
    """Raised when the Tapo credentials are not set or rejected."""


def _is_debug(env: Optional[dict[str, str]] = None) -> bool:
    env = env or os.environ
    return bool(env.get(DEBUG_ENV, "").strip())


def _mask_secret(secret: str, *, show: int = 0, reveal: bool = False) -> str:
    if secret is None:
        return "<none>"
    if reveal:
        return secret
    if not secret:
        return "<empty>"
    if show <= 0 or len(secret) <= show * 2:
        return "*" * len(secret)
    return f"{secret[:show]}{'*' * (len(secret) - 2 * show)}{secret[-show:]}"


def _load_credentials(
    *, source: Optional[dict[str, str]] = None, required: bool = True
) -> tuple[str, str]:
    env = source or os.environ
    username = env.get(USERNAME_ENV, "").strip()
    password = env.get(PASSWORD_ENV, "")

    missing: list[str] = []
    if not username:
        missing.append(USERNAME_ENV)
    if not password:
        missing.append(PASSWORD_ENV)

    if missing and required:
        raise TapoCredentialsError(
            "Missing Tapo credentials. Please set the following environment "
            f"variables: {', '.join(missing)}"
        )

    if _is_debug(env):
        reveal = bool(env.get(PRINT_PASSWORD_ENV, "").strip())
        print(
            "[Tapo Debug] Credentials:",
            f"username='{username}'",
            f"password={_mask_secret(password, show=1, reveal=reveal)}",
            f"len={len(password)}",
        )

    return username, password


def _format_label(plug_number: int, label: Optional[str]) -> str:
    return label or f"Plug {plug_number}"


async def _close_protocol_if_present(device: object) -> None:
    """
    Attempt to close the underlying protocol/session used by python-kasa.

    The library has evolved over time, exposing either ``_protocol`` or
    ``protocol`` with an async ``close`` method. We try both so that newer
    releases don't leak aiohttp sessions (which produces noisy warnings).
    """
    protocol = getattr(device, "protocol", None) or getattr(device, "_protocol", None)
    if protocol is None:
        return

    for method_name in ("close_session", "close"):
        close = getattr(protocol, method_name, None)
        if close is None:
            continue
        result = close()
        if inspect.isawaitable(result):
            await result


@asynccontextmanager
async def _plug_connection(plug_number: int) -> AsyncIterator[KasaSmartPlug]:
    if KasaSmartPlug is None or KasaDiscover is None:
        raise RuntimeError(
            "python-kasa is not installed. Install with: pip install 'python-kasa[crypto]'"
        )

    host = get_plug_ip(plug_number)
    username, password = _load_credentials()

    if _is_debug():
        print(f"[Tapo Debug] Connecting to {host} with python-kasa")

    credentials = KasaCredentials(username, password) if KasaCredentials else None
    device = await KasaDiscover.discover_single(host, credentials=credentials)

    try:
        await device.update()
        yield device
    finally:
        close = getattr(device, "close", None)
        if callable(close):
            result = close()
            if inspect.isawaitable(result):
                await result
        await _close_protocol_if_present(device)

        for cleanup_name in ("cleanup", "close"):
            cleanup = getattr(KasaDiscover, cleanup_name, None)
            if callable(cleanup):
                result = cleanup()
                if inspect.isawaitable(result):
                    await result


async def _ensure_action_completed(action: Callable[[], Awaitable[object | None]]) -> None:
    result = await action()
    get_or_raise = getattr(result, "get_or_raise", None)
    if callable(get_or_raise):
        get_or_raise()


async def _set_state_async(plug_number: int, state: bool, *, verify: bool) -> bool:
    async with _plug_connection(plug_number) as plug:
        await _ensure_action_completed(plug.update)

        action = plug.turn_on if state else plug.turn_off
        await _ensure_action_completed(action)

        if verify:
            await _ensure_action_completed(plug.update)
            return bool(getattr(plug, "is_on", state))
        return state


async def _toggle_async(
    plug_number: int,
    delay: float,
    *,
    label: Optional[str],
    announce: bool,
    verify: bool,
) -> None:
    descriptor = _format_label(plug_number, label)

    async with _plug_connection(plug_number) as plug:
        await _ensure_action_completed(plug.update)
        await _ensure_action_completed(plug.turn_on)
        if announce:
            print(f"{descriptor} turned ON")

        await asyncio.sleep(delay)

        await _ensure_action_completed(plug.turn_off)
        if announce:
            print(f"{descriptor} turned OFF")

        if verify:
            await _ensure_action_completed(plug.update)
            state = "ON" if getattr(plug, "is_on", False) else "OFF"
            if announce:
                print(f"{descriptor} reports {state} after toggle")


def set_state(
    plug_number: int,
    state: bool,
    *,
    label: Optional[str] = None,
    verify: bool = True,
    announce: bool = True,
) -> bool:
    """Ensure the plug indicated by ``plug_number`` is ON (``True``) or OFF (``False``)."""

    descriptor = _format_label(plug_number, label)
    result = asyncio.run(_set_state_async(plug_number, state, verify=verify))

    if announce:
        target_msg = "ON" if state else "OFF"
        if result == state:
            print(f"{descriptor} turned {target_msg}")
        else:
            print(
                f"{descriptor} expected {target_msg} but reported "
                f"{'ON' if result else 'OFF'}"
            )

    return result


def turn_on(
    plug_number: int,
    *,
    label: Optional[str] = None,
    verify: bool = True,
    announce: bool = True,
) -> bool:
    """Turn a plug on. Returns the final device state reported by the hardware."""

    return set_state(
        plug_number, True, label=label, verify=verify, announce=announce
    )


def turn_off(
    plug_number: int,
    *,
    label: Optional[str] = None,
    verify: bool = True,
    announce: bool = True,
) -> bool:
    """Turn a plug off. Returns the final device state reported by the hardware."""

    return set_state(
        plug_number, False, label=label, verify=verify, announce=announce
    )


def toggle(
    plug_number: int,
    delay: float = 2.0,
    *,
    label: Optional[str] = None,
    announce: bool = True,
    verify: bool = False,
) -> None:
    """Turn a plug on, wait ``delay`` seconds, then turn it off again."""

    asyncio.run(
        _toggle_async(
            plug_number,
            delay,
            label=label,
            announce=announce,
            verify=verify,
        )
    )
