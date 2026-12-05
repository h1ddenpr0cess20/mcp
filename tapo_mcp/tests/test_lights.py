"""Client logic tests: discovery, pairing, control merging, errors."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from kasa import AuthenticationError

from tapo_client.lights import TapoClient, TapoError, _hex_to_hsv
from tests.tapo_helpers import FakeDevice, FakeLight


def run(coro):
    return asyncio.run(coro)


# -- hex conversion ---------------------------------------------------------


def test_hex_to_hsv_pink():
    h, s = _hex_to_hsv("#ff88cc")
    assert 300 <= h <= 340  # pink/magenta range
    assert 0 < s <= 100


def test_hex_to_hsv_short_form_expands():
    assert _hex_to_hsv("#f8c") == _hex_to_hsv("#ff88cc")


@pytest.mark.parametrize("bad", ["", "#gggggg", "#12345", "not-a-color"])
def test_hex_to_hsv_rejects_garbage(bad):
    with pytest.raises(TapoError):
        _hex_to_hsv(bad)


# -- discovery / pairing ----------------------------------------------------


def test_lights_discovers_when_registry_empty(monkeypatch, registry):
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    monkeypatch.setenv("TAPO_EMAIL", "user@example.com")
    monkeypatch.setenv("TAPO_PASSWORD", "hunter2")
    fake = FakeDevice()
    discover = MagicMock()
    async def fake_single(host, **kw):
        return fake
    discover.discover_single = fake_single
    discover.discover = AsyncMock(return_value={"192.168.0.20": fake})
    monkeypatch.setattr("tapo_client.lights.Discover", discover)

    client = TapoClient(registry=registry)
    results = client.lights(rescan=True)
    assert len(results) == 1
    assert results[0]["alias"] == "Office Light"
    assert results[0]["online"] is True


def test_pairing_flow_caches_session_hash(monkeypatch, registry):
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    monkeypatch.setenv("TAPO_EMAIL", "user@example.com")
    monkeypatch.setenv("TAPO_PASSWORD", "hunter2")

    fake = FakeDevice(credentials_hash="abc123")
    discover = MagicMock()
    async def fake_single(host, **kw):
        return fake
    discover.discover_single = fake_single
    discover.discover = AsyncMock(return_value={"192.168.0.20": fake})
    monkeypatch.setattr("tapo_client.lights.Discover", discover)

    client = TapoClient(registry=registry)
    results = client.lights(rescan=True)
    assert results[0]["online"] is True
    stored = registry.load()
    key = next(iter(stored))
    assert stored[key]["credentials_hash"] == "abc123"


def test_unpaired_hint_when_discovery_finds_nothing(monkeypatch, registry):
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    discover = MagicMock()
    discover.discover = AsyncMock(return_value={})
    monkeypatch.setattr("tapo_client.lights.Discover", discover)

    client = TapoClient(registry=registry)
    results = client.lights(rescan=True)
    assert results == []  # nothing on the network; no crash


def test_cached_session_connects_without_password(monkeypatch, registry):
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    fake = FakeDevice(credentials_hash="abc123")
    device_cls = MagicMock()
    device_cls.connect = AsyncMock(return_value=fake)
    monkeypatch.setattr("tapo_client.lights.Device", device_cls)

    registry.upsert("aa:bb", {"host": "192.168.0.20", "credentials_hash": "abc123", "config": {"host": "192.168.0.20"}})
    client = TapoClient(registry=registry)
    results = client.lights()
    assert results[0]["online"] is True


def test_connect_without_config_uses_tapo_bulb_params(monkeypatch, registry):
    """No stored config + no password: build KLAP/HTTP connection params directly."""
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    fake = FakeDevice()
    device_cls = MagicMock()
    device_cls.connect = AsyncMock(return_value=fake)
    monkeypatch.setattr("tapo_client.lights.Device", device_cls)

    from kasa import DeviceConfig

    captured = {}
    real_init = DeviceConfig.__init__

    def spy_init(self, *args, **kwargs):
        real_init(self, *args, **kwargs)
        captured["cfg"] = self

    monkeypatch.setattr(DeviceConfig, "__init__", spy_init)

    registry.upsert("aa:bb", {"host": "192.168.0.20"})  # no config, no credentials_hash
    client = TapoClient(registry=registry)
    results = client.lights()
    assert results[0]["online"] is True
    cfg = captured["cfg"]
    ctype = cfg.connection_type
    assert ctype.device_family.value == "SMART.TAPOBULB"
    assert ctype.encryption_type.value == "KLAP"
    assert ctype.login_version == 2


# -- control ------------------------------------------------------------------


def _client_with_light(monkeypatch, registry, light=None):
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    fake = FakeDevice(light=light if light is not None else FakeLight())
    device_cls = MagicMock()
    device_cls.connect = AsyncMock(return_value=fake)
    monkeypatch.setattr("tapo_client.lights.Device", device_cls)
    registry.upsert(fake.mac_address, {"host": fake.host, "credentials_hash": "h",
                                        "config": {"host": fake.host}, "alias": fake.alias})
    return TapoClient(registry=registry), fake


def test_control_on_off(monkeypatch, registry):
    client, fake = _client_with_light(monkeypatch, registry)
    result = client.control("office light", on=True)
    assert ("set_state", True) in fake.light.calls
    assert result["is_on"] is True


def test_hue_only_preserves_saturation_and_value(monkeypatch, registry):
    light = FakeLight(hsv=(120, 50, 80))
    client, fake = _client_with_light(monkeypatch, registry, light=light)
    client.control("office", hue=300)
    hsv_calls = [c for c in fake.light.calls if c[0] == "set_hsv"]
    assert len(hsv_calls) == 1
    _, h, s, v = hsv_calls[0]
    assert (h, s, v) == (300, 50, 80)


def test_hex_color_sets_hue_and_saturation(monkeypatch, registry):
    client, fake = _client_with_light(monkeypatch, registry)
    client.control("office", color="#ff88cc")
    hsv_calls = [c for c in fake.light.calls if c[0] == "set_hsv"]
    assert len(hsv_calls) == 1


def test_brightness_only_uses_brightness_setter(monkeypatch, registry):
    light = FakeLight(hsv=(200, 90, 40))
    client, fake = _client_with_light(monkeypatch, registry, light=light)
    client.control("office", brightness=75)
    assert ("set_brightness", 75) in fake.light.calls
    assert not [c for c in fake.light.calls if c[0] == "set_hsv"]


def test_color_temp_then_brightness_does_not_rewrite_hsv(monkeypatch, registry):
    client, fake = _client_with_light(monkeypatch, registry)
    client.control("office", color_temp=2700, brightness=50)
    assert [c[0] for c in fake.light.calls] == ["set_color_temp", "set_brightness"]


@pytest.mark.parametrize("kw", [{"brightness": 101}, {"brightness": -1}, {"hue": 361}, {"saturation": 200},
                                {"color_temp": 5}, {"value": "high"}])
def test_out_of_range_values_rejected(monkeypatch, registry, kw):
    client, fake = _client_with_light(monkeypatch, registry)
    with pytest.raises(TapoError):
        client.control("office", **kw)
    assert fake.light.calls == []


def test_white_only_rejects_color(monkeypatch, registry):
    light = FakeLight(hsv=None)
    client, fake = _client_with_light(monkeypatch, registry, light=light)
    with pytest.raises(TapoError, match="does not support color"):
        client.control("office", hue=100)


def test_unknown_target_errors(monkeypatch, registry):
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    client = TapoClient(registry=registry)
    with pytest.raises(TapoError, match="No light matching"):
        client.control("ghost")


def test_ambiguous_target_errors(monkeypatch, registry):
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    registry.upsert("aa:bb", {"host": "192.168.0.20", "alias": "Twin"})
    registry.upsert("cc:dd", {"host": "192.168.0.21", "alias": "Twin"})
    client = TapoClient(registry=registry)
    with pytest.raises(TapoError, match="Multiple lights"):
        client.control("twin")


def test_forget_refuses_ambiguous_target(monkeypatch, registry):
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    registry.upsert("aa:bb", {"host": "192.168.0.20", "alias": "Twin"})
    registry.upsert("cc:dd", {"host": "192.168.0.21", "alias": "Twin"})
    client = TapoClient(registry=registry)
    with pytest.raises(TapoError, match="Multiple lights"):
        client.forget("twin")
    assert len(registry.load()) == 2
    assert client.forget("192.168.0.21") == ["Twin"]
    assert list(registry.load()) == ["aa:bb"]


def test_forget_unknown_errors(monkeypatch, registry):
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    client = TapoClient(registry=registry)
    with pytest.raises(TapoError):
        client.forget("ghost")


# -- backoff --------------------------------------------------------------------


def test_backoff_after_repeated_failures(monkeypatch, registry):
    """Backoff only counts failures made while presenting credentials (lockout risk)."""
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    monkeypatch.setenv("TAPO_EMAIL", "user@example.com")
    monkeypatch.setenv("TAPO_PASSWORD", "wrong-password")
    device_cls = MagicMock()
    device_cls.connect = AsyncMock(side_effect=AuthenticationError("bad credentials"))
    monkeypatch.setattr("tapo_client.lights.Device", device_cls)
    discover = MagicMock()
    discover.discover_single = AsyncMock(side_effect=AuthenticationError("bad credentials"))
    monkeypatch.setattr("tapo_client.lights.Discover", discover)

    registry.upsert("aa:bb", {"host": "192.168.0.20", "credentials_hash": "h", "config": {"host": "192.168.0.20"}})
    client = TapoClient(registry=registry)

    for _ in range(3):  # burn through the retry budget
        results = client.lights()
        assert results[0]["online"] is False

    from tapo_client.lights import _backoff_note

    note = _backoff_note("192.168.0.20")
    assert note is not None and "backing off" in note


def test_no_backoff_when_no_credentials_presented(monkeypatch, registry):
    """Repeated failures while unpaired must not trigger backoff: the fix is to set
    TAPO_EMAIL/TAPO_PASSWORD, and that has to work on the very next call."""
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    device_cls = MagicMock()
    device_cls.connect = AsyncMock(side_effect=OSError("challenge failed"))
    monkeypatch.setattr("tapo_client.lights.Device", device_cls)

    registry.upsert("aa:bb", {"host": "192.168.0.20"})  # no config, no credentials_hash
    client = TapoClient(registry=registry)

    for _ in range(5):
        results = client.lights()
        assert results[0]["online"] is False
        assert "not paired yet" in results[0]["error"]

    from tapo_client.lights import _backoff_note

    assert _backoff_note("192.168.0.20") is None  # unpaired state never backs off


def test_unpaired_hint_when_connection_fails_without_auth_material(monkeypatch, registry):
    """A bulb that demands auth but has no stored session and no password gets the friendly hint."""
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    device_cls = MagicMock()
    device_cls.connect = AsyncMock(side_effect=OSError("Device response did not match our challenge"))
    monkeypatch.setattr("tapo_client.lights.Device", device_cls)

    registry.upsert("aa:bb", {"host": "192.168.0.20"})  # no config, no credentials_hash
    client = TapoClient(registry=registry)
    results = client.lights()
    assert results[0]["online"] is False
    assert "not paired yet" in results[0]["error"]
    assert "TAPO_EMAIL" in results[0]["error"]


def test_stale_session_self_heals_with_password(monkeypatch, registry):
    """Stored session goes stale (password changed): the password retry re-pairs and caches the new hash."""
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    monkeypatch.setenv("TAPO_EMAIL", "user@example.com")
    monkeypatch.setenv("TAPO_PASSWORD", "new-password")
    device_cls = MagicMock()
    device_cls.connect = AsyncMock(side_effect=OSError("stale session"))  # cached path always fails
    monkeypatch.setattr("tapo_client.lights.Device", device_cls)
    fresh = FakeDevice(credentials_hash="fresh-hash")
    discover = MagicMock()

    async def fake_single(host, **kw):
        return fresh

    discover.discover_single = fake_single
    monkeypatch.setattr("tapo_client.lights.Discover", discover)

    registry.upsert("aa:bb", {"host": "192.168.0.20", "credentials_hash": "stale",
                              "config": {"host": "192.168.0.20"}})
    client = TapoClient(registry=registry)
    results = client.lights()
    assert results[0]["online"] is True
    stored = registry.load()
    assert stored[fresh.mac_address]["credentials_hash"] == "fresh-hash"


def test_cached_session_preferred_over_password(monkeypatch, registry):
    """With a working cached session AND credentials set, no handshake happens per call."""
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    monkeypatch.setenv("TAPO_EMAIL", "user@example.com")
    monkeypatch.setenv("TAPO_PASSWORD", "hunter2")
    fake = FakeDevice(credentials_hash="abc123")
    device_cls = MagicMock()
    device_cls.connect = AsyncMock(return_value=fake)
    monkeypatch.setattr("tapo_client.lights.Device", device_cls)
    discover = MagicMock()
    discover.discover_single = AsyncMock(side_effect=AssertionError("must not pair when cache works"))
    monkeypatch.setattr("tapo_client.lights.Discover", discover)

    registry.upsert("aa:bb", {"host": "192.168.0.20", "credentials_hash": "abc123",
                              "config": {"host": "192.168.0.20"}})
    client = TapoClient(registry=registry)
    results = client.lights()
    assert results[0]["online"] is True
    assert discover.discover_single.await_count == 0


def test_connections_are_closed_after_use(monkeypatch, registry):
    """Every connected device gets disconnected (frees its aiohttp session)."""
    client, fake = _client_with_light(monkeypatch, registry)
    client.lights()
    assert fake.disconnect.await_count == 1
    client.control("office", on=True)
    assert fake.disconnect.await_count == 2


def test_offline_device_does_not_trigger_backoff(monkeypatch, registry):
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    monkeypatch.setenv("TAPO_EMAIL", "user@example.com")
    monkeypatch.setenv("TAPO_PASSWORD", "hunter2")
    device_cls = MagicMock()
    device_cls.connect = AsyncMock(side_effect=OSError("connection refused"))
    monkeypatch.setattr("tapo_client.lights.Device", device_cls)
    discover = MagicMock()
    discover.discover_single = AsyncMock(side_effect=OSError("no route"))
    monkeypatch.setattr("tapo_client.lights.Discover", discover)
    registry.upsert("aa:bb", {"host": "192.168.0.77", "config": {"host": "192.168.0.77"}})
    client = TapoClient(registry=registry)
    for _ in range(4):
        client.lights()

    from tapo_client.lights import _backoff_note

    assert _backoff_note("192.168.0.77") is None


def test_pairing_update_failure_closes_device(monkeypatch, registry):
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    monkeypatch.setenv("TAPO_EMAIL", "user@example.com")
    monkeypatch.setenv("TAPO_PASSWORD", "hunter2")
    fake = FakeDevice()
    fake.update = AsyncMock(side_effect=OSError("boom"))
    discover = MagicMock()
    discover.discover_single = AsyncMock(return_value=fake)
    monkeypatch.setattr("tapo_client.lights.Discover", discover)
    registry.upsert("aa:bb", {"host": "192.168.0.20"})
    TapoClient(registry=registry).lights()
    assert fake.disconnect.await_count >= 1


def test_discovered_devices_are_closed(monkeypatch, registry):
    monkeypatch.setenv("TAPO_REGISTRY", registry.path)
    found = FakeDevice(host="192.168.0.30")
    discover = MagicMock()
    discover.discover = AsyncMock(return_value={"192.168.0.30": found})
    monkeypatch.setattr("tapo_client.lights.Discover", discover)
    device_cls = MagicMock()
    device_cls.connect = AsyncMock(side_effect=OSError("offline"))
    monkeypatch.setattr("tapo_client.lights.Device", device_cls)
    TapoClient(registry=registry).lights(rescan=True)
    assert found.disconnect.await_count >= 1
