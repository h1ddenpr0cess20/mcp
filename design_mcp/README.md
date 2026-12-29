# Design MCP Server (FastMCP)

FastMCP server for creating 3D-printable designs. A model builds parts from shapes, text, outlines, and ready-made mechanisms (snap-together ball joints, pegs, project boxes with lids), edits them with boolean cuts, holes, patterns, and transforms, checks them for a clean print, and exports STL or 3MF files in millimeters for Bambu Studio, OrcaSlicer, PrusaSlicer, or Cura. Everything runs on your machine, and no API key is needed.

Geometry comes from [Manifold](https://github.com/elalish/manifold) (`manifold3d`), the mesh library OpenSCAD and Blender use for fast booleans. Every result is a watertight solid by construction, so exports never need repairing in the slicer. Text outlines come from Matplotlib's bundled DejaVu fonts, so no system fonts are needed.

Defaults suit a **Bambu Lab P1S** (256 x 256 x 256 mm, 0.4 mm nozzle); set `PRINTER_*` in `.env` for another printer. The tools take flat, plainly typed arguments with no optional-or-null unions, so they work well from small local models in LM Studio or Ollama as well as from larger ones.

## Quickstart

```bash
# From the repo root (mcp/)
pip install -r design_mcp/requirements.txt
python design_mcp/server.py
```

The server runs on HTTP transport at `127.0.0.1:9930` by default (stdio when stdin is not a TTY), with the file server for exported models on port `9931`.

## Tools

Creating parts (each new part is centered on `x`, `y` with its bottom at `z`, so the defaults put it mid-plate on the bed):

- **`create_shape`**: box, rounded_box, cylinder, cone, tube, sphere, hemisphere, torus, prism (hexagons and other polygons), pyramid, or wedge.
- **`create_text`**: Raised lettering for labels, signs, and name plates, sized by capital-letter height. Any font family or `.ttf` file.
- **`extrude_outline`**: Pull a flat `[x, y]` outline straight up, with optional twist and taper (brackets, cookie cutters, spiral vases).
- **`revolve_outline`**: Spin a `[radius, height]` profile around the vertical axis (cups, knobs, vases, wheels).
- **`create_joint`**: A matching pair: a snap-together ball joint (`ball_socket`, like an action figure's) or a peg and the hole it fits (`peg`), with a set clearance.
- **`create_enclosure`**: A project box from its inside size, with a lid that has a locating lip. Both print without supports.
- **`import_mesh`**: Load an STL or 3MF (Bambu Studio projects included) to change or check it.

Changing parts:

- **`combine_parts`**: Union, subtract, or intersect parts.
- **`transform_part`**: Move, rotate, scale, mirror, center, or drop onto the bed.
- **`add_hole`**: Through or blind holes along any axis, with countersinks for flat-head screws or counterbores for heads and nuts.
- **`hollow_part`**: Hollow a solid to a wall thickness, optionally open at the top (solid cylinder to cup).
- **`pattern_part`**: Repeat a part in a row, a grid, or a circle.
- **`copy_part`**, **`delete_part`**, **`list_parts`**, **`describe_part`**: Manage the workspace.

Printing:

- **`check_printability`**: Fit in the build volume, pieces floating in the air, bed contact, walls too thin for the nozzle, overhangs that need supports, and an estimated PLA weight.
- **`export_design`**: Write a 3MF (each part its own object in the slicer) or an STL, laid out and centered on the plate, and return a local URL and file path.
- **`design_status`**: The printer profile, limits, and where files are saved.

Every tool that makes or changes a part returns a short summary: `name`, `size_mm`, `min_mm`, `max_mm`, `volume_cm3`, `triangles`, and `fits_printer`. Errors come back as `{"error": "..."}`.

## Configuration

Copy `.env.example` to `.env` and uncomment what you need. Every setting is optional.

| Variable | Default | Description |
|---|---|---|
| `PRINTER_NAME` | `Bambu Lab P1S` | Printer name used in reports |
| `PRINTER_BED_X` / `PRINTER_BED_Y` / `PRINTER_BED_Z` | `256` | Build volume in mm |
| `PRINTER_NOZZLE` | `0.4` | Nozzle diameter in mm; the default thinnest wall is two nozzle widths |
| `DESIGN_CLEARANCE` | `0.2` | Default gap in mm for joints, pegs, and lids |
| `DESIGN_MAX_PARTS` | `200` | Parts kept in memory at once |
| `DESIGN_MAX_TRIANGLES` | `2000000` | Largest mesh one part may have |
| `FILE_SERVER_HOST` | `127.0.0.1` | File server bind address |
| `FILE_SERVER_PORT` | `9931` | File server port |
| `FILES_DIR` | `~/mcp-files` | Where exported files are saved |

See [docs/configuration.md](docs/configuration.md) for setup and client hookup (LM Studio included), [docs/tools.md](docs/tools.md) for the full tool reference, and [docs/examples.md](docs/examples.md) for workflows.

## Code Structure

- `design_client/client.py`: `DesignClient`. The workspace of named parts and every operation on them.
- `design_client/shapes.py`: Primitive solids, outlines, and text, with smooth circle resolution picked from size.
- `design_client/joints.py`: Ball-and-socket snap joints, pegs, and enclosures.
- `design_client/printability.py`: `Printer` profile and the print checks.
- `design_client/meshio.py`: STL and 3MF reading and writing, in millimeters.
- `design_client/file_server.py`: `FileServer`. Local HTTP server for exported files.
- `server.py`: FastMCP tool definitions.

## Notes

- **Parts live in memory** until the server stops. Export to keep them; `import_mesh` brings an export back.
- **Positions are absolute millimeters.** `min_mm` and `max_mm` in every result tell the model where a part is, so it can line up the next one (for example, text at `z` equal to a plate's `max_mm[2]`).
- **Fits:** 0.2 mm clearance is a snug sliding fit on a tuned P1S in PLA. Use 0.1 for a stiffer ball joint and 0.3 for a looser one, or for PETG. Holes print slightly small, so `add_hole` sizes for screws should be about 0.2 to 0.4 mm over nominal (3.4 mm for M3).
- **Ball joints:** the socket's mouth is narrower than the ball, and four slots let the cup flex, so the ball snaps in and stays. `create_joint` reports the snap interference and how far the joint tilts. 8 to 12 mm balls suit figures around 150 mm tall; print a test pair first and adjust `clearance`.
- **Rounded edges:** there is no general fillet tool. `box` rounds vertical edges and `rounded_box` rounds every edge; for other parts, round the outline before `extrude_outline` or `revolve_outline`.
- **Hollowing** keeps walls at least the thickness you ask for; slanted and curved walls can come out thicker, up to about 1.7 times on diagonals.
- **Thin-wall check:** walls are sampled at about 1,500 points by casting rays inward, so a very small thin feature can be missed. Flat skins only need two 0.2 mm layers (0.4 mm); side walls need two nozzle widths.
- **Weight:** `pla_grams_if_solid` is for 100% infill, an upper bound. The slicer's estimate with your infill setting is the real figure.
- Bambu Studio may say an exported 3MF isn't from Bambu Lab. That only means the file carries no print settings; the parts and their names load normally, and you pick the printer, filament, and process as usual.
- See `server.py` for transport options (stdio, HTTP, SSE).
