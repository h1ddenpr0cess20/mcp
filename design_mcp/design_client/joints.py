"""Ready-made printable mechanisms: snap joints, pegs, and enclosures.

Each builder returns a dict of named solids, positioned with the same
convention as shapes: centered on (0, 0), bottom at z = 0.
"""

import math

import manifold3d as mf

from .errors import DesignError
from .shapes import _positive, rounded_rect, segments_for

DEFAULT_CLEARANCE = 0.2  # mm, a snug sliding fit on a tuned P1S with PLA


def ball_socket(diameter: float, clearance: float, neck_length: float = 0.0) -> dict[str, mf.Manifold]:
    """A snap-together ball joint, like an action figure's.

    ``ball``: a sphere on a neck, the neck's flat end at z = 0 to join onto a limb.
    ``socket``: a slotted cup, its flat bottom at z = 0, opening upward. The
    opening is narrower than the ball, so the ball snaps in and the slots let
    the cup flex. Print both with the ball upright.
    """
    d = _positive(diameter, "diameter")
    if d < 4:
        raise DesignError("diameter must be at least 4 mm for a ball joint to print and snap.")
    r_ball = d / 2
    r_cav = r_ball + clearance
    neck_d = 0.5 * d
    neck_len = neck_length if neck_length > 0 else 0.5 * d
    n = segments_for(d)

    centre = neck_len + r_ball * 0.85
    ball = mf.Manifold.sphere(r_ball, n).translate((0, 0, centre))
    neck = mf.Manifold.cylinder(centre, neck_d / 2, neck_d / 2, segments_for(neck_d))
    ball_part = ball + neck

    wall = max(1.6, 0.2 * d)
    cup_centre = wall + r_cav
    cup_top = cup_centre + 0.45 * r_cav
    outer = mf.Manifold.cylinder(cup_top, r_cav + wall, r_cav + wall, segments_for(2 * (r_cav + wall)))
    cavity = mf.Manifold.sphere(r_cav, n).translate((0, 0, cup_centre))
    mouth = math.sqrt(r_cav ** 2 - (cup_top - cup_centre) ** 2)
    slot_w = max(1.0, 0.12 * d)
    slot_depth = cup_top - cup_centre + 0.15 * r_cav
    slot = mf.Manifold.cube((2 * (r_cav + wall) + 2, slot_w, slot_depth + 1), True).translate(
        (0, 0, cup_top - slot_depth / 2 + 0.5))
    slots = slot + slot.rotate((0, 0, 90))
    socket = outer - cavity - slots
    interference = r_ball - mouth
    return {
        "ball": ball_part,
        "socket": socket,
        "_info": {
            "ball_diameter_mm": round(d, 3),
            "cavity_diameter_mm": round(2 * r_cav, 3),
            "mouth_diameter_mm": round(2 * mouth, 3),
            "snap_interference_mm": round(interference, 3),
            "neck_diameter_mm": round(neck_d, 3),
            "tilt_degrees": round(max(0.0, math.degrees(
                math.acos(min(1.0, (neck_d / 2) / r_cav)) - math.atan2(cup_top - cup_centre, mouth))), 1),
        },
    }


def peg(diameter: float, length: float, clearance: float) -> dict[str, mf.Manifold]:
    """A round alignment or press-fit peg and the hole cutter it fits.

    ``peg``: a cylinder with a chamfered tip, base at z = 0, pointing up.
    ``hole``: a cutter, slightly larger by the clearance and a little deeper,
    from z = -0.01 upward. Put its bottom on the face to drill into and
    subtract it from that part.
    """
    d = _positive(diameter, "diameter")
    length = _positive(length or 2 * d, "length")
    chamfer = min(0.6, d * 0.15, length * 0.25)
    n = segments_for(d)
    body = mf.Manifold.cylinder(length - chamfer, d / 2, d / 2, n)
    tip = mf.Manifold.cylinder(chamfer, d / 2, d / 2 - chamfer, n).translate((0, 0, length - chamfer))
    hole_d = d + 2 * clearance
    hole = mf.Manifold.cylinder(length + 0.5 + 0.01, hole_d / 2, hole_d / 2, segments_for(hole_d)).translate((0, 0, -0.01))
    return {"peg": body + tip, "hole": hole,
            "_info": {"peg_diameter_mm": round(d, 3), "hole_diameter_mm": round(hole_d, 3),
                      "hole_depth_mm": round(length + 0.5, 3)}}


def enclosure(width: float, depth: float, height: float, wall: float, floor: float,
              corner_radius: float, clearance: float, lid: bool = True) -> dict[str, mf.Manifold]:
    """An open-top box with the given inside size, and a lid with a locating lip.

    ``box``: bottom at z = 0. ``lid``: a plate with a lip that drops into the
    box opening, lying lip-up next to the box so both print without supports.
    """
    w, d, h = _positive(width, "width"), _positive(depth, "depth"), _positive(height, "height")
    wall = _positive(wall, "wall")
    floor = _positive(floor, "floor")
    outer_r = corner_radius + wall if corner_radius > 0 else 0.0
    outer = rounded_rect(w + 2 * wall, d + 2 * wall, outer_r).extrude(floor + h)
    inner = rounded_rect(w, d, corner_radius).extrude(h + 1).translate((0, 0, floor))
    parts: dict = {"box": outer - inner}
    info = {"inside_mm": [w, d, h], "outside_mm": [w + 2 * wall, d + 2 * wall, floor + h]}
    if lid:
        plate_t = max(wall, 1.6)
        lip_h = min(max(3.0, h * 0.15), h)
        lip_wall = max(1.2, wall * 0.6)
        lip_w, lip_d = w - 2 * clearance, d - 2 * clearance
        if lip_w <= 2 * lip_wall or lip_d <= 2 * lip_wall:
            raise DesignError("The box is too small inside for a lid lip; make it bigger or set lid=false.")
        lip_r = max(corner_radius - clearance, 0)
        lip = (rounded_rect(lip_w, lip_d, lip_r).extrude(lip_h)
               - rounded_rect(lip_w - 2 * lip_wall, lip_d - 2 * lip_wall, max(lip_r - lip_wall, 0)).extrude(lip_h + 1)
               .translate((0, 0, -0.5)))
        plate = rounded_rect(w + 2 * wall, d + 2 * wall, outer_r).extrude(plate_t)
        parts["lid"] = (plate + lip.translate((0, 0, plate_t))).translate((w + 2 * wall + 10, 0, 0))
        info["lid_lip_clearance_mm"] = clearance
    parts["_info"] = info
    return parts
