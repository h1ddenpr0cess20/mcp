import zipfile
from pathlib import Path

import pytest

from design_client import DesignError
from design_client.meshio import read_3mf


def test_create_returns_a_summary(client):
    part = client.create_shape("block", "box", width=20, depth=10, height=5, x=10, z=2)
    assert part["size_mm"] == [20, 10, 5]
    assert part["min_mm"] == [0, -5, 2]
    assert part["fits_printer"] is True
    assert part["volume_cm3"] == pytest.approx(1)
    assert client.list_parts()[0]["name"] == "block"


def test_names_are_checked(client):
    with pytest.raises(DesignError, match="Part names"):
        client.create_shape("bad name!", "box", width=1, depth=1, height=1)
    with pytest.raises(DesignError, match="No part named 'ghost'"):
        client.describe("ghost")


def test_union_removes_inputs_unless_kept(client):
    client.create_shape("a", "box", width=10, depth=10, height=10)
    client.create_shape("b", "box", width=10, depth=10, height=10, x=5)
    result = client.combine("ab", "a", ["b"], "union", keep_inputs=True)
    assert result["volume_cm3"] == pytest.approx(1.5)
    assert result["removed"] == []
    result = client.combine("ab2", "a", ["b"], "add")
    assert sorted(result["removed"]) == ["a", "b"]
    assert {p["name"] for p in client.list_parts()} == {"ab", "ab2"}


def test_subtract_and_intersect(client):
    client.create_shape("a", "box", width=10, depth=10, height=10)
    client.create_shape("b", "box", width=10, depth=10, height=10, x=5)
    assert client.combine("cut", "a", ["b"], "subtract", keep_inputs=True)["volume_cm3"] == pytest.approx(0.5)
    assert client.combine("both", "a", "b", "intersect", keep_inputs=True)["volume_cm3"] == pytest.approx(0.5)
    with pytest.raises(DesignError, match="operation"):
        client.combine("x", "a", ["b"], "explode")


def test_cut_that_removes_everything_is_an_error(client):
    client.create_shape("a", "box", width=10, depth=10, height=10)
    client.create_shape("big", "box", width=30, depth=30, height=30)
    with pytest.raises(DesignError, match="empty"):
        client.combine("none", "a", ["big"], "subtract")
    assert client.describe("a")["name"] == "a"


def test_holes(client):
    client.create_shape("plate", "box", width=40, depth=40, height=5)
    full = client.describe("plate")["volume_cm3"]
    through = client.add_hole("plate", 4, x=10, y=10)
    assert client.describe("plate")["genus"] == 1
    blind = client.add_hole("plate", 4, x=-10, y=-10, depth=2)
    assert client.describe("plate")["genus"] == 1
    assert full > through["volume_cm3"] > blind["volume_cm3"]
    client.add_hole("plate", 3.4, x=10, y=-10, countersink_diameter=6.5)
    client.add_hole("plate", 3.4, x=-10, y=10, counterbore_diameter=6, counterbore_depth=2, from_top=False)
    client.add_hole("plate", 2, y=0, z=2.5, axis="x")
    assert client.describe("plate")["genus"] == 4
    with pytest.raises(DesignError, match="misses"):
        client.add_hole("plate", 3, x=100, y=100)
    with pytest.raises(DesignError, match="axis"):
        client.add_hole("plate", 3, axis="w")


def test_transform(client):
    client.create_shape("bar", "box", width=40, depth=10, height=5)
    turned = client.transform("bar", rotate_z=90)
    assert turned["size_mm"] == [10, 40, 5]
    stood = client.transform("bar", rotate_y=90, place_on_bed=True)
    assert stood["size_mm"][2] == pytest.approx(10) and stood["min_mm"][2] == pytest.approx(0)
    moved = client.transform("bar", move_x=50, move_z=3)
    assert moved["min_mm"][2] == pytest.approx(3)
    centered = client.transform("bar", center=True, place_on_bed=True)
    assert centered["min_mm"][0] == pytest.approx(-centered["max_mm"][0])
    scaled = client.transform("bar", scale=2)
    assert scaled["size_mm"][2] == pytest.approx(20) and scaled["min_mm"][2] == pytest.approx(0)
    with pytest.raises(DesignError, match="positive"):
        client.transform("bar", scale=0)


def test_mirror_flips_in_place(client):
    client.extrude_outline("l", [[0, 0], [20, 0], [20, 4], [4, 4], [4, 20], [0, 20]], height=5)
    before = client.summary("l")
    after = client.transform("l", mirror="x")
    assert after["min_mm"] == before["min_mm"] and after["max_mm"] == before["max_mm"]
    with pytest.raises(DesignError, match="mirror"):
        client.transform("l", mirror="q")


def test_hollow_open_top_makes_a_cup(client):
    client.create_shape("cup", "cylinder", diameter=60, height=80)
    cup = client.hollow("cup", 2, open_top=True)
    assert cup["size_mm"] == [60, 60, 80]
    assert client.describe("cup")["genus"] == 0
    report = client.check(["cup"])["parts"]["cup"]
    assert 1.95 <= report["thinnest_wall_mm"] <= 2.9  # at least the wall asked for
    with pytest.raises(DesignError, match="too thin"):
        client.create_shape("sheet", "box", width=20, depth=20, height=1)
        client.hollow("sheet", 2)


def test_patterns(client):
    client.create_shape("pin", "cylinder", diameter=4, height=6)
    row = client.pattern("row", "pin", "linear", count=5, spacing=10)
    assert row["copies"] == 5 and row["size_mm"][0] == pytest.approx(44)
    grid = client.pattern("grid", "pin", "grid", count=3, count_y=2, spacing=10, spacing_y=8)
    assert grid["copies"] == 6 and grid["size_mm"][1] == pytest.approx(12)
    ring = client.pattern("ring", "pin", "circular", count=6, center_x=20, keep_source=False)
    assert ring["copies"] == 6 and client.describe("ring")["pieces"] == 6
    assert "pin" not in client.parts


def test_text_and_revolve(client):
    text = client.create_text("label", "HI", size=10, height=1, z=5)
    assert text["min_mm"][2] == pytest.approx(5)
    assert text["size_mm"][1] == pytest.approx(10, abs=0.1)
    vase = client.revolve_outline("vase", [[0, 0], [30, 0], [20, 60], [0, 60]])
    assert vase["size_mm"] == pytest.approx([60, 60, 60], abs=0.01)
    with pytest.raises(DesignError, match="positive side"):
        client.revolve_outline("bad", [[-3, 0], [-1, 0], [-1, 5]])


def test_twisted_extrusion(client):
    part = client.extrude_outline("twist", [[-10, -10], [10, -10], [10, 10], [-10, 10]], height=40,
                                  twist=90, top_scale=0.5)
    assert part["size_mm"][2] == pytest.approx(40)
    with pytest.raises(DesignError, match="twist"):
        client.extrude_outline("x", [[0, 0], [1, 0], [0, 1]], height=1, twist=99999)


def test_joints_and_enclosures_make_named_parts(client):
    joint = client.create_joint("hip", "ball_socket", diameter=10)
    assert set(joint["parts"]) == {"hip_ball", "hip_socket"}
    assert joint["clearance_mm"] == 0.2
    peg = client.create_joint("dowel", "peg", diameter=5, clearance=0.15)
    assert peg["joint"]["hole_diameter_mm"] == pytest.approx(5.3)
    box = client.create_enclosure("pi", 90, 60, 25)
    assert set(box["parts"]) == {"pi_box", "pi_lid"}
    with pytest.raises(DesignError, match="joint must"):
        client.create_joint("x", "hinge")


def test_default_clearance_from_env(monkeypatch, design_env):
    monkeypatch.setenv("DESIGN_CLEARANCE", "0.3")
    from design_client import DesignClient

    assert DesignClient().create_joint("j", "peg", diameter=4)["clearance_mm"] == 0.3


def test_export_3mf_lays_parts_out_on_the_plate(client):
    client.create_shape("a", "box", width=50, depth=50, height=10)
    client.create_shape("b", "cylinder", diameter=30, height=20, z=40)
    result = client.export(["a", "b"], "3mf", filename="my plate!")
    assert result["filename"] == "my_plate.3mf"
    assert result["fits_one_plate"] is True
    objects = read_3mf(Path(result["path"]).read_bytes())
    assert [name for name, _, _ in objects] == ["a", "b"]
    for _, verts, _ in objects:
        assert verts[:, 2].min() == pytest.approx(0, abs=1e-4)
        assert 0 <= verts[:, 0].min() and verts[:, 0].max() <= 256
    xs = [(v[:, 0].min(), v[:, 0].max()) for _, v, _ in objects]
    assert xs[0][1] < xs[1][0] or xs[1][1] < xs[0][0]  # side by side, not overlapping
    with zipfile.ZipFile(result["path"]) as zf:
        assert "3D/3dmodel.model" in zf.namelist()


def test_export_keeps_an_assembly_together(client):
    client.create_shape("base", "box", width=50, depth=50, height=10)
    client.create_shape("top", "cylinder", diameter=20, height=20, z=10)
    result = client.export(["base", "top"], "stl", arrange=False)
    assert result["format"] == "stl" and result["filename"].endswith(".stl")
    imported = client.import_mesh("back", result["path"])
    back = imported["parts"]["back"]
    assert back["size_mm"] == pytest.approx([50, 50, 30], abs=1e-3)
    assert back["min_mm"][0] == pytest.approx(128 - 25, abs=1e-3)


def test_export_warns_when_the_plate_is_full(client):
    for i in range(3):
        client.create_shape(f"slab{i}", "box", width=200, depth=200, height=2)
    result = client.export(["slab0", "slab1", "slab2"])
    assert result["fits_one_plate"] is False and "don't all fit" in result["note"]


def test_import_errors(client, tmp_path):
    with pytest.raises(DesignError, match="not found"):
        client.import_mesh("x", str(tmp_path / "missing.stl"))
    other = tmp_path / "model.obj"
    other.write_text("v 0 0 0")
    with pytest.raises(DesignError, match="Only .stl and .3mf"):
        client.import_mesh("x", str(other))


def test_check_several_parts(client):
    client.create_shape("ok", "box", width=20, depth=20, height=20)
    client.create_shape("huge", "box", width=300, depth=20, height=20)
    report = client.check(["ok", "huge"])
    assert report["parts"]["ok"]["printable"] is True
    assert report["parts"]["huge"]["printable"] is False
    assert report["all_printable"] is False
    assert report["fits_one_plate"] is False


def test_delete_and_copy(client):
    client.create_shape("a", "box", width=1, depth=1, height=1)
    client.copy_part("a", "b")
    assert client.delete_part("a") == "a"
    assert [p["name"] for p in client.list_parts()] == ["b"]
    client.delete_part("*")
    assert client.list_parts() == []


def test_part_limit(monkeypatch, design_env):
    monkeypatch.setenv("DESIGN_MAX_PARTS", "1")
    from design_client import DesignClient

    c = DesignClient()
    c.create_shape("a", "box", width=1, depth=1, height=1)
    with pytest.raises(DesignError, match="delete some"):
        c.create_shape("b", "box", width=1, depth=1, height=1)
