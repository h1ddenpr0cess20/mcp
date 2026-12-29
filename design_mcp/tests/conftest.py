"""Shared fixtures. Everything runs for real: the geometry kernel is fast
enough that no fakes are needed, and files go to a temporary folder."""

import pytest


@pytest.fixture
def design_env(monkeypatch, tmp_path):
    for name in ("PRINTER_NAME", "PRINTER_BED_X", "PRINTER_BED_Y", "PRINTER_BED_Z", "PRINTER_NOZZLE",
                 "DESIGN_CLEARANCE", "DESIGN_MAX_PARTS", "DESIGN_MAX_TRIANGLES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FILES_DIR", str(tmp_path / "out"))
    return tmp_path


@pytest.fixture
def client(design_env):
    from design_client import DesignClient

    return DesignClient()
