"""DesignClient: a workspace of named solid parts, and everything you can do to them."""

import math
import os
import re
import threading
import time

import manifold3d as mf

from . import joints, meshio, shapes
from .errors import DesignError
from .printability import Printer, analyze, fits, size_of

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_OPERATIONS = {
    "union": "union", "add": "union", "join": "union", "merge": "union", "combine": "union",
    "subtract": "subtract", "difference": "subtract", "cut": "subtract", "minus": "subtract",
    "intersect": "intersect", "intersection": "intersect", "common": "intersect",
}


class DesignClient:
    """Holds named parts in memory and builds, edits, checks, and exports them."""

    def __init__(self, output_dir: str | None = None, printer: Printer | None = None):
        self.output_dir = os.path.expanduser(output_dir or os.getenv("FILES_DIR", "~/mcp-files"))
        os.makedirs(self.output_dir, exist_ok=True)
        self.printer = printer or Printer.from_env()
        self.max_parts = int(os.getenv("DESIGN_MAX_PARTS", "200"))
        self.max_triangles = int(os.getenv("DESIGN_MAX_TRIANGLES", "2000000"))
        self.default_clearance = float(os.getenv("DESIGN_CLEARANCE", str(joints.DEFAULT_CLEARANCE)))
        self.parts: dict[str, mf.Manifold] = {}
        self.notes: dict[str, str] = {}
        self._lock = threading.RLock()

    # --- bookkeeping -----------------------------------------------------------

    @staticmethod
    def _check_name(name: str) -> str:
        name = (name or "").strip()
        if not _NAME.match(name):
            raise DesignError("Part names use letters, numbers, dots, dashes, and underscores "
                              "(up to 64 characters), starting with a letter or number.")
        return name

    def _get(self, name: str) -> mf.Manifold:
        key = (name or "").strip()
        if key not in self.parts:
            known = ", ".join(sorted(self.parts)) or "none yet"
            raise DesignError(f"No part named '{key}'. Parts: {known}.")
        return self.parts[key]

    def _store(self, name: str, solid: mf.Manifold, note: str) -> dict:
        name = self._check_name(name)
        try:
            status = solid.status()
            if status != mf.Error.NoError:
                raise DesignError(f"The geometry operation failed ({status.name}).")
            if solid.is_empty():
                raise DesignError("The result is empty: the shapes may not overlap, or a cut removed everything.")
            if solid.num_tri() > self.max_triangles:
                raise DesignError(f"The result has {solid.num_tri():,} triangles, more than the "
                                  f"{self.max_triangles:,} limit. Use fewer segments or a smaller pattern.")
        except mf.ManifoldError as exc:
            raise DesignError(f"The geometry operation failed: {exc}") from exc
        with self._lock:
            if name not in self.parts and len(self.parts) >= self.max_parts:
                raise DesignError(f"The workspace holds {self.max_parts} parts already; delete some first.")
            self.parts[name] = solid
            self.notes[name] = note
        return self.summary(name)

    def summary(self, name: str) -> dict:
        solid = self._get(name)
        x0, y0, z0, x1, y1, z1 = solid.bounding_box()
        return {
            "name": name,
            "size_mm": size_of(solid),
            "min_mm": [round(x0, 3), round(y0, 3), round(z0, 3)],
            "max_mm": [round(x1, 3), round(y1, 3), round(z1, 3)],
            "volume_cm3": round(solid.volume() / 1000, 3),
            "triangles": solid.num_tri(),
            "fits_printer": fits(solid, self.printer),
            "made_by": self.notes.get(name, ""),
        }

    @staticmethod
    def _wrap(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except mf.ManifoldError as exc:
            raise DesignError(f"The geometry operation failed: {exc}") from exc

    # --- creating parts --------------------------------------------------------

    def create_shape(self, name: str, shape: str, width: float = 0, depth: float = 0, height: float = 0,
                     diameter: float = 0, top_diameter: float = -1, inner_diameter: float = 0,
                     thickness: float = 0, corner_radius: float = 0, sides: int = 0, segments: int = 0,
                     x: float = 0, y: float = 0, z: float = 0) -> dict:
        solid = self._wrap(shapes.build_shape, shape, width, depth, height, diameter, top_diameter,
                           inner_diameter, thickness, corner_radius, sides, segments)
        return self._store(name, shapes.place(solid, x, y, z), f"shape {shape}")

    def create_text(self, name: str, text: str, size: float = 10, height: float = 2, font: str = "",
                    bold: bool = False, x: float = 0, y: float = 0, z: float = 0) -> dict:
        height = shapes._positive(height, "height")
        section = self._wrap(shapes.text_section, text, size, font, bold)
        solid = self._wrap(section.extrude, height)
        return self._store(name, shapes.place(solid, x, y, z), f"text {text[:40]!r}")

    def extrude_outline(self, name: str, points, height: float, twist: float = 0, top_scale: float = 1,
                        z: float = 0) -> dict:
        height = shapes._positive(height, "height")
        if not math.isfinite(twist) or abs(twist) > 3600:
            raise DesignError("twist is in degrees and must be within 3600.")
        if not math.isfinite(top_scale) or top_scale < 0 or top_scale > 100:
            raise DesignError("top_scale must be between 0 and 100 (1 keeps the top the same size).")
        section = shapes.outline_section(points)
        divisions = int(min(256, abs(twist) / 5)) if twist else 0
        solid = self._wrap(section.extrude, height, divisions, twist, (top_scale, top_scale))
        return self._store(name, solid.translate((0, 0, shapes._finite(z, "z"))), "extruded outline")

    def revolve_outline(self, name: str, points, degrees: float = 360, segments: int = 0,
                        x: float = 0, y: float = 0, z: float = 0) -> dict:
        if not math.isfinite(degrees) or degrees == 0 or abs(degrees) > 360:
            raise DesignError("degrees must be between -360 and 360, and not 0.")
        section = shapes.outline_section(points)
        x0, _, x1, _ = section.bounds()
        if x1 <= 0:
            raise DesignError("The outline must lie on the positive side (x > 0 is the radius).")
        quality = shapes.segments_for(2 * x1, segments)
        solid = self._wrap(mf.Manifold.revolve, section, quality, degrees)
        return self._store(name, shapes.place(solid, x, y, z), "revolved outline")

    def create_joint(self, name: str, joint: str = "ball_socket", diameter: float = 10,
                     clearance: float = -1, length: float = 0,
                     x: float = 0, y: float = 0, z: float = 0) -> dict:
        joint = (joint or "").strip().lower().replace("-", "_").replace(" ", "_")
        clearance = self.default_clearance if clearance < 0 else clearance
        if clearance > 2:
            raise DesignError("clearance is the gap in mm between mating parts; 0.1 to 0.4 is typical.")
        self._check_name(name)
        if joint in ("ball_socket", "ball", "ball_and_socket", "socket"):
            built = self._wrap(joints.ball_socket, diameter, clearance, length)
            spacing = diameter * 1.2 + 10
            layout = {"ball": (-spacing / 2, 0), "socket": (spacing / 2, 0)}
        elif joint in ("peg", "pin", "dowel"):
            built = self._wrap(joints.peg, diameter, length, clearance)
            spacing = diameter * 2 + 10
            layout = {"peg": (-spacing / 2, 0), "hole": (spacing / 2, 0)}
        else:
            raise DesignError("joint must be 'ball_socket' or 'peg'.")
        info = built.pop("_info")
        parts = {}
        for key, solid in built.items():
            dx, dy = layout[key]
            part_name = f"{name}_{key}"
            parts[part_name] = self._store(part_name, solid.translate((x + dx, y + dy, z)), f"{joint} joint {key}")
        return {"parts": parts, "joint": info, "clearance_mm": clearance}

    def create_enclosure(self, name: str, width: float, depth: float, height: float, wall: float = 2,
                         floor: float = 2, corner_radius: float = 2, clearance: float = -1, lid: bool = True,
                         x: float = 0, y: float = 0, z: float = 0) -> dict:
        clearance = self.default_clearance if clearance < 0 else clearance
        self._check_name(name)
        built = self._wrap(joints.enclosure, width, depth, height, wall, floor, max(corner_radius, 0),
                           clearance, lid)
        info = built.pop("_info")
        parts = {f"{name}_{key}": self._store(f"{name}_{key}", solid.translate((x, y, z)), f"enclosure {key}")
                 for key, solid in built.items()}
        return {"parts": parts, "enclosure": info}

    def import_mesh(self, name: str, path: str, scale: float = 1.0) -> dict:
        self._check_name(name)
        path = os.path.expanduser((path or "").strip())
        if not os.path.isfile(path):
            raise DesignError(f"File not found: {path}")
        if os.path.getsize(path) > meshio.MAX_IMPORT_BYTES:
            raise DesignError("The file is larger than 200 MB.")
        if not math.isfinite(scale) or scale <= 0 or scale > 1000:
            raise DesignError("scale must be a positive number (1 keeps the size; 25.4 converts inches to mm).")
        with open(path, "rb") as f:
            data = f.read()
        lower = path.lower()
        if lower.endswith(".3mf"):
            objects = meshio.read_3mf(data)
        elif lower.endswith(".stl"):
            objects = [(os.path.basename(path), *meshio.read_stl(data))]
        else:
            raise DesignError("Only .stl and .3mf files can be imported.")
        parts = {}
        for index, (label, verts, tris) in enumerate(objects, start=1):
            part_name = name if len(objects) == 1 else f"{name}_{index}"
            solid = meshio.from_arrays(verts * scale, tris)
            parts[part_name] = self._store(part_name, solid, f"imported {os.path.basename(path)} ({label})")
        return {"parts": parts, "count": len(parts)}

    # --- editing parts ---------------------------------------------------------

    def combine(self, name: str, base: str, others: list[str], operation: str = "union",
                keep_inputs: bool = False) -> dict:
        op = _OPERATIONS.get((operation or "").strip().lower())
        if op is None:
            raise DesignError("operation must be 'union', 'subtract', or 'intersect'.")
        if isinstance(others, str):
            others = [o.strip() for o in others.split(",") if o.strip()]
        if not others:
            raise DesignError("others must name at least one part to combine with the base.")
        self._check_name(name)
        result = self._get(base)
        tools = [self._get(o) for o in others]
        if op == "union":
            result = mf.Manifold.batch_boolean([result, *tools], mf.OpType.Add)
        elif op == "subtract":
            result = result - mf.Manifold.batch_boolean(tools, mf.OpType.Add)
        else:
            for tool in tools:
                result = result ^ tool
        summary = self._store(name, result, f"{op} of {base} with {', '.join(others)}")
        removed = []
        if not keep_inputs:
            for used in [base, *others]:
                if used != name and used in self.parts:
                    self.delete_part(used)
                    removed.append(used)
        return {**summary, "removed": removed}

    def transform(self, name: str, move_x: float = 0, move_y: float = 0, move_z: float = 0,
                  rotate_x: float = 0, rotate_y: float = 0, rotate_z: float = 0, scale: float = 1,
                  scale_x: float = 1, scale_y: float = 1, scale_z: float = 1, mirror: str = "",
                  place_on_bed: bool = False, center: bool = False) -> dict:
        solid = self._get(name)
        values = [move_x, move_y, move_z, rotate_x, rotate_y, rotate_z, scale, scale_x, scale_y, scale_z]
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values):
            raise DesignError("Every number must be finite.")
        factors = (scale * scale_x, scale * scale_y, scale * scale_z)
        if min(factors) <= 0 or max(factors) > 1000:
            raise DesignError("Scale factors must be positive (1 = unchanged, 0.5 = half size, 2 = double).")

        def pivot(s):
            x0, y0, z0, x1, y1, z1 = s.bounding_box()
            return ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), z0

        if factors != (1, 1, 1):
            (cx, cy, _), z0 = pivot(solid)
            solid = solid.translate((-cx, -cy, -z0)).scale(factors).translate((cx, cy, z0))
        if rotate_x or rotate_y or rotate_z:
            (cx, cy, cz), _ = pivot(solid)
            solid = solid.translate((-cx, -cy, -cz)).rotate((rotate_x, rotate_y, rotate_z)).translate((cx, cy, cz))
        if mirror:
            axes = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}
            for axis in mirror.lower().replace(",", "").replace(" ", ""):
                if axis not in axes:
                    raise DesignError("mirror takes x, y, z, or a combination like 'xy'.")
                (cx, cy, cz), _ = pivot(solid)
                solid = solid.translate((-cx, -cy, -cz)).mirror(axes[axis]).translate((cx, cy, cz))
        if move_x or move_y or move_z:
            solid = solid.translate((move_x, move_y, move_z))
        if center:
            (cx, cy, _), _ = pivot(solid)
            solid = solid.translate((-cx, -cy, 0))
        if place_on_bed:
            solid = solid.translate((0, 0, -solid.bounding_box()[2]))
        note = self.notes.get(name, "")
        return self._store(name, solid, note if note.endswith("(moved)") else note + " (moved)")

    def add_hole(self, name: str, diameter: float, x: float = 0, y: float = 0, z: float = 0, axis: str = "z",
                 depth: float = 0, from_top: bool = True, countersink_diameter: float = 0,
                 counterbore_diameter: float = 0, counterbore_depth: float = 0, segments: int = 0) -> dict:
        solid = self._get(name)
        d = shapes._positive(diameter, "diameter")
        axis = (axis or "z").strip().lower()
        if axis not in ("x", "y", "z"):
            raise DesignError("axis must be 'x', 'y', or 'z' (the direction the hole runs).")
        x0, y0, z0, x1, y1, z1 = solid.bounding_box()
        span = {"x": x1 - x0, "y": y1 - y0, "z": z1 - z0}[axis]
        depth = span + 2 if depth <= 0 else shapes._positive(depth, "depth")
        n = shapes.segments_for(d, segments)
        overshoot = 0.5
        cutter = mf.Manifold.cylinder(depth + overshoot, d / 2, d / 2, n).translate((0, 0, -depth))
        if counterbore_diameter > 0:
            if counterbore_diameter <= d or counterbore_depth <= 0:
                raise DesignError("counterbore_diameter must be larger than diameter, with a counterbore_depth.")
            cb = counterbore_diameter
            cutter += mf.Manifold.cylinder(counterbore_depth + overshoot, cb / 2, cb / 2,
                                           shapes.segments_for(cb)).translate((0, 0, -counterbore_depth))
        if countersink_diameter > 0:
            if countersink_diameter <= d:
                raise DesignError("countersink_diameter must be larger than diameter.")
            cs = countersink_diameter
            sink = (cs - d) / 2  # 90 degree countersink
            cutter += mf.Manifold.cylinder(sink, d / 2, cs / 2, shapes.segments_for(cs)).translate((0, 0, -sink))
            cutter += mf.Manifold.cylinder(overshoot, cs / 2, cs / 2, shapes.segments_for(cs))
        if not from_top:
            cutter = cutter.mirror((0, 0, 1))
        if axis == "z":
            entry = (x, y, z1 if from_top else z0)
        elif axis == "x":
            cutter = cutter.rotate((0, 90, 0))
            entry = (x1 if from_top else x0, y, z)
        else:
            cutter = cutter.rotate((-90, 0, 0))
            entry = (x, y1 if from_top else y0, z)
        result = solid - cutter.translate(entry)
        if abs(result.volume() - solid.volume()) < 1e-6:
            raise DesignError("The hole misses the part; check its position (x, y, z are absolute coordinates).")
        return self._store(name, result, self.notes.get(name, "") + f" (+{d:g} mm hole)")

    def hollow(self, name: str, wall: float = 2, open_top: bool = False) -> dict:
        solid = self._get(name)
        wall = shapes._positive(wall, "wall")
        probe = mf.Manifold.cube((2 * wall, 2 * wall, 2 * wall), True)
        inner = self._wrap(solid.minkowski_difference, probe)
        if inner.is_empty() or inner.volume() < 1e-3:
            raise DesignError(f"The part is too thin to hollow with {wall:g} mm walls.")
        result = solid - inner
        if open_top:
            # Open the cavity through the top wall only, the shape of the cavity's
            # top, so a vase that narrows and widens again keeps its shoulders.
            z1 = solid.bounding_box()[5]
            top = inner.bounding_box()[5]
            mouth = inner.slice(top - min(0.05, wall / 4))
            if mouth.is_empty():
                raise DesignError("Couldn't find the top of the cavity to open.")
            cut_from = top - min(0.05, wall / 4)
            result = result - mouth.extrude(z1 - cut_from + 1).translate((0, 0, cut_from))
        return self._store(name, result, self.notes.get(name, "") + f" (hollowed, {wall:g} mm walls)")

    def pattern(self, name: str, source: str, pattern: str = "linear", count: int = 2, count_y: int = 1,
                spacing: float = 10, spacing_y: float = 10, angle: float = 360,
                center_x: float = 0, center_y: float = 0, keep_source: bool = True) -> dict:
        solid = self._get(source)
        pattern = (pattern or "").strip().lower()
        count, count_y = int(count), int(count_y)
        if count < 1 or count_y < 1 or count * count_y > 400:
            raise DesignError("count (and count_y) must be at least 1, with at most 400 copies in all.")
        copies = []
        if pattern in ("linear", "line", "row", "grid"):
            rows = count_y if pattern == "grid" else 1
            for j in range(rows):
                for i in range(count):
                    copies.append(solid.translate((i * spacing, j * spacing_y, 0)))
        elif pattern in ("circular", "circle", "polar", "radial"):
            step = angle / count if abs(angle) >= 360 else (angle / (count - 1) if count > 1 else 0)
            for i in range(count):
                copies.append(solid.translate((-center_x, -center_y, 0)).rotate((0, 0, i * step))
                              .translate((center_x, center_y, 0)))
        else:
            raise DesignError("pattern must be 'linear', 'grid', or 'circular'.")
        result = mf.Manifold.batch_boolean(copies, mf.OpType.Add)
        summary = self._store(name, result, f"{pattern} pattern of {source} x{len(copies)}")
        if not keep_source and source != name:
            self.delete_part(source)
        return {**summary, "copies": len(copies)}

    # --- managing parts --------------------------------------------------------

    def copy_part(self, source: str, name: str) -> dict:
        return self._store(name, self._get(source), f"copy of {source}")

    def delete_part(self, name: str) -> str:
        if name.strip() == "*":
            with self._lock:
                self.parts.clear()
                self.notes.clear()
            return "*"
        self._get(name)
        with self._lock:
            self.parts.pop(name.strip(), None)
            self.notes.pop(name.strip(), None)
        return name.strip()

    def list_parts(self) -> list[dict]:
        return [self.summary(n) for n in sorted(self.parts)]

    def describe(self, name: str) -> dict:
        solid = self._get(name)
        return {**self.summary(name), "surface_area_mm2": round(solid.surface_area(), 1),
                "pieces": len(solid.decompose()), "genus": solid.genus()}

    # --- checking and exporting ------------------------------------------------

    def check(self, names: list[str], min_wall: float = 0, overhang_angle: float = 45) -> dict:
        if isinstance(names, str):
            names = [n.strip() for n in names.split(",") if n.strip()]
        if not names:
            raise DesignError("Name at least one part to check.")
        if not 0 < overhang_angle < 90:
            raise DesignError("overhang_angle is in degrees from vertical, between 0 and 90 (45 is typical).")
        if min_wall < 0 or min_wall > 20:
            raise DesignError("min_wall is in mm, between 0 and 20.")
        results = {n: analyze(self._get(n), self.printer, min_wall, overhang_angle) for n in names}
        plate = self._layout(names)[1] if len(names) > 1 else None
        out = {"printer": self.printer.as_dict(), "parts": results,
               "all_printable": all(r["printable"] for r in results.values())}
        if plate is not None:
            out["fits_one_plate"] = plate
        return out

    def _layout(self, names: list[str]) -> tuple[list[tuple[str, mf.Manifold]], bool]:
        """Lay parts out in rows on the plate, centered, each resting on the bed."""
        gap = 5.0
        items = [(n, self._get(n)) for n in names]
        items.sort(key=lambda item: -(item[1].bounding_box()[4] - item[1].bounding_box()[1]))
        placed, cursor_x, cursor_y, row_depth, width_used = [], 0.0, 0.0, 0.0, 0.0
        for n, solid in items:
            x0, y0, z0, x1, y1, z1 = solid.bounding_box()
            w, d = x1 - x0, y1 - y0
            if cursor_x > 0 and cursor_x + w > self.printer.bed_x:
                cursor_y += row_depth + gap
                cursor_x, row_depth = 0.0, 0.0
            placed.append((n, solid.translate((cursor_x - x0, cursor_y - y0, -z0))))
            width_used = max(width_used, cursor_x + w)
            cursor_x += w + gap
            row_depth = max(row_depth, d)
        depth_used = cursor_y + row_depth
        dx = self.printer.bed_x / 2 - width_used / 2
        dy = self.printer.bed_y / 2 - depth_used / 2
        placed = [(n, s.translate((dx, dy, 0))) for n, s in placed]
        tallest = max(s.bounding_box()[5] for _, s in placed)
        fits_plate = (width_used <= self.printer.bed_x and depth_used <= self.printer.bed_y
                      and tallest <= self.printer.bed_z)
        return placed, fits_plate

    def export(self, names: list[str], format: str = "3mf", filename: str = "", arrange: bool = True) -> dict:
        if isinstance(names, str):
            names = [n.strip() for n in names.split(",") if n.strip()]
        if not names:
            raise DesignError("Name at least one part to export.")
        fmt = (format or "3mf").strip().lower().lstrip(".")
        if fmt not in ("3mf", "stl"):
            raise DesignError("format must be '3mf' (best for Bambu Studio and OrcaSlicer) or 'stl'.")
        if arrange:
            placed, fits_plate = self._layout(names)
        else:
            group = mf.Manifold.batch_boolean([self._get(n) for n in names], mf.OpType.Add)
            x0, y0, z0, x1, y1, z1 = group.bounding_box()
            shift = (self.printer.bed_x / 2 - (x0 + x1) / 2, self.printer.bed_y / 2 - (y0 + y1) / 2, -z0)
            placed = [(n, self._get(n).translate(shift)) for n in names]
            fits_plate = fits(group, self.printer)
        stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", os.path.splitext(os.path.basename(filename or ""))[0]).strip("._")
        if not stem:
            stem = f"{names[0]}_{time.strftime('%Y%m%d-%H%M%S')}"
        out_name = f"{stem}.{fmt}"
        path = os.path.join(self.output_dir, out_name)
        if fmt == "3mf":
            triangles = meshio.write_3mf(path, placed, title=stem)
        else:
            triangles = meshio.write_stl(path, [s for _, s in placed], name=stem)
        result = {
            "path": path,
            "filename": out_name,
            "format": fmt,
            "parts": names,
            "triangles": triangles,
            "fits_one_plate": fits_plate,
            "units": "mm",
            "printer": self.printer.name,
        }
        if not fits_plate:
            result["note"] = (f"These parts don't all fit on one {self.printer.name} plate; export them in "
                              "smaller groups or scale them down.")
        return result

    def status(self) -> dict:
        return {
            "printer": self.printer.as_dict(),
            "parts": len(self.parts),
            "max_parts": self.max_parts,
            "max_triangles": self.max_triangles,
            "default_clearance_mm": self.default_clearance,
            "output_dir": self.output_dir,
            "geometry_kernel": f"manifold3d {getattr(mf, '__version__', '') or _version()}",
            "units": "mm",
        }


def _version() -> str:
    try:
        from importlib.metadata import version

        return version("manifold3d")
    except Exception:
        return "unknown"

