"""MCP server exposing TP-Link Tapo smart lights on the local network.

Tools: list_lights, control_light, forget_light. Devices are discovered at
runtime; nothing about a user's network or account is hardcoded here - see
tapo_client.lights and .env.example for configuration.
"""

import functools

from dotenv import load_dotenv
from fastmcp import FastMCP

from tapo_client import TapoClient, TapoError

load_dotenv()

_lights = TapoClient()

mcp = FastMCP("tapo")


def _errors_as_dict(fn):
    """Turn expected client errors into tool-level error dicts instead of exceptions."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except TapoError as exc:
            return {"error": str(exc)}

    return wrapper


@mcp.tool
@_errors_as_dict
def list_lights(rescan: bool = False) -> dict:
    """List Tapo smart lights on the local network with their current state.

    Args:
        rescan: Broadcast-discover new bulbs and merge them into the registry.

    Returns:
        {"lights": [...]} where each entry has host, alias, model, online, and
        (when reachable) is_on, brightness, hsv, color_temp fields; or
        {"error": "..."} when discovery itself fails.
    """
    return {"lights": _lights.lights(rescan=rescan)}


@mcp.tool
@_errors_as_dict
def control_light(target: str, on: bool | None = None, brightness: int | None = None, hue: int | None = None,
                  saturation: int | None = None, value: int | None = None, color_temp: int | None = None,
                  color: str | None = None) -> dict:
    """Change one Tapo light's state and return its new state.

    Args:
        target: Light alias (e.g. "Office Light") or host/IP; matched case-insensitively.
        on: True to turn on, False to turn off.
        brightness: Brightness percent 0-100.
        hue: Hue angle 0-360 (color bulbs only).
        saturation: Saturation percent 0-100 (color bulbs only).
        value: HSV value/brightness percent 0-100 (color bulbs only).
        color_temp: Color temperature in kelvin, e.g. 2700 for warm white.
        color: Hex color like "#ff88cc" - convenience wrapper over hue/saturation/value.

    Returns:
        The light's new state snapshot, or {"error": "..."}.
    """
    return _lights.control(target, on=on, brightness=brightness, hue=hue, saturation=saturation, value=value,
                           color_temp=color_temp, color=color)


@mcp.tool
@_errors_as_dict
def forget_light(target: str) -> dict:
    """Remove a light's cached session from the registry (e.g. after moving it or changing its password).

    Args:
        target: Light alias or host/IP; matched case-insensitively.

    Returns:
        {"forgotten": [...]} listing removed entries, or {"error": "..."}.
    """
    return {"forgotten": _lights.forget(target)}


if __name__ == "__main__":
    import sys

    if sys.stdin.isatty():
        mcp.run(transport="http", port=9920, path="/mcp")
    else:
        mcp.run()
