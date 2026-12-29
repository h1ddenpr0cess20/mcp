import pytest

from design_client import DesignError, joints


@pytest.mark.parametrize("diameter", [6, 10, 16])
def test_ball_snaps_in_and_moves_freely_once_seated(diameter):
    parts = joints.ball_socket(diameter, 0.2)
    info = parts["_info"]
    # The mouth is narrower than the ball, so it snaps (and holds).
    assert 0 < info["snap_interference_mm"] < 0.1 * diameter
    assert info["mouth_diameter_mm"] < diameter
    assert info["tilt_degrees"] > 20
    # Seat the ball at the cavity center, neck pointing out through the
    # mouth as in use: it must not touch the socket.
    ball, socket = parts["ball"], parts["socket"]
    ball_centre = ball.bounding_box()[5] - diameter / 2
    wall = max(1.6, 0.2 * diameter)
    cavity_centre = wall + diameter / 2 + 0.2
    seated = ball.mirror((0, 0, 1)).translate((0, 0, cavity_centre + ball_centre))
    assert (seated ^ socket).volume() == pytest.approx(0, abs=1e-6)
    assert seated.min_gap(socket, 1.0) == pytest.approx(0.2, abs=0.02)


def test_socket_has_flex_slots():
    socket = joints.ball_socket(10, 0.2)["socket"]
    assert len(socket.decompose()) == 1
    # Four fingers mean the cross-section near the top splits into four pieces.
    top = socket.bounding_box()[5]
    assert len(socket.slice(top - 0.3).decompose()) == 4


def test_ball_joint_needs_a_printable_size():
    with pytest.raises(DesignError, match="at least 4"):
        joints.ball_socket(3, 0.2)


def test_peg_fits_its_hole():
    parts = joints.peg(5, 10, 0.2)
    assert parts["_info"]["hole_diameter_mm"] == pytest.approx(5.4)
    assert (parts["peg"] - parts["hole"]).volume() == pytest.approx(0, abs=1e-6)
    assert parts["hole"].bounding_box()[5] > parts["peg"].bounding_box()[5]


def test_enclosure_lid_drops_into_the_box():
    parts = joints.enclosure(60, 40, 30, 2, 2, 3, 0.2)
    box, lid = parts["box"], parts["lid"]
    assert parts["_info"]["outside_mm"] == [64, 44, 32]
    # Flip the lid lip-down and set it on the box: it must not collide.
    x0, y0, _, x1, y1, z1 = lid.bounding_box()
    flipped = lid.translate((-(x0 + x1) / 2, -(y0 + y1) / 2, 0)).mirror((0, 0, 1))
    seated = flipped.translate((0, 0, 32 + 2))  # plate thickness above the rim
    assert (seated ^ box).volume() == pytest.approx(0, abs=1e-6)
    assert box.genus() == 0


def test_enclosure_too_small_for_a_lid():
    with pytest.raises(DesignError, match="too small"):
        joints.enclosure(2, 2, 5, 2, 2, 0, 0.2)
