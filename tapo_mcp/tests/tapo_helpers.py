"""Fake python-kasa objects for offline tests."""

from unittest.mock import AsyncMock


class FakeLight:
    """Records calls; hsv is a tuple or None for white-only bulbs."""

    def __init__(self, hsv=(0, 0, 100), brightness=50):
        self.calls = []
        self.hsv = hsv
        self.brightness = brightness
        self.is_on = False

    async def set_state(self, state: bool):
        self.calls.append(("set_state", state))
        self.is_on = state

    async def set_brightness(self, brightness: int):
        self.calls.append(("set_brightness", brightness))
        self.brightness = brightness

    async def set_hsv(self, hue, saturation, value):
        self.calls.append(("set_hsv", hue, saturation, value))
        self.hsv = (hue, saturation, value)

    async def set_color_temp(self, temp: int):
        self.calls.append(("set_color_temp", temp))


class FakeConfig:
    def __init__(self, host="192.168.0.20"):
        self._host = host

    def to_dict(self):
        return {"host": self._host}


class FakeDevice:
    """Stands in for a connected kasa Device."""

    def __init__(self, host="192.168.0.20", alias="Office Light", model="L530", mac_address="AA-BB-CC-DD-EE-FF",
                 credentials_hash="", light=None):
        self.host = host
        self.alias = alias
        self.model = model
        self.mac_address = mac_address
        self.credentials_hash = credentials_hash
        self.config = FakeConfig(host)
        self.light = light if light is not None else FakeLight()
        self.update = AsyncMock(return_value=None)
        self.disconnect = AsyncMock(return_value=None)
