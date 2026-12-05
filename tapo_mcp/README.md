# Tapo MCP Server (FastMCP)

FastMCP server for discovering and controlling TP-Link Tapo smart lights on the local network. Bulbs are found by broadcast discovery at runtime — nothing about your devices, network, or account is hardcoded. Built on [python-kasa](https://github.com/python-kasa/python-kasa).

## Quickstart

```bash
# From the repo root (mcp/)
pip install -r tapo_mcp/requirements.txt
python tapo_mcp/server.py
```

The server runs on HTTP transport at `127.0.0.1:9920` by default (stdio when stdin is not a TTY).

## Tools

- **`list_lights`**: Every known bulb with its current state — host, alias, model, online status, and (when reachable) on/off, brightness, HSV color, and color temperature. Pass `rescan=true` to broadcast-discover new bulbs and merge them into the registry.
- **`control_light`**: Change one light's state and get back its new snapshot. Set power (`on`), brightness, hue/saturation/value, color temperature in kelvin, or a hex color like `#ff88cc`. The target is matched case-insensitively as a substring of the alias, host/IP, or registry key — `"office"`, `".21"`, and a full MAC all work.
- **`forget_light`**: Drop cached sessions for matching lights (after moving a bulb, changing its IP, or rotating your password).

## How pairing works

Tapo bulbs speak KLAP over HTTP; python-kasa's defaults assume the legacy Xor protocol on port 9999, which these devices refuse, so connections use explicit `SMART.TAPOBULB`/KLAP parameters.

1. **First time:** set `TAPO_EMAIL` and `TAPO_PASSWORD` (your Tapo account login) in `.env`. The server pairs with each bulb via unicast discovery, exactly like the Tapo app's handshake.
2. **After that:** the device's encrypted session hash and working connection config are cached in `tapo_registry.json` (chmod 600). No password is needed for any later call — you can even unset the env vars.

If a stored session goes stale (password changed on the device), the server automatically re-pairs once using the credentials, if present. Repeated failures trigger a per-host backoff so TP-Link's auth lockout isn't tripped.

## Configuration

Copy `.env.example` to `.env` if you want to change anything. Every setting is optional.

| Variable | Default | Description |
|---|---|---|
| `TAPO_EMAIL` / `TAPO_PASSWORD` | *(none)* | Tapo account login, needed only for first-time pairing |
| `TAPO_REGISTRY` | `tapo_mcp/tapo_registry.json` | Where cached device sessions are stored |
| `TAPO_DISCOVER_TIMEOUT` | `6` | Broadcast discovery timeout in seconds; raise on slow networks |
| `TAPO_DISCOVER_TARGET` | *(broadcast)* | Limit discovery to one subnet, e.g. `192.168.0.255` |

## Code Structure

- `tapo_client/registry.py`: `Registry`. Atomic JSON store (chmod 600) for per-device session hashes and connection configs; case-insensitive substring matching on key id, alias, or host.
- `tapo_client/lights.py`: `TapoClient`. Discovery, pairing, cached-session reconnects, failure backoff, HSV merging (a hue-only change preserves saturation/value), and hex-color conversion.
- `server.py`: FastMCP tool definitions.

## Notes

- Color changes are merged client-side: requesting only a hue keeps the bulb's current saturation and value, so colors don't wash out. White-only bulbs reject color requests with a clear error instead of failing silently.
- Ambiguous targets (two lights matching) are rejected with both names listed, so you can disambiguate with the host/IP.
- The registry holds session material, not plaintext passwords; it is gitignored.