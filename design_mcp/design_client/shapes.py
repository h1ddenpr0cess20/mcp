"""Builders for parametric solids, all in millimeters.

Placement convention for every new solid: centered on (x, y), with its lowest
point at z. With the defaults that puts it in the middle of the plate, resting
on the bed, which is what a slicer expects.
"""

import math
import os

import manifold3d as mf
import numpy as np

from .errors import DesignError

MAX_DIMENSION = 2000.0  # mm; anything bigger is almost certainly a units mistake
CHORD = 0.4  # mm of arc per segment, about one 0.4 mm nozzle line

SHAPES = ("box", "rounded_box", "cylinder", "cone", "tube", "sphere", "hemisphere",
          "torus", "prism", "pyramid", "wedge")


def segments_for(diameter: float, requested: int = 0) -> int:
    """Segments for a circle: fine enough that facets don't show in a print."""
    if requested:
        if not 3 <= requested <= 512:
            raise DesignError("segments must be between 3 and 512.")
        return int(requested)
    n = math.ceil(math.pi * diameter / CHORD)
    n = max(32, min(256, n))
    return int(math.ceil(n / 4) * 4)


def _positive(value: float, label: str) -> float:
    if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise DesignError(f"{label} must be a positive number of millimeters.")
    if value > MAX_DIMENSION:
        raise DesignError(f"{label} is {value:g} mm, which is larger than {MAX_DIMENSION:g} mm. "
                          "All sizes are in millimeters.")
    return float(value)


def _finite(value: float, label: str) -> float:
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        raise DesignError(f"{label} must be a number.")
    if abs(value) > 10 * MAX_DIMENSION:
        raise DesignError(f"{label} is too far from the origin ({value:g} mm).")
    return float(value)


def place(solid: mf.Manifold, x: float = 0.0, y: float = 0.0, z: float = 0.0) -> mf.Manifold:
    """Move a solid so its bounding box is centered on (x, y) with its bottom at z."""
    if solid.is_empty():
        raise DesignError("The shape came out empty; check its dimensions.")
    x0, y0, z0, x1, y1, z1 = solid.bounding_box()
    return solid.translate((_finite(x, "x") - (x0 + x1) / 2,
                            _finite(y, "y") - (y0 + y1) / 2,
                            _finite(z, "z") - z0))


def rounded_rect(width: float, depth: float, radius: float, segments: int = 0) -> mf.CrossSection:
    """A centered rectangle with rounded corners (radius 0 for square corners)."""
    rect = mf.CrossSection.square((width, depth), True)
    if radius <= 0:
        return rect
    radius = min(radius, width / 2 - 1e-3, depth / 2 - 1e-3)
    if radius <= 0:
        return rect
    core = mf.CrossSection.square((width - 2 * radius, depth - 2 * radius), True)
    return core.offset(radius, mf.JoinType.Round, quality=segments_for(2 * radius, segments))


def build_shape(shape: str, width: float = 0, depth: float = 0, height: float = 0,
                diameter: float = 0, top_diameter: float = -1, inner_diameter: float = 0,
                thickness: float = 0, corner_radius: float = 0, sides: int = 0,
                segments: int = 0) -> mf.Manifold:
    """Build a primitive at the origin. Use ``place`` to position it."""
    shape = (shape or "").strip().lower().replace(" ", "_").replace("-", "_")
    aliases = {"cube": "box", "block": "box", "plate": "box", "rounded_cube": "rounded_box",
               "ball": "sphere", "dome": "hemisphere", "ring": "torus", "donut": "torus",
               "pipe": "tube", "hollow_cylinder": "tube", "polygon": "prism", "hexagon": "prism",
               "ramp": "wedge", "rod": "cylinder"}
    shape = aliases.get(shape, shape)
    if corner_radius < 0:
        raise DesignError("corner_radius can't be negative.")

    if shape == "box":
        w, d, h = _positive(width, "width"), _positive(depth, "depth"), _positive(height, "height")
        if corner_radius > 0:
            return rounded_rect(w, d, corner_radius, segments).extrude(h)
        return mf.Manifold.cube((w, d, h))

    if shape == "rounded_box":
        w, d, h = _positive(width, "width"), _positive(depth, "depth"), _positive(height, "height")
        r = corner_radius or min(w, d, h) * 0.1
        r = min(r, w / 2, d / 2, h / 2) * 0.999
        n = segments_for(2 * r, segments)
        ball = mf.Manifold.sphere(r, n)
        corners = [ball.translate((sx * (w / 2 - r), sy * (d / 2 - r), sz * (h / 2 - r)))
                   for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
        return mf.Manifold.batch_hull(corners)

    if shape in ("cylinder", "cone"):
        dia, h = _positive(diameter, "diameter"), _positive(height, "height")
        top = dia if (shape == "cylinder" and top_diameter < 0) else max(top_diameter, 0)
        if shape == "cone" and top_diameter < 0:
            top = 0.0
        if top > MAX_DIMENSION:
            raise DesignError("top_diameter is too large.")
        return mf.Manifold.cylinder(h, dia / 2, top / 2, segments_for(max(dia, top), segments))

    if shape == "tube":
        dia, h = _positive(diameter, "diameter"), _positive(height, "height")
        inner = _positive(inner_diameter, "inner_diameter")
        if inner >= dia:
            raise DesignError("inner_diameter must be smaller than diameter.")
        n = segments_for(dia, segments)
        ring = mf.CrossSection.circle(dia / 2, n) - mf.CrossSection.circle(inner / 2, n)
        return ring.extrude(h)

    if shape in ("sphere", "hemisphere"):
        dia = _positive(diameter, "diameter")
        ball = mf.Manifold.sphere(dia / 2, segments_for(dia, segments))
        if shape == "sphere":
            return ball
        return ball.trim_by_plane((0, 0, 1), 0.0)

    if shape == "torus":
        dia = _positive(diameter, "diameter (the ring's centerline)")
        tube = _positive(thickness, "thickness (the ring's tube diameter)")
        if tube >= dia:
            raise DesignError("thickness must be smaller than diameter, or the ring has no hole.")
        circle = mf.CrossSection.circle(tube / 2, segments_for(tube, segments)).translate((dia / 2, 0))
        return mf.Manifold.revolve(circle, segments_for(dia + tube, segments))

    if shape in ("prism", "pyramid"):
        n = int(sides or (6 if shape == "prism" else 4))
        if not 3 <= n <= 128:
            raise DesignError("sides must be between 3 and 128.")
        dia, h = _positive(diameter, "diameter (corner to corner)"), _positive(height, "height")
        angles = np.linspace(0, 2 * math.pi, n, endpoint=False) + (math.pi / n if n % 2 == 0 else math.pi / 2)
        pts = np.column_stack([np.cos(angles), np.sin(angles)]) * dia / 2
        section = mf.CrossSection(pts)
        top = (0.0, 0.0) if shape == "pyramid" else (1.0, 1.0)
        return section.extrude(h, scale_top=top)

    if shape == "wedge":
        w, d, h = _positive(width, "width"), _positive(depth, "depth"), _positive(height, "height")
        # A ramp: flat bottom, low edge along -Y, vertical face at +Y.
        return mf.Manifold.hull_points(np.array([
            [0, 0, 0], [w, 0, 0], [0, d, 0], [w, d, 0], [0, d, h], [w, d, h]], dtype=np.float64))

    raise DesignError(f"Unknown shape '{shape}'. Choose one of: {', '.join(SHAPES)}.")


# --- outlines and text -------------------------------------------------------

def outline_section(points, label: str = "points") -> mf.CrossSection:
    """A 2D region from a list of [x, y] points (one closed outline)."""
    try:
        pts = np.asarray(points, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise DesignError(f"{label} must be a list of [x, y] pairs in millimeters.") from exc
    if pts.ndim != 2 or pts.shape[1] != 2 or len(pts) < 3:
        raise DesignError(f"{label} must be a list of at least three [x, y] pairs.")
    if len(pts) > 10000:
        raise DesignError(f"{label} has more than 10000 points.")
    if not np.isfinite(pts).all() or np.abs(pts).max() > MAX_DIMENSION:
        raise DesignError(f"{label} must be finite and within {MAX_DIMENSION:g} mm.")
    section = mf.CrossSection(pts)
    if section.is_empty() or section.area() <= 0:
        raise DesignError(f"{label} doesn't enclose any area (are the points in a line?).")
    return section


def _font_properties(font: str, bold: bool):
    from matplotlib.font_manager import FontProperties

    weight = "bold" if bold else "normal"
    if font and (os.sep in font or font.lower().endswith((".ttf", ".otf"))):
        path = os.path.expanduser(font)
        if not os.path.isfile(path):
            raise DesignError(f"Font file not found: {font}")
        return FontProperties(fname=path, weight=weight)
    return FontProperties(family=font or "DejaVu Sans", weight=weight)


def text_section(text: str, size: float, font: str = "", bold: bool = False,
                 spacing: float = 1.0) -> mf.CrossSection:
    """Outline of a text string, centered on the origin. size is the cap height in mm."""
    from matplotlib.textpath import TextPath

    if not text or not text.strip():
        raise DesignError("text is empty.")
    if len(text) > 200:
        raise DesignError("text is limited to 200 characters per call.")
    size = _positive(size, "size")
    props = _font_properties(font, bold)
    lines = text.split("\n")
    # TextPath sizes by em; pick the font size that makes a capital H `size` tall.
    probe = TextPath((0, 0), "H", size=100, prop=props).get_extents()
    font_size = size * 100 / max(probe.height, 1e-6)
    line_height = size * 1.6 * max(spacing, 0.1)
    contours = []
    for row, line in enumerate(lines):
        if not line.strip():
            continue
        path = TextPath((0, -row * line_height), line, size=font_size, prop=props)
        for poly in path.to_polygons(closed_only=True):
            if len(poly) >= 3:
                contours.append(np.asarray(poly, dtype=np.float64))
    if not contours:
        raise DesignError("The font has no outlines for that text.")
    section = mf.CrossSection.even_odd(contours)
    x0, y0, x1, y1 = section.bounds()
    return section.translate((-(x0 + x1) / 2, -(y0 + y1) / 2))
