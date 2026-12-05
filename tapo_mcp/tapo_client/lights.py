"""Discovery and control of TP-Link Tapo smart lights on the local network.

Nothing about a user's devices, network, or credentials is hardcoded: bulbs are
found by broadcast discovery at runtime, account credentials come from the
TAPO_EMAIL / TAPO_PASSWORD environment variables, and each device's session
hash + connection config is cached in the registry (tapo_client.registry) so
later calls need no password.

Tapo bulbs speak KLAP over HTTP; python-kasa's defaults assume legacy Xor on
port 9999, which these devices refuse, so connections use explicit
DeviceConnectionParameters ("SMART.TAPOBULB", "KLAP", login_version=2).
"""

import asyncio
import colorsys
import os
import logging
import time
import warnings

from kasa import (AuthenticationError, Credentials, Device, DeviceConfig,
                  DeviceConnectionParameters, Discover)

from .registry import Registry

# python-kasa emits DeprecationWarnings for legacy properties; they are noise here.
warnings.filterwarnings("ignore", category=DeprecationWarning)

CONNECT_TIMEOUT = 4

log = logging.getLogger(__name__)

UNPAIRED_HINT = ("not paired yet - set TAPO_EMAIL and TAPO_PASSWORD in .env "
                 "(your Tapo account login), then call list_lights(rescan=true)")


class TapoError(Exception):
    """User-facing error with a friendly message."""


def _credentials() -> Credentials | None:
    email = (os.getenv("TAPO_EMAIL") or "").strip()
    password = os.getenv("TAPO_PASSWORD") or ""
    return Credentials(email, password) if email and password else None


# Per-host failure backoff: after repeated failures stop hammering the device
# (protects against TP-Link auth lockouts); cleared on first success.
_backoff: dict = {}


def _note_success(host: str) -> None:
    _backoff.pop(host, None)


def _note_failure(host: str) -> int:
    rec = _backoff.setdefault(host, {"fails": 0, "until": 0.0})
    rec["fails"] += 1
    if rec["fails"] >= 3:
        rec["until"] = time.time() + min(60 * 2 ** (rec["fails"] - 3), 600)
    return rec["fails"]


def _backoff_note(host: str) -> str | None:
    rec = _backoff.get(host)
    if rec and time.time() < rec["until"]:
        return f"backing off after {rec['fails']} failed attempts; retry in ~{int(rec['until'] - time.time())}s"
    return None


async def _close_quietly(dev) -> None:
    """Best-effort close of a device connection (frees its aiohttp session)."""
    try:
        await dev.disconnect()
    except Exception:  # noqa: BLE001 - cleanup is best-effort; never mask real errors
        pass


def _check_range(name: str, val, lo: int, hi: int) -> None:
    if val is None:
        return
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not lo <= val <= hi:
        raise TapoError(f"{name} must be a number between {lo} and {hi}, got {val!r}")


def _validate(brightness, hue, saturation, value, color_temp) -> None:
    _check_range("brightness", brightness, 0, 100)
    _check_range("hue", hue, 0, 360)
    _check_range("saturation", saturation, 0, 100)
    _check_range("value", value, 0, 100)
    _check_range("color_temp", color_temp, 1000, 12000)


def _hex_to_hsv(hex_color: str) -> tuple[int, int]:
    """Convert "#rrggbb" (or "#rgb") to (hue 0-360, saturation 0-100)."""
    s = hex_color.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    try:
        if len(s) != 6:
            raise ValueError("bad length")
        r, g, b = (int(s[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        raise TapoError(f"Invalid color {hex_color!r}; use hex like #ff88cc") from None
    h, sat, _v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    return round(h * 360), round(sat * 100)


def _snapshot(dev) -> dict:
    """Best-effort JSON-safe snapshot of a light's state and capabilities."""
    info = {
        "host": getattr(dev, "host", None) or "?",
        "alias": getattr(dev, "alias", None) or "Unnamed",
        "model": getattr(dev, "model", None) or "?",
        "online": True,
    }
    light = getattr(dev, "light", None) or dev
    try:
        info["is_on"] = bool(getattr(light, "is_on", False))
    except Exception:  # noqa: BLE001 - best-effort snapshot
        pass
    for key in ("brightness", "color_temp"):
        try:
            val = getattr(light, key, None)
            if isinstance(val, (int, float)):
                info[key] = val
        except Exception:  # noqa: BLE001
            pass
    try:
        hsv = getattr(light, "hsv", None)
        if hsv is not None:
            h, s, v = hsv  # HSV namedtuple
            info["hsv"] = {"hue": h, "saturation": s, "value": v}
    except Exception:  # noqa: BLE001 - white-only bulbs have no color
        pass
    try:
        ct = getattr(light, "color_temp_range", None)
        if ct is not None:
            info["color_temp_range"] = {"min": getattr(ct, "min", None), "max": getattr(ct, "max", None)}
    except Exception:  # noqa: BLE001
        pass
    return info


async def _apply_level(light, brightness, hue, saturation, value, color) -> None:
    """Apply requested level/color changes; color changes merge into the current HSV."""
    wants_color = hue is not None or saturation is not None or color is not None
    level = value if value is not None else brightness

    if not wants_color:
        # Luminance only: use the bulb's brightness setter so a color-temp or
        # current-color state is preserved (never rewrite stale HSV).
        setter = getattr(light, "set_brightness", None)
        if not callable(setter):
            raise TapoError("This light does not support brightness control")
        await setter(int(level))
        return

    try:
        cur = getattr(light, "hsv", None)
    except Exception:  # noqa: BLE001 - white-only bulbs may not expose hsv
        cur = None
    try:
        h, s, v = cur  # HSV namedtuple
    except (TypeError, ValueError):
        raise TapoError("This light does not support color; use brightness or color_temp instead") from None

    ch = cs = None
    if color is not None:
        ch, cs = _hex_to_hsv(color)
    new_h = hue if hue is not None else (ch if ch is not None else h)
    new_s = saturation if saturation is not None else (cs if cs is not None else s)
    new_v = level if level is not None else v
    await light.set_hsv(int(new_h), int(new_s), int(new_v))


class TapoClient:
    """Finds and controls Tapo smart lights on the local network."""

    def __init__(self, registry: Registry | None = None):
        self._registry = registry if registry is not None else Registry()

    # -- public API (sync; each call runs its own event loop) ----------------

    def lights(self, rescan: bool = False) -> list[dict]:
        """Status of every known light; discovers and pairs new ones on demand."""
        return asyncio.run(self._lights(rescan))

    def control(self, target: str, on: bool | None = None, brightness: int | None = None, hue: int | None = None,
                saturation: int | None = None, value: int | None = None, color_temp: int | None = None,
                color: str | None = None) -> dict:
        """Change one light's state; returns its new state snapshot."""
        return asyncio.run(self._control(target, on, brightness, hue, saturation, value, color_temp, color))

    def forget(self, target: str) -> list[str]:
        """Drop registry entries matching target (alias or host); returns what was removed."""
        try:
            key_id, entry = self._resolve(target)
        except TapoError as exc:
            if str(exc).startswith("Multiple"):
                raise TapoError(str(exc).replace("Use the host/IP to disambiguate.",
                                                 "Use the exact host/IP to forget one.")) from None
            raise TapoError(f"No light matching {target!r} in the registry") from None
        self._registry.remove(key_id)
        return [str(entry.get("alias") or entry.get("host") or key_id)]

    # -- internals ---------------------------------------------------------

    def _resolve(self, target: str) -> tuple[str, dict]:
        matches = self._registry.find(target)
        if not matches:
            raise TapoError(f"No light matching {target!r}. Call list_lights(rescan=true) to discover devices.")
        if len(matches) > 1:
            names = ", ".join(sorted(str(e.get("alias") or e.get("host") or k) for k, e in matches))
            raise TapoError(f"Multiple lights match {target!r}: {names}. Use the host/IP to disambiguate.")
        return matches[0]

    async def _lights(self, rescan: bool) -> list[dict]:
        entries: dict[str, dict] = {}
        for key_id, entry in self._registry.load().items():
            if isinstance(entry, dict):
                entries.setdefault(str(entry.get("host") or key_id), entry)
        if rescan or not entries:
            for host in await self._discover_hosts():
                entries.setdefault(host, {})
        outcomes = await asyncio.gather(*[self._status(host, entry) for host, entry in entries.items()])
        results = []
        for (host, _entry), outcome in zip(entries.items(), outcomes):
            if isinstance(outcome, BaseException):
                results.append({"host": host, "online": False, "error": f"{type(outcome).__name__}: {outcome}"})
            else:
                results.append(outcome)
        return sorted(results, key=lambda r: (str(r.get("alias") or "~"), str(r.get("host"))))

    async def _status(self, host: str, entry: dict) -> dict:
        dev = None
        try:
            dev = await self._connect(host, entry)
            return _snapshot(dev)
        except Exception as exc:  # noqa: BLE001 - per-device errors reported inline
            return {"host": host, "online": False, "error": str(exc)}
        finally:
            if dev is not None:
                await _close_quietly(dev)

    async def _discover_hosts(self) -> list[str]:
        kwargs = {"discovery_timeout": int(os.getenv("TAPO_DISCOVER_TIMEOUT", "6"))}
        target = (os.getenv("TAPO_DISCOVER_TARGET") or "").strip()
        if target:
            kwargs["target"] = target
        try:
            found = await Discover.discover(**kwargs)
        except Exception as exc:  # noqa: BLE001 - discovery timeouts shouldn't kill the call
            log.warning("Tapo discovery failed: %s: %s", type(exc).__name__, exc)
            return []
        hosts = []
        items = list(found.values()) if isinstance(found, dict) else list(found or [])
        for item in items:
            host = getattr(item, "host", None) or (item if isinstance(item, str) else None)
            if host and host not in hosts:
                hosts.append(host)
            if not isinstance(item, str):
                await _close_quietly(item)  # discovery hands back open devices; free their sessions
        return hosts

    async def _connect(self, host: str, entry: dict):
        """Connect to one bulb using its stored session hash, or pair with a password."""
        note = _backoff_note(host)
        if note:
            raise TapoError(note)
        creds = _credentials()
        try:
            dev = await self._connect_once(host, entry, creds)
        except Exception as exc:  # noqa: BLE001 - one retry with password, then give up
            # Only auth failures risk a device lockout; an offline bulb must not trigger backoff.
            if creds is not None and isinstance(exc, AuthenticationError):
                _note_failure(host)
            if creds is not None and entry.get("config"):
                try:  # stored session may be stale (password changed); re-pair once with the password
                    dev = await self._connect_once(host, {}, creds)
                except Exception as retry_exc:  # noqa: BLE001 - fall through to the original error
                    log.debug("Re-pair of %s failed: %s", host, retry_exc)
                else:
                    return await self._finish_connect(host, dev)
            if isinstance(exc, TapoError):
                raise
            if not entry.get("config") and creds is None:
                raise TapoError(f"{host}: {UNPAIRED_HINT}") from exc
            raise TapoError(f"{host}: {type(exc).__name__}: {exc}") from exc
        return await self._finish_connect(host, dev)

    async def _finish_connect(self, host: str, dev):
        """Record success and cache the session; never leak the device if that fails."""
        try:
            _note_success(host)
            self._remember(host, dev)  # cache the healed/new session so later calls skip the handshake
        except BaseException:
            await _close_quietly(dev)
            raise
        return dev

    async def _connect_once(self, host: str, entry: dict, creds: Credentials | None):
        cfg_dict = entry.get("config")
        if cfg_dict:
            # Cached session first - avoids a password handshake on every call.
            cfg = DeviceConfig.from_dict(cfg_dict)
            chash = entry.get("credentials_hash") or None
            if chash:
                cfg.credentials_hash = chash
            return await Device.connect(config=cfg)  # connect() updates state
        if creds is not None:
            # First-time pairing: unicast discovery with the account password,
            # exactly like the Tapo app's handshake. The device returns an
            # encrypted session hash we cache for later (no password needed then).
            dev = await Discover.discover_single(host, discovery_timeout=CONNECT_TIMEOUT, credentials=creds)
            if dev is None:
                raise TapoError(f"{host}: no device answered the pairing request")
            try:
                await asyncio.wait_for(dev.update(), CONNECT_TIMEOUT + 2)
            except BaseException:
                await _close_quietly(dev)
                raise
            return dev
        # No stored session and no password: try with Tapo bulb connection params
        # anyway (KLAP over HTTP; the library default assumes legacy Xor on port
        # 9999, which these devices refuse). _connect turns the expected auth
        # failure into a friendly pairing hint.
        cfg = DeviceConfig(
            host=host,
            timeout=CONNECT_TIMEOUT,
            connection_type=DeviceConnectionParameters.from_values("SMART.TAPOBULB", "KLAP", login_version=2),
        )
        return await Device.connect(config=cfg)

    async def _control(self, target: str, on, brightness, hue, saturation, value, color_temp, color) -> dict:
        _validate(brightness, hue, saturation, value, color_temp)
        _key_id, entry = self._resolve(target)
        host = str(entry.get("host") or "").strip()
        if not host:
            raise TapoError(f"Registry entry for {target!r} has no host; "
                            "run forget_light then list_lights(rescan=true)")
        dev = await self._connect(host, entry)
        light = getattr(dev, "light", None) or dev
        try:
            if on is not None:
                await light.set_state(bool(on))
            if color_temp is not None:
                await light.set_color_temp(int(color_temp))
            if any(v is not None for v in (brightness, hue, saturation, value, color)):
                await _apply_level(light, brightness, hue, saturation, value, color)
            await asyncio.wait_for(dev.update(), CONNECT_TIMEOUT + 2)
            return _snapshot(dev)
        except TapoError:
            raise
        except Exception as exc:  # noqa: BLE001 - command-level failure; the connection itself worked
            raise TapoError(f"{host}: {type(exc).__name__}: {exc}") from exc
        finally:
            await _close_quietly(dev)

    def _remember(self, host: str, dev) -> None:
        """Cache the working session hash + config so later calls need no password."""
        key_id = getattr(dev, "mac_address", None) or host
        entry = {
            "host": getattr(dev, "host", None) or host,
            "credentials_hash": getattr(dev, "credentials_hash", "") or "",
            "config": dev.config.to_dict(),
            "alias": getattr(dev, "alias", None) or "",
            "model": getattr(dev, "model", None) or "",
        }
        with self._registry.lock:
            self._remember_locked(key_id, entry)

    def _remember_locked(self, key_id: str, entry: dict) -> None:
        keys = self._registry.load()
        old = keys.get(key_id)
        if isinstance(old, dict) and (old.get("credentials_hash"), old.get("host"), old.get("alias")) == \
                (entry["credentials_hash"], entry["host"], entry["alias"]):
            return  # nothing changed; skip the write
        keys[key_id] = entry
        self._registry.save(keys)
