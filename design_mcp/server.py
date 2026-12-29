import functools
import os

from dotenv import load_dotenv
from fastmcp import FastMCP

from design_client import DesignClient, DesignError, FileServer

load_dotenv()

_design = DesignClient()
_file_server = FileServer(files_dir=_design.output_dir)
_file_server.start()

mcp = FastMCP("design")


def _errors_as_dict(fn):
    """Return {"error": ...} for bad input instead of raising into the client."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except DesignError as exc:
            return {"error": str(exc)}
    return wrapper


@mcp.tool
@_errors_as_dict
def create_shape(name: str, shape: str, width: float = 0, depth: float = 0, height: float = 0,
                 diameter: float = 0, top_diameter: float = -1, inner_diameter: float = 0,
                 thickness: float = 0, corner_radius: float = 0, sides: int = 0,
                 x: float = 0, y: float = 0, z: float = 0, segments: int = 0) -> dict:
    """Create a basic solid and save it as a named part. All sizes are millimeters.

    Every new part is centered on (x, y) with its bottom at z, so the defaults
    put it in the middle of the plate, resting on the bed. Reusing a name
    replaces that part.

    Shapes and the sizes each one uses:
      box: width (X), depth (Y), height (Z); corner_radius rounds the four
        vertical edges.
      rounded_box: width, depth, height, corner_radius rounds every edge.
      cylinder: diameter, height (top_diameter makes a tapered cylinder).
      cone: diameter, height, top_diameter (0 or unset for a point).
      tube: diameter, inner_diameter, height.
      sphere: diameter. hemisphere: diameter (flat side down).
      torus: diameter (ring centerline), thickness (tube diameter).
      prism: sides (6 = hexagon), diameter (corner to corner), height.
      pyramid: sides (default 4), diameter (corner to corner), height.
      wedge: width, depth, height; a ramp rising toward +Y.

    Args:
        name: Part name (letters, numbers, dots, dashes, underscores).
        shape: One of the shapes above.
        width: X size in mm.
        depth: Y size in mm.
        height: Z size in mm.
        diameter: Diameter in mm for round shapes, prisms, and pyramids.
        top_diameter: Top diameter for cones and tapered cylinders.
        inner_diameter: Hole diameter for a tube.
        thickness: Tube diameter for a torus.
        corner_radius: Edge rounding radius for box and rounded_box.
        sides: Number of sides for prism and pyramid.
        x: Center X in mm.
        y: Center Y in mm.
        z: Bottom Z in mm.
        segments: Facets around a circle (0 picks a smooth value for printing).

    Returns:
        Dict with name, size_mm, min_mm, max_mm, volume_cm3, triangles, and
        fits_printer; or {"error": ...}.
    """
    return _design.create_shape(name, shape, width, depth, height, diameter, top_diameter, inner_diameter,
                                thickness, corner_radius, sides, segments, x, y, z)


@mcp.tool
@_errors_as_dict
def create_text(name: str, text: str, size: float = 10, height: float = 2, font: str = "",
                bold: bool = False, x: float = 0, y: float = 0, z: float = 0) -> dict:
    """Create raised 3D lettering as a part, for labels, signs, and name plates.

    The text lies flat, centered on (x, y), bottom at z, extruded upward. To
    emboss it, place it on a top face (z = that face's height) and union it;
    to engrave, sink it in and subtract it. Use "\\n" for more lines.

    Args:
        name: Part name.
        text: The words (up to 200 characters).
        size: Height of a capital letter in mm (5 or more prints cleanly).
        height: How far the letters rise, in mm.
        font: Font family name (default "DejaVu Sans") or a path to a .ttf/.otf file.
        bold: Use the bold weight.
        x: Center X in mm.
        y: Center Y in mm.
        z: Bottom Z in mm.

    Returns:
        Part summary dict, or {"error": ...}.
    """
    return _design.create_text(name, text, size, height, font, bold, x, y, z)


@mcp.tool
@_errors_as_dict
def extrude_outline(name: str, points: list[list[float]], height: float, twist: float = 0,
                    top_scale: float = 1, z: float = 0) -> dict:
    """Make a part by drawing a flat outline and pulling it straight up.

    Good for brackets, custom plates, cookie cutters, and any profile. Points
    are absolute [x, y] positions in mm, in order around the outline; the
    outline closes itself.

    Args:
        name: Part name.
        points: Outline as [[x, y], [x, y], ...], at least three points.
        height: Extrusion height in mm.
        twist: Degrees to twist the top relative to the bottom (vases, spirals).
        top_scale: Size of the top relative to the bottom (1 = straight, 0.5 = tapered).
        z: Bottom Z in mm.

    Returns:
        Part summary dict, or {"error": ...}.
    """
    return _design.extrude_outline(name, points, height, twist, top_scale, z)


@mcp.tool
@_errors_as_dict
def revolve_outline(name: str, points: list[list[float]], degrees: float = 360,
                    x: float = 0, y: float = 0, z: float = 0, segments: int = 0) -> dict:
    """Make a round part by spinning a side profile around the vertical axis.

    Good for vases, cups, knobs, wheels, and bottles. Each point is
    [radius, height] in mm: the first number is the distance from the center
    axis, the second the height. Points must have radius >= 0.

    Args:
        name: Part name.
        points: Profile as [[radius, height], ...], at least three points.
        degrees: How far to spin (360 for a full turn).
        x: Center X in mm.
        y: Center Y in mm.
        z: Bottom Z in mm.
        segments: Facets around a full turn (0 picks a smooth value).

    Returns:
        Part summary dict, or {"error": ...}.
    """
    return _design.revolve_outline(name, points, degrees, segments, x, y, z)


@mcp.tool
@_errors_as_dict
def combine_parts(name: str, base: str, others: list[str], operation: str = "union",
                  keep_inputs: bool = False) -> dict:
    """Join, cut, or intersect parts (boolean operations) into one part.

    union: merge base and others into one solid. subtract: cut the others out
    of base (holes, slots, engraving). intersect: keep only where they all
    overlap. Parts must overlap or touch to join; positions are absolute.

    Args:
        name: Name for the result (can be the same as base to update it).
        base: The part to start from.
        others: Parts to add, cut away, or intersect with.
        operation: union, subtract, or intersect.
        keep_inputs: Keep the input parts too (default false removes them).

    Returns:
        Part summary dict plus removed (input parts that were removed);
        or {"error": ...}.
    """
    return _design.combine(name, base, others, operation, keep_inputs)


@mcp.tool
@_errors_as_dict
def transform_part(name: str, move_x: float = 0, move_y: float = 0, move_z: float = 0,
                   rotate_x: float = 0, rotate_y: float = 0, rotate_z: float = 0, scale: float = 1,
                   scale_x: float = 1, scale_y: float = 1, scale_z: float = 1, mirror: str = "",
                   place_on_bed: bool = False, center: bool = False) -> dict:
    """Move, rotate, scale, or mirror a part in place.

    Applied in this order: scale (about the part's base center), rotate
    (degrees, about the part's center), mirror, move (relative mm), center,
    then place_on_bed.

    Args:
        name: Part to change.
        move_x: Millimeters to move along X.
        move_y: Millimeters to move along Y.
        move_z: Millimeters to move along Z.
        rotate_x: Degrees to rotate about X.
        rotate_y: Degrees to rotate about Y.
        rotate_z: Degrees to rotate about Z.
        scale: Uniform scale factor (1 = unchanged, 2 = double).
        scale_x: Extra scale factor along X.
        scale_y: Extra scale factor along Y.
        scale_z: Extra scale factor along Z.
        mirror: Axes to flip across the part's center: "x", "y", "z", or "xy".
        place_on_bed: Drop the part so its lowest point is at z = 0.
        center: Center the part on x = 0, y = 0.

    Returns:
        Part summary dict, or {"error": ...}.
    """
    return _design.transform(name, move_x, move_y, move_z, rotate_x, rotate_y, rotate_z, scale,
                             scale_x, scale_y, scale_z, mirror, place_on_bed, center)


@mcp.tool
@_errors_as_dict
def add_hole(name: str, diameter: float, x: float = 0, y: float = 0, z: float = 0, axis: str = "z",
             depth: float = 0, from_top: bool = True, countersink_diameter: float = 0,
             counterbore_diameter: float = 0, counterbore_depth: float = 0) -> dict:
    """Drill a round hole into a part, with an optional countersink or counterbore.

    The hole runs along axis and passes through the point (x, y, z); the
    coordinate along the axis itself is ignored. Holes print slightly small,
    so add about 0.2 to 0.4 mm (an M3 screw: 3.4 mm clearance hole).

    Args:
        name: Part to drill.
        diameter: Hole diameter in mm.
        x: X position in mm (absolute).
        y: Y position in mm (absolute).
        z: Z position in mm (absolute; used for holes along x or y).
        axis: Direction the hole runs: "z" (down from the top), "x", or "y".
        depth: Depth in mm; 0 drills all the way through.
        from_top: Start from the high side of the axis (true) or the low side.
        countersink_diameter: Top diameter of a 90 degree countersink for flat-head screws.
        counterbore_diameter: Diameter of a flat recess for a screw head or nut.
        counterbore_depth: Depth of that recess in mm.

    Returns:
        Part summary dict, or {"error": ...}.
    """
    return _design.add_hole(name, diameter, x, y, z, axis, depth, from_top, countersink_diameter,
                            counterbore_diameter, counterbore_depth)


@mcp.tool
@_errors_as_dict
def hollow_part(name: str, wall: float = 2, open_top: bool = False) -> dict:
    """Hollow out a solid part, leaving walls of the given thickness.

    With open_top the inside is open upward, which turns a solid into a cup,
    planter, or tray. Closed hollow parts still print, but slicers fill them
    with infill anyway, so this matters most with open_top.

    Args:
        name: Part to hollow.
        wall: Wall thickness in mm (at least 1.2 for a sturdy print).
        open_top: Open the cavity at the top.

    Returns:
        Part summary dict, or {"error": ...}.
    """
    return _design.hollow(name, wall, open_top)


@mcp.tool
@_errors_as_dict
def pattern_part(name: str, source: str, pattern: str = "linear", count: int = 2, count_y: int = 1,
                 spacing: float = 10, spacing_y: float = 10, angle: float = 360,
                 center_x: float = 0, center_y: float = 0, keep_source: bool = True) -> dict:
    """Repeat a part in a row, a grid, or a circle and join the copies into one part.

    linear: count copies along +X, spacing mm apart. grid: count along X by
    count_y along Y. circular: count copies around the vertical axis through
    (center_x, center_y), spread over angle degrees. To cut many holes, make
    one hole-shaped part, pattern it, then subtract the pattern.

    Args:
        name: Name for the result.
        source: Part to repeat.
        pattern: linear, grid, or circular.
        count: Number of copies (along X for grid).
        count_y: Rows along Y, for grid.
        spacing: Distance between copies along X, in mm.
        spacing_y: Distance between rows along Y, in mm.
        angle: Degrees to spread circular copies over (360 = all the way round).
        center_x: X of the circle's center.
        center_y: Y of the circle's center.
        keep_source: Keep the source part too.

    Returns:
        Part summary dict plus copies; or {"error": ...}.
    """
    return _design.pattern(name, source, pattern, count, count_y, spacing, spacing_y, angle,
                           center_x, center_y, keep_source)


@mcp.tool
@_errors_as_dict
def create_joint(name: str, joint: str = "ball_socket", diameter: float = 10, clearance: float = -1,
                 length: float = 0, x: float = 0, y: float = 0, z: float = 0) -> dict:
    """Create a matching pair of parts that snap or slot together.

    ball_socket: a snap-together ball joint like an action figure's. Makes
      <name>_ball (a ball on a neck, the neck's flat end at the bottom, to
      union onto one piece) and <name>_socket (a slotted cup, opening up, to
      union onto the other). 8 to 12 mm balls suit figures around 150 mm tall.
    peg: makes <name>_peg (a pin with a chamfered tip) and <name>_hole (a
      cutter: put its bottom on a face and subtract it from that part).

    The two parts are placed side by side around (x, y), bottoms at z; move
    them onto your pieces with transform_part, then combine_parts.

    Args:
        name: Base name; the parts get _ball/_socket or _peg/_hole added.
        joint: ball_socket or peg.
        diameter: Ball or peg diameter in mm.
        clearance: Gap between the mating surfaces in mm (default 0.2; use
            0.1 for a stiffer joint, 0.3 for a looser one).
        length: Neck length for ball_socket, peg length for peg (0 picks one).
        x: Center X of the pair.
        y: Center Y of the pair.
        z: Bottom Z.

    Returns:
        Dict with parts (a summary per part), joint (key dimensions such as
        snap_interference_mm and tilt_degrees), and clearance_mm; or {"error": ...}.
    """
    return _design.create_joint(name, joint, diameter, clearance, length, x, y, z)


@mcp.tool
@_errors_as_dict
def create_enclosure(name: str, width: float, depth: float, height: float, wall: float = 2,
                     floor: float = 2, corner_radius: float = 2, clearance: float = -1, lid: bool = True,
                     x: float = 0, y: float = 0, z: float = 0) -> dict:
    """Create a project box with a fitted lid, sized by its inside dimensions.

    Makes <name>_box (open top) and, with lid, <name>_lid (a plate with a lip
    that drops into the box), laid out side by side so both print without
    supports. Add holes for cables or screws afterward with add_hole.

    Args:
        name: Base name; the parts get _box and _lid added.
        width: Inside X size in mm.
        depth: Inside Y size in mm.
        height: Inside Z size in mm.
        wall: Side wall thickness in mm.
        floor: Floor thickness in mm.
        corner_radius: Inside corner rounding in mm (0 for square corners).
        clearance: Gap between the lid lip and the box walls (default 0.2).
        lid: Make the lid too.
        x: Center X of the box.
        y: Center Y of the box.
        z: Bottom Z.

    Returns:
        Dict with parts (a summary per part) and enclosure (inside and
        outside sizes); or {"error": ...}.
    """
    return _design.create_enclosure(name, width, depth, height, wall, floor, corner_radius, clearance, lid, x, y, z)


@mcp.tool
@_errors_as_dict
def import_mesh(name: str, path: str, scale: float = 1) -> dict:
    """Load an STL or 3MF file from disk as a part, to change or check it.

    The mesh must be watertight. A 3MF with several objects becomes
    <name>_1, <name>_2, and so on.

    Args:
        name: Part name.
        path: Path to a .stl or .3mf file on this computer.
        scale: Scale factor (25.4 converts a file drawn in inches).

    Returns:
        Dict with parts (a summary per part) and count; or {"error": ...}.
    """
    return _design.import_mesh(name, path, scale)


@mcp.tool
@_errors_as_dict
def copy_part(source: str, name: str) -> dict:
    """Duplicate a part under a new name (for example, before a risky edit).

    Args:
        source: Part to copy.
        name: Name for the copy.

    Returns:
        Part summary dict, or {"error": ...}.
    """
    return _design.copy_part(source, name)


@mcp.tool
@_errors_as_dict
def delete_part(name: str) -> dict:
    """Delete a part from the workspace ("*" deletes every part).

    Args:
        name: Part name, or "*".

    Returns:
        Dict with status and name; or {"error": ...}.
    """
    return {"status": "deleted", "name": _design.delete_part(name)}


@mcp.tool
def list_parts() -> dict:
    """List every part in the workspace with its size and position.

    Parts live in memory until the server stops; export them to keep them.

    Returns:
        Dict with parts (list of part summaries) and count.
    """
    parts = _design.list_parts()
    return {"parts": parts, "count": len(parts)}


@mcp.tool
@_errors_as_dict
def describe_part(name: str) -> dict:
    """Show one part's size, position, volume, surface area, and piece count.

    Args:
        name: Part name.

    Returns:
        Part summary dict plus surface_area_mm2, pieces, and genus (the
        number of through-holes); or {"error": ...}.
    """
    return _design.describe(name)


@mcp.tool
@_errors_as_dict
def check_printability(names: list[str], min_wall: float = 0, overhang_angle: float = 45) -> dict:
    """Check parts for a clean print on the configured printer (a Bambu Lab P1S by default).

    Checks that each part fits the build volume, has no pieces floating in
    the air, has enough bed contact, has no walls too thin to print, and how
    much overhangs need supports. Also estimates PLA weight. Run this before
    exporting.

    Args:
        names: Parts to check.
        min_wall: Thinnest wall to accept in mm (0 = two nozzle widths, 0.8 mm).
        overhang_angle: Degrees from vertical beyond which surfaces need support.

    Returns:
        Dict with printer, parts (per part: printable, fits_build_volume,
        size_mm, pieces, bed_contact_mm2, overhang_area_mm2,
        thinnest_wall_mm, pla_grams_if_solid, warnings, tips), all_printable,
        and fits_one_plate when several parts are checked; or {"error": ...}.
    """
    return _design.check(names, min_wall, overhang_angle)


@mcp.tool
@_errors_as_dict
def export_design(names: list[str], format: str = "3mf", filename: str = "", arrange: bool = True) -> dict:
    """Save parts as a 3MF or STL file in millimeters, ready for the slicer.

    3MF keeps each part as its own object, which Bambu Studio and OrcaSlicer
    show separately; STL puts everything in one mesh. Parts are placed on the
    bed and centered on the plate.

    Args:
        names: Parts to include.
        format: 3mf (recommended) or stl.
        filename: Output file name (empty picks one from the first part's name).
        arrange: Lay parts out side by side on the plate (true), or keep
            their positions relative to each other, as assembled (false).

    Returns:
        Dict with url (local HTTP link to the file), path, filename, format,
        parts, triangles, and fits_one_plate; or {"error": ...}.
    """
    result = _design.export(names, format, filename, arrange)
    served = _file_server.register(result["path"], result["filename"], os.path.getsize(result["path"]))
    return {**served, **result}


@mcp.tool
def design_status() -> dict:
    """Show the printer profile, part count, limits, and where files are saved.

    Returns:
        Dict with printer (name, build_volume_mm, nozzle_mm), parts,
        max_parts, max_triangles, default_clearance_mm, output_dir,
        geometry_kernel, and units.
    """
    return _design.status()


if __name__ == "__main__":
    import sys
    if sys.stdin.isatty():
        mcp.run(transport="http", host="127.0.0.1", port=9930, path="/mcp")
    else:
        mcp.run()
