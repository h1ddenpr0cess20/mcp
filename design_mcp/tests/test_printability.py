import manifold3d as mf
import pytest

from design_client.printability import Printer, analyze, fits


@pytest.fixture
def p1s():
    return Printer()


def test_p1s_defaults(p1s):
    assert p1s.as_dict() == {"name": "Bambu Lab P1S", "build_volume_mm": [256.0, 256.0, 256.0], "nozzle_mm": 0.4}


def test_printer_from_env(monkeypatch):
    monkeypatch.setenv("PRINTER_NAME", "A1 mini")
    monkeypatch.setenv("PRINTER_BED_X", "180")
    monkeypatch.setenv("PRINTER_BED_Z", "oops")
    printer = Printer.from_env()
    assert printer.name == "A1 mini" and printer.bed_x == 180 and printer.bed_z == 256


def test_a_plain_block_is_printable(p1s):
    report = analyze(mf.Manifold.cube((40, 30, 20)), p1s)
    assert report["printable"] is True
    assert report["warnings"] == []
    assert report["volume_cm3"] == pytest.approx(24)
    assert report["pla_grams_if_solid"] == pytest.approx(29.8, abs=0.1)
    assert report["bed_contact_mm2"] == pytest.approx(1200)


def test_too_big_for_the_bed(p1s):
    big = mf.Manifold.cube((300, 20, 20))
    assert not fits(big, p1s)
    report = analyze(big, p1s)
    assert report["fits_build_volume"] is False
    assert "Too big" in report["warnings"][0]


def test_fit_allows_turning_ninety_degrees():
    printer = Printer(bed_x=200, bed_y=100, bed_z=100)
    assert fits(mf.Manifold.cube((90, 190, 50)), printer)


def test_floating_piece_is_flagged(p1s):
    solid = mf.Manifold.cube((10, 10, 10)) + mf.Manifold.cube((5, 5, 5)).translate((30, 0, 20))
    report = analyze(solid, p1s)
    assert report["pieces"] == 2
    assert any("float" in w for w in report["warnings"])


def test_separate_pieces_on_the_bed_are_only_a_tip(p1s):
    solid = mf.Manifold.cube((10, 10, 10)) + mf.Manifold.cube((10, 10, 10)).translate((30, 0, 0))
    report = analyze(solid, p1s)
    assert report["printable"] is True
    assert any("separate pieces" in t for t in report["tips"])


def test_thin_side_walls_are_flagged(p1s):
    tube = mf.Manifold.cylinder(20, 10, 10, 128) - mf.Manifold.cylinder(22, 9.75, 9.75, 128).translate((0, 0, -1))
    report = analyze(tube, p1s)
    assert report["printable"] is False
    assert report["thinnest_wall_mm"] == pytest.approx(0.25, abs=0.05)


def test_a_thin_flat_plate_is_fine_at_two_layers(p1s):
    assert analyze(mf.Manifold.cube((30, 30, 0.4)), p1s)["printable"] is True
    report = analyze(mf.Manifold.cube((30, 30, 0.2)), p1s)
    assert any("two layers" in w for w in report["warnings"])


def test_sharp_edges_are_not_mistaken_for_thin_walls(p1s):
    wedge = mf.Manifold.hull_points([[0, 0, 0], [40, 0, 0], [0, 20, 0], [40, 20, 0], [0, 20, 20], [40, 20, 20]])
    assert analyze(wedge, p1s)["printable"] is True


def test_overhangs_and_a_point_on_the_bed(p1s):
    ball = mf.Manifold.sphere(15, 96).translate((0, 0, 15))
    report = analyze(ball, p1s)
    assert report["overhang_area_mm2"] > 100
    assert any("supports" in t for t in report["tips"])
    assert any("touches the bed" in w for w in report["warnings"])


def test_lifted_part_reports_not_on_bed(p1s):
    assert analyze(mf.Manifold.cube((10, 10, 10)).translate((0, 0, 5)), p1s)["on_bed"] is False
