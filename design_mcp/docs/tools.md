# Tool Reference

Complete reference for all tools exposed by the Design MCP server. All lengths are millimeters and all angles are degrees.

---

## Table of Contents

- [create\_shape](#create_shape)
- [create\_text](#create_text)
- [extrude\_outline](#extrude_outline)
- [revolve\_outline](#revolve_outline)
- [create\_joint](#create_joint)
- [create\_enclosure](#create_enclosure)
- [import\_mesh](#import_mesh)
- [combine\_parts](#combine_parts)
- [transform\_part](#transform_part)
- [add\_hole](#add_hole)
- [hollow\_part](#hollow_part)
- [pattern\_part](#pattern_part)
- [copy\_part](#copy_part)
- [delete\_part](#delete_part)
- [list\_parts](#list_parts)
- [describe\_part](#describe_part)
- [check\_printability](#check_printability)
- [export\_design](#export_design)
- [design\_status](#design_status)
- [Part Summary](#part-summary)
- [Placement and Coordinates](#placement-and-coordinates)
- [Error Handling](#error-handling)

---

## create\_shape

Create a basic solid and save it as a named part. All sizes are millimeters.

Every new part is centered on (x, y) with its bottom at z, so the defaults put it in the middle of the plate, resting on the bed. Reusing a name replaces that part.

```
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
```

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Part name (letters, numbers, dots, dashes, underscores). |
| shape | string | yes |  | One of the shapes above. |
| width | number | no | `0` | X size in mm. |
| depth | number | no | `0` | Y size in mm. |
| height | number | no | `0` | Z size in mm. |
| diameter | number | no | `0` | Diameter in mm for round shapes, prisms, and pyramids. |
| top_diameter | number | no | `-1` | Top diameter for cones and tapered cylinders. |
| inner_diameter | number | no | `0` | Hole diameter for a tube. |
| thickness | number | no | `0` | Tube diameter for a torus. |
| corner_radius | number | no | `0` | Edge rounding radius for box and rounded_box. |
| sides | integer | no | `0` | Number of sides for prism and pyramid. |
| x | number | no | `0` | Center X in mm. |
| y | number | no | `0` | Center Y in mm. |
| z | number | no | `0` | Bottom Z in mm. |
| segments | integer | no | `0` | Facets around a circle (0 picks a smooth value for printing). |

**Returns:** Dict with name, size_mm, min_mm, max_mm, volume_cm3, triangles, and fits_printer; or {"error": ...}.

---

## create\_text

Create raised 3D lettering as a part, for labels, signs, and name plates.

The text lies flat, centered on (x, y), bottom at z, extruded upward. To emboss it, place it on a top face (z = that face's height) and union it; to engrave, sink it in and subtract it. Use "\n" for more lines.

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Part name. |
| text | string | yes |  | The words (up to 200 characters). |
| size | number | no | `10` | Height of a capital letter in mm (5 or more prints cleanly). |
| height | number | no | `2` | How far the letters rise, in mm. |
| font | string | no | `""` | Font family name (default "DejaVu Sans") or a path to a .ttf/.otf file. |
| bold | boolean | no | `false` | Use the bold weight. |
| x | number | no | `0` | Center X in mm. |
| y | number | no | `0` | Center Y in mm. |
| z | number | no | `0` | Bottom Z in mm. |

**Returns:** Part summary dict, or {"error": ...}.

---

## extrude\_outline

Make a part by drawing a flat outline and pulling it straight up.

Good for brackets, custom plates, cookie cutters, and any profile. Points are absolute [x, y] positions in mm, in order around the outline; the outline closes itself.

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Part name. |
| points | array of [x, y] pairs | yes |  | Outline as [[x, y], [x, y], ...], at least three points. |
| height | number | yes |  | Extrusion height in mm. |
| twist | number | no | `0` | Degrees to twist the top relative to the bottom (vases, spirals). |
| top_scale | number | no | `1` | Size of the top relative to the bottom (1 = straight, 0.5 = tapered). |
| z | number | no | `0` | Bottom Z in mm. |

**Returns:** Part summary dict, or {"error": ...}.

---

## revolve\_outline

Make a round part by spinning a side profile around the vertical axis.

Good for vases, cups, knobs, wheels, and bottles. Each point is [radius, height] in mm: the first number is the distance from the center axis, the second the height. Points must have radius >= 0.

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Part name. |
| points | array of [x, y] pairs | yes |  | Profile as [[radius, height], ...], at least three points. |
| degrees | number | no | `360` | How far to spin (360 for a full turn). |
| x | number | no | `0` | Center X in mm. |
| y | number | no | `0` | Center Y in mm. |
| z | number | no | `0` | Bottom Z in mm. |
| segments | integer | no | `0` | Facets around a full turn (0 picks a smooth value). |

**Returns:** Part summary dict, or {"error": ...}.

---

## create\_joint

Create a matching pair of parts that snap or slot together.

```
ball_socket: a snap-together ball joint like an action figure's. Makes
  <name>_ball (a ball on a neck, the neck's flat end at the bottom, to
  union onto one piece) and <name>_socket (a slotted cup, opening up, to
  union onto the other). 8 to 12 mm balls suit figures around 150 mm tall.
peg: makes <name>_peg (a pin with a chamfered tip) and <name>_hole (a
  cutter: put its bottom on a face and subtract it from that part).
```

The two parts are placed side by side around (x, y), bottoms at z; move them onto your pieces with transform_part, then combine_parts.

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Base name; the parts get _ball/_socket or _peg/_hole added. |
| joint | string | no | `"ball_socket"` | ball_socket or peg. |
| diameter | number | no | `10` | Ball or peg diameter in mm. |
| clearance | number | no | `-1` | Gap between the mating surfaces in mm (default 0.2; use 0.1 for a stiffer joint, 0.3 for a looser one). |
| length | number | no | `0` | Neck length for ball_socket, peg length for peg (0 picks one). |
| x | number | no | `0` | Center X of the pair. |
| y | number | no | `0` | Center Y of the pair. |
| z | number | no | `0` | Bottom Z. |

**Returns:** Dict with parts (a summary per part), joint (key dimensions such as snap_interference_mm and tilt_degrees), and clearance_mm; or {"error": ...}.

---

## create\_enclosure

Create a project box with a fitted lid, sized by its inside dimensions.

Makes <name>_box (open top) and, with lid, <name>_lid (a plate with a lip that drops into the box), laid out side by side so both print without supports. Add holes for cables or screws afterward with add_hole.

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Base name; the parts get _box and _lid added. |
| width | number | yes |  | Inside X size in mm. |
| depth | number | yes |  | Inside Y size in mm. |
| height | number | yes |  | Inside Z size in mm. |
| wall | number | no | `2` | Side wall thickness in mm. |
| floor | number | no | `2` | Floor thickness in mm. |
| corner_radius | number | no | `2` | Inside corner rounding in mm (0 for square corners). |
| clearance | number | no | `-1` | Gap between the lid lip and the box walls (default 0.2). |
| lid | boolean | no | `true` | Make the lid too. |
| x | number | no | `0` | Center X of the box. |
| y | number | no | `0` | Center Y of the box. |
| z | number | no | `0` | Bottom Z. |

**Returns:** Dict with parts (a summary per part) and enclosure (inside and outside sizes); or {"error": ...}.

---

## import\_mesh

Load an STL or 3MF file from disk as a part, to change or check it.

The mesh must be watertight. A 3MF with several objects becomes <name>_1, <name>_2, and so on.

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Part name. |
| path | string | yes |  | Path to a .stl or .3mf file on this computer. |
| scale | number | no | `1` | Scale factor (25.4 converts a file drawn in inches). |

**Returns:** Dict with parts (a summary per part) and count; or {"error": ...}.

---

## combine\_parts

Join, cut, or intersect parts (boolean operations) into one part.

union: merge base and others into one solid. subtract: cut the others out of base (holes, slots, engraving). intersect: keep only where they all overlap. Parts must overlap or touch to join; positions are absolute.

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Name for the result (can be the same as base to update it). |
| base | string | yes |  | The part to start from. |
| others | array of string | yes |  | Parts to add, cut away, or intersect with. |
| operation | string | no | `"union"` | union, subtract, or intersect. |
| keep_inputs | boolean | no | `false` | Keep the input parts too (default false removes them). |

**Returns:** Part summary dict plus removed (input parts that were removed); or {"error": ...}.

---

## transform\_part

Move, rotate, scale, or mirror a part in place.

Applied in this order: scale (about the part's base center), rotate (degrees, about the part's center), mirror, move (relative mm), center, then place_on_bed.

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Part to change. |
| move_x | number | no | `0` | Millimeters to move along X. |
| move_y | number | no | `0` | Millimeters to move along Y. |
| move_z | number | no | `0` | Millimeters to move along Z. |
| rotate_x | number | no | `0` | Degrees to rotate about X. |
| rotate_y | number | no | `0` | Degrees to rotate about Y. |
| rotate_z | number | no | `0` | Degrees to rotate about Z. |
| scale | number | no | `1` | Uniform scale factor (1 = unchanged, 2 = double). |
| scale_x | number | no | `1` | Extra scale factor along X. |
| scale_y | number | no | `1` | Extra scale factor along Y. |
| scale_z | number | no | `1` | Extra scale factor along Z. |
| mirror | string | no | `""` | Axes to flip across the part's center: "x", "y", "z", or "xy". |
| place_on_bed | boolean | no | `false` | Drop the part so its lowest point is at z = 0. |
| center | boolean | no | `false` | Center the part on x = 0, y = 0. |

**Returns:** Part summary dict, or {"error": ...}.

---

## add\_hole

Drill a round hole into a part, with an optional countersink or counterbore.

The hole runs along axis and passes through the point (x, y, z); the coordinate along the axis itself is ignored. Holes print slightly small, so add about 0.2 to 0.4 mm (an M3 screw: 3.4 mm clearance hole).

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Part to drill. |
| diameter | number | yes |  | Hole diameter in mm. |
| x | number | no | `0` | X position in mm (absolute). |
| y | number | no | `0` | Y position in mm (absolute). |
| z | number | no | `0` | Z position in mm (absolute; used for holes along x or y). |
| axis | string | no | `"z"` | Direction the hole runs: "z" (down from the top), "x", or "y". |
| depth | number | no | `0` | Depth in mm; 0 drills all the way through. |
| from_top | boolean | no | `true` | Start from the high side of the axis (true) or the low side. |
| countersink_diameter | number | no | `0` | Top diameter of a 90 degree countersink for flat-head screws. |
| counterbore_diameter | number | no | `0` | Diameter of a flat recess for a screw head or nut. |
| counterbore_depth | number | no | `0` | Depth of that recess in mm. |

**Returns:** Part summary dict, or {"error": ...}.

---

## hollow\_part

Hollow out a solid part, leaving walls of the given thickness.

With open_top the inside is open upward, which turns a solid into a cup, planter, or tray. Closed hollow parts still print, but slicers fill them with infill anyway, so this matters most with open_top.

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Part to hollow. |
| wall | number | no | `2` | Wall thickness in mm (at least 1.2 for a sturdy print). |
| open_top | boolean | no | `false` | Open the cavity at the top. |

**Returns:** Part summary dict, or {"error": ...}.

---

## pattern\_part

Repeat a part in a row, a grid, or a circle and join the copies into one part.

linear: count copies along +X, spacing mm apart. grid: count along X by count_y along Y. circular: count copies around the vertical axis through (center_x, center_y), spread over angle degrees. To cut many holes, make one hole-shaped part, pattern it, then subtract the pattern.

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Name for the result. |
| source | string | yes |  | Part to repeat. |
| pattern | string | no | `"linear"` | linear, grid, or circular. |
| count | integer | no | `2` | Number of copies (along X for grid). |
| count_y | integer | no | `1` | Rows along Y, for grid. |
| spacing | number | no | `10` | Distance between copies along X, in mm. |
| spacing_y | number | no | `10` | Distance between rows along Y, in mm. |
| angle | number | no | `360` | Degrees to spread circular copies over (360 = all the way round). |
| center_x | number | no | `0` | X of the circle's center. |
| center_y | number | no | `0` | Y of the circle's center. |
| keep_source | boolean | no | `true` | Keep the source part too. |

**Returns:** Part summary dict plus copies; or {"error": ...}.

---

## copy\_part

Duplicate a part under a new name (for example, before a risky edit).

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| source | string | yes |  | Part to copy. |
| name | string | yes |  | Name for the copy. |

**Returns:** Part summary dict, or {"error": ...}.

---

## delete\_part

Delete a part from the workspace ("*" deletes every part).

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Part name, or "*". |

**Returns:** Dict with status and name; or {"error": ...}.

---

## list\_parts

List every part in the workspace with its size and position.

Parts live in memory until the server stops; export them to keep them.

**Returns:** Dict with parts (list of part summaries) and count.

---

## describe\_part

Show one part's size, position, volume, surface area, and piece count.

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| name | string | yes |  | Part name. |

**Returns:** Part summary dict plus surface_area_mm2, pieces, and genus (the number of through-holes); or {"error": ...}.

---

## check\_printability

Check parts for a clean print on the configured printer (a Bambu Lab P1S by default).

Checks that each part fits the build volume, has no pieces floating in the air, has enough bed contact, has no walls too thin to print, and how much overhangs need supports. Also estimates PLA weight. Run this before exporting.

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| names | array of string | yes |  | Parts to check. |
| min_wall | number | no | `0` | Thinnest wall to accept in mm (0 = two nozzle widths, 0.8 mm). |
| overhang_angle | number | no | `45` | Degrees from vertical beyond which surfaces need support. |

**Returns:** Dict with printer, parts (per part: printable, fits_build_volume, size_mm, pieces, bed_contact_mm2, overhang_area_mm2, thinnest_wall_mm, pla_grams_if_solid, warnings, tips), all_printable, and fits_one_plate when several parts are checked; or {"error": ...}.

---

## export\_design

Save parts as a 3MF or STL file in millimeters, ready for the slicer.

3MF keeps each part as its own object, which Bambu Studio and OrcaSlicer show separately; STL puts everything in one mesh. Parts are placed on the bed and centered on the plate.

**Parameters**

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| names | array of string | yes |  | Parts to include. |
| format | string | no | `"3mf"` | 3mf (recommended) or stl. |
| filename | string | no | `""` | Output file name (empty picks one from the first part's name). |
| arrange | boolean | no | `true` | Lay parts out side by side on the plate (true), or keep their positions relative to each other, as assembled (false). |

**Returns:** Dict with url (local HTTP link to the file), path, filename, format, parts, triangles, and fits_one_plate; or {"error": ...}.

---

## design\_status

Show the printer profile, part count, limits, and where files are saved.

**Returns:** Dict with printer (name, build_volume_mm, nozzle_mm), parts, max_parts, max_triangles, default_clearance_mm, output_dir, geometry_kernel, and units.

---
## Part Summary

Every tool that makes or changes a part returns its summary:

| Field | Description |
|---|---|
| name | Part name |
| size_mm | `[x, y, z]` size of its bounding box |
| min_mm / max_mm | Bounding box corners, in absolute coordinates |
| volume_cm3 | Solid volume |
| triangles | Mesh triangle count |
| fits_printer | Whether it fits the printer's build volume (turning it 90 degrees on the plate allowed) |
| made_by | How the part was made, in a few words |

`create_joint`, `create_enclosure`, and `import_mesh` return a `parts` dict with one summary per part they make. `combine_parts` adds `removed`, and `pattern_part` adds `copies`.

---

## Placement and Coordinates

- Units are millimeters and degrees throughout.
- X runs left to right, Y front to back, Z up from the bed.
- New parts from `create_shape`, `create_text`, `revolve_outline`, `create_joint`, and `create_enclosure` are centered on `x`, `y` with their bottom at `z`. `extrude_outline` keeps the outline's own `[x, y]` positions and starts at `z`.
- Positions are absolute: a part made at `x=50` stays at `x=50` until moved. Use `min_mm` and `max_mm` to line parts up, for example text at `z` equal to a plate's `max_mm[2]`.
- `export_design` puts parts on the bed and centers them on the plate, so where they sit in the workspace doesn't matter for printing.

---

## Error Handling

Bad input, unknown parts, and failed operations come back as `{"error": "..."}` with a plain explanation, for example:

```json
{"error": "No part named 'lid'. Parts: pi_box, pi_lid."}
{"error": "width is 2560 mm, which is larger than 2000 mm. All sizes are in millimeters."}
{"error": "The result is empty: the shapes may not overlap, or a cut removed everything."}
```

A failed operation leaves the parts as they were.
