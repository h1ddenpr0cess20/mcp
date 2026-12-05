"""Persistent store for Tapo device sessions.

After the first authenticated handshake with a bulb, python-kasa derives an
encrypted session hash from your password; that hash (plus the working
connection config) is cached here so later connections need no password at all.
The file is written atomically and chmod 600 - it holds session material, not
plaintext passwords.

Location: $TAPO_REGISTRY if set, else tapo_mcp/tapo_registry.json next to the
server package. The path is resolved on every access so tests can redirect it.
"""

import json
import os
import threading

DEFAULT_FILENAME = "tapo_registry.json"


def default_path() -> str:
    """Registry file location, resolved fresh each time (tests may override)."""
    env = os.getenv("TAPO_REGISTRY")
    if env:
        return env
    package_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(package_dir, DEFAULT_FILENAME)


class Registry:
    """JSON map of key_id -> {host, credentials_hash, config, alias, model}.

    key_id is the device MAC when known (stable across DHCP changes), else the
    host/IP. Entries are matched case-insensitively by key id, alias, or host.
    """

    def __init__(self, path: str | None = None):
        self._path = path
        self.lock = threading.RLock()  # serialize load-modify-save across tool threads

    @property
    def path(self) -> str:
        return self._path if self._path is not None else default_path()

    def load(self) -> dict:
        try:
            with open(self.path) as f:
                data = json.load(f)
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def save(self, keys: dict) -> None:
        path = self.path
        parent = os.path.dirname(path) or "."
        os.makedirs(parent, exist_ok=True)
        tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
        # Create with 0600 from the start - this is session material.
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(keys, f, indent=2, sort_keys=True)
        os.replace(tmp, path)

    def upsert(self, key_id: str, entry: dict) -> None:
        with self.lock:
            keys = self.load()
            keys[key_id] = entry
            self.save(keys)

    def remove(self, key_id: str) -> bool:
        with self.lock:
            keys = self.load()
            if key_id not in keys:
                return False
            del keys[key_id]
            self.save(keys)
            return True

    def find(self, target: str) -> list[tuple[str, dict]]:
        """Entries matching target (case-insensitive): exact key id/alias/host matches win,
        otherwise fall back to substring matches."""
        t = target.strip().lower()
        if not t:
            return []
        exact, partial = [], []
        for key_id, entry in self.load().items():
            if not isinstance(entry, dict):
                continue
            names = [key_id.lower(), str(entry.get("alias") or "").lower(), str(entry.get("host") or "").lower()]
            if t in names:
                exact.append((key_id, entry))
            elif any(t in name for name in names):
                partial.append((key_id, entry))
        return sorted(exact or partial, key=lambda pair: pair[0])
