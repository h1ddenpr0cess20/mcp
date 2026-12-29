import math

import pytest

from design_client import DesignError
from design_client.shapes import SHAPES, build_shape, outline_section, place, segments_for, text_section

SIZES = dict(width=20, depth=10, height=5, diameter=12, inner_diameter=6, thickness=3, corner_radius=2)


def size(solid):
    x0, y0, z0, x1, y1, z1 = solid.bounding_box()
    return [round(x1 - x0, 3), round(y1 - y0, 3), round(z1 - z0, 3)]


@pytest.mark.parametrize("shape", SHAPES)
def test_every_shape_builds_a_solid(shape):
    solid = build_shape(shape, **SIZES)
    assert not solid.is_empty()
    assert solid.volume() > 0
    assert solid.genus() >= 0


def test_box_and_cylinder_sizes():
    assert size(build_shape("box", width=30, depth=20, height=10)) == [30, 20, 10]
    assert build_shape("box", width=30, depth=20, height=10).volume() == pytest.approx(6000)
    cyl = build_shape("cylinder", diameter=20, height=10)
    assert size(cyl) == [20, 20, 10]
    assert cyl.volume() == pytest.approx(math.pi * 100 * 10, rel=0.01)


def test_rounded_corners_take_off_volume():
    sharp = build_shape("box", width=30, depth=20, height=10)
    rounded = build_shape("box", width=30, depth=20, height=10, corner_radius=3)
    assert size(rounded) == [30, 20, 10]
    assert rounded.volume() < sharp.volume()


def test_tube_has_a_hole_and_torus_is_a_ring():
    assert build_shape("tube", diameter=20, inner_diameter=10, height=5).genus() == 1
    assert build_shape("torus", diameter=30, thickness=6).genus() == 1


def test_cone_comes_to_a_point_and_hemisphere_is_flat_down():
    cone = build_shape("cone", diameter=20, height=10)
    assert cone.volume() == pytest.approx(math.pi * 100 * 10 / 3, rel=0.02)
    dome = build_shape("hemisphere", diameter=20)
    assert dome.bounding_box()[2] == pytest.approx(0)
    assert size(dome)[2] == pytest.approx(10)


def test_aliases_work():
    assert size(build_shape("cube", width=5, depth=5, height=5)) == [5, 5, 5]
    assert build_shape("hexagon", diameter=10, height=3).num_tri() == 20


def test_place_centers_and_rests_on_z():
    solid = place(build_shape("sphere", diameter=10), x=5, y=-3, z=2)
    x0, y0, z0, x1, y1, z1 = solid.bounding_box()
    assert (x0 + x1) / 2 == pytest.approx(5)
    assert (y0 + y1) / 2 == pytest.approx(-3)
    assert z0 == pytest.approx(2)


@pytest.mark.parametrize("kwargs, message", [
    (dict(shape="box", width=-1, depth=1, height=1), "positive"),
    (dict(shape="box", width=5000, depth=1, height=1), "millimeters"),
    (dict(shape="tube", diameter=10, inner_diameter=12, height=1), "smaller"),
    (dict(shape="blob", width=1), "Unknown shape"),
    (dict(shape="prism", sides=2, diameter=5, height=1), "sides"),
])
def test_bad_sizes_are_explained(kwargs, message):
    with pytest.raises(DesignError, match=message):
        build_shape(**kwargs)


def test_segments_scale_with_size():
    assert segments_for(2) == 32
    assert segments_for(50) > segments_for(10)
    assert segments_for(1000) == 256
    assert segments_for(10, 12) == 12


def test_text_cap_height_matches_size():
    section = text_section("H", 10)
    x0, y0, x1, y1 = section.bounds()
    assert y1 - y0 == pytest.approx(10, abs=0.05)
    assert (x0 + x1) / 2 == pytest.approx(0, abs=1e-6)


def test_text_keeps_letter_holes():
    assert text_section("O", 10).extrude(2).genus() == 1


def test_text_errors():
    with pytest.raises(DesignError, match="empty"):
        text_section("  ", 10)
    with pytest.raises(DesignError, match="200"):
        text_section("x" * 201, 10)
    with pytest.raises(DesignError, match="Font file"):
        text_section("hi", 10, font="/no/such/font.ttf")


def test_outline_validation():
    assert outline_section([[0, 0], [10, 0], [0, 10]]).area() == pytest.approx(50)
    with pytest.raises(DesignError, match="three"):
        outline_section([[0, 0], [1, 1]])
    with pytest.raises(DesignError, match="area"):
        outline_section([[0, 0], [1, 1], [2, 2]])
