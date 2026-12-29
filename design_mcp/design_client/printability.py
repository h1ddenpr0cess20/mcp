"""Printability checks for FDM printers (Bambu Lab P1S by default)."""

import math
import os
from dataclasses import dataclass

import manifold3d as mf
import numpy as np

from .meshio import to_arrays

PLA_DENSITY = 1.24  # g/cm^3
FILAMENT_DIAMETER = 1.75  # mm
MIN_LAYERS_THICKNESS = 0.4  # mm; two 0.2 mm layers make a sound flat skin


@dataclass
class Printer:
    name: str = "Bambu Lab P1S"
    bed_x: float = 256.0
    bed_y: float = 256.0
    bed_z: float = 256.0
    nozzle: float = 0.4

    @classmethod
    def from_env(cls) -> "Printer":
        def num(key: str, default: float) -> float:
            try:
                value = float(os.getenv(key, default))
            except ValueError:
                return default
            return value if value > 0 else default

        return cls(
            name=os.getenv("PRINTER_NAME", cls.name),
            bed_x=num("PRINTER_BED_X", cls.bed_x),
            bed_y=num("PRINTER_BED_Y", cls.bed_y),
            bed_z=num("PRINTER_BED_Z", cls.bed_z),
            nozzle=num("PRINTER_NOZZLE", cls.nozzle),
        )

    def as_dict(self) -> dict:
        return {"name": self.name, "build_volume_mm": [self.bed_x, self.bed_y, self.bed_z],
                "nozzle_mm": self.nozzle}


def size_of(solid: mf.Manifold) -> list[float]:
    x0, y0, z0, x1, y1, z1 = solid.bounding_box()
    return [round(x1 - x0, 3), round(y1 - y0, 3), round(z1 - z0, 3)]


def fits(solid: mf.Manifold, printer: Printer) -> bool:
    sx, sy, sz = size_of(solid)
    return sz <= printer.bed_z and ((sx <= printer.bed_x and sy <= printer.bed_y)
                                     or (sy <= printer.bed_x and sx <= printer.bed_y))


def _wall_thickness(solid: mf.Manifold, verts: np.ndarray, tris: np.ndarray,
                    samples: int, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Sampled wall thickness: from points on the surface, distance straight inward to the opposite wall."""
    pts = verts[tris]
    normals = np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0])
    areas = np.linalg.norm(normals, axis=1)
    valid = areas > 1e-9
    if not valid.any():
        return np.array([]), np.array([], dtype=bool)
    normals = normals[valid] / areas[valid, None]
    pts, areas = pts[valid], areas[valid]
    rng = np.random.default_rng(seed)
    count = min(samples, len(areas) * 4)
    picks = rng.choice(len(areas), size=count, p=areas / areas.sum())
    # Random points inside each picked triangle (not only centroids).
    r1, r2 = rng.random(count), rng.random(count)
    flip = r1 + r2 > 1
    r1[flip], r2[flip] = 1 - r1[flip], 1 - r2[flip]
    tri = pts[picks]
    origins = tri[:, 0] + r1[:, None] * (tri[:, 1] - tri[:, 0]) + r2[:, None] * (tri[:, 2] - tri[:, 0])
    x0, y0, z0, x1, y1, z1 = solid.bounding_box()
    reach = math.dist((x0, y0, z0), (x1, y1, z1)) + 1.0
    eps = 1e-3
    out, vertical = [], []
    for origin, normal in zip(origins, normals[picks]):
        start = origin - normal * eps
        end = origin - normal * reach
        hits = solid.ray_cast(tuple(start), tuple(end))
        if not hits:
            continue
        # Only count opposing walls (within about 25 degrees of parallel). Near an
        # edge the ray leaves through the neighboring face, which says nothing
        # about how thick the wall is.
        if float(np.dot(hits[0].normal, normal)) > -0.9:
            continue
        out.append(eps + hits[0].distance * (reach - eps))
        # Measured up or down: that thickness is made of layers, not nozzle lines.
        vertical.append(abs(normal[2]) > 0.7)
    return np.asarray(out), np.asarray(vertical, dtype=bool)


def analyze(solid: mf.Manifold, printer: Printer, min_wall: float = 0.0,
            overhang_angle: float = 45.0, samples: int = 1500) -> dict:
    """Check one solid for a clean FDM print. Returns findings and plain-language warnings."""
    min_wall = min_wall or printer.nozzle * 2
    verts, tris = to_arrays(solid)
    x0, y0, z0, x1, y1, z1 = solid.bounding_box()
    size = size_of(solid)
    warnings: list[str] = []
    tips: list[str] = []

    fits_bed = fits(solid, printer)
    if not fits_bed:
        warnings.append(f"Too big for the {printer.name}: {size[0]:g} x {size[1]:g} x {size[2]:g} mm "
                        f"against a {printer.bed_x:g} x {printer.bed_y:g} x {printer.bed_z:g} mm build "
                        "volume. Scale it down, rotate it, or split it into pieces.")
    elif max(size[0] / printer.bed_x, size[1] / printer.bed_y) > 0.95:
        tips.append("It nearly fills the plate; leave room for the brim and the purge line.")

    pieces = solid.decompose()
    floating = sum(1 for piece in pieces if piece.bounding_box()[2] > z0 + 0.05)
    if floating:
        warnings.append(f"{floating} of its {len(pieces)} pieces float above the bed with nothing under "
                        "them. Move them so they overlap the rest and union them, or rest them on the bed.")
    elif len(pieces) > 1:
        tips.append(f"It is {len(pieces)} separate pieces, all on the bed. That's fine for a plate of "
                    "parts; union overlapping parts if they should be one.")

    # Overhangs: downward-facing area steeper than the limit, ignoring faces on the bed.
    pts = verts[tris]
    normals = np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0])
    areas = np.linalg.norm(normals, axis=1) / 2
    with np.errstate(invalid="ignore", divide="ignore"):
        nz = np.where(areas > 0, normals[:, 2] / (2 * areas), 0.0)
    lowest = pts[:, :, 2].max(axis=1)
    on_bed = lowest <= z0 + 0.05
    limit = -math.sin(math.radians(overhang_angle))
    overhang = (nz < limit) & ~on_bed
    overhang_area = float(areas[overhang].sum())
    total_area = float(areas.sum())
    if overhang_area > 0.01 * total_area and overhang_area > 5:
        tips.append(f"About {overhang_area:.0f} mm^2 overhangs more than {overhang_angle:g} degrees from "
                    "vertical; turn on supports (tree supports work well) or rotate the part.")

    # First layer contact.
    contact = solid.slice(z0 + 0.1).area() if z1 - z0 > 0.1 else solid.slice(z0).area()
    footprint = max((x1 - x0) * (y1 - y0), 1e-9)
    if contact < 10:
        warnings.append(f"Only {contact:.1f} mm^2 touches the bed, so it may tip over or come loose. "
                        "Rotate it onto a flat face, add a flat base, or use a brim and supports.")
    elif z1 - z0 > 3 * math.sqrt(contact) and contact / footprint < 0.25:
        tips.append("It is tall on a small base; a brim helps it stay put.")

    # Wall thickness.
    thickness, vertical = _wall_thickness(solid, verts, tris, samples)
    limits = np.where(vertical, min(MIN_LAYERS_THICKNESS, min_wall), min_wall)
    thin = thickness < limits
    thin_share = float(thin.mean()) if len(thickness) else 0.0
    side_walls = thickness[~vertical]
    thinnest = float(side_walls.min()) if len(side_walls) else None
    if len(thickness) and thin_share > 0.005:
        worst = float(thickness[thin].min())
        if vertical[thin].all():
            warnings.append(f"About {max(thin_share * 100, 1):.0f}% of the surface is on flat areas thinner "
                            f"than {MIN_LAYERS_THICKNESS:g} mm (thinnest about {worst:.2f} mm), less than two "
                            "layers; make them thicker.")
        else:
            warnings.append(f"About {max(thin_share * 100, 1):.0f}% of the surface sits on walls thinner than "
                            f"{min_wall:g} mm (thinnest about {worst:.2f} mm). A {printer.nozzle:g} mm "
                            "nozzle may skip or break them; thicken them.")

    volume = float(solid.volume())
    grams = volume / 1000 * PLA_DENSITY
    meters = volume / (math.pi * (FILAMENT_DIAMETER / 2) ** 2) / 1000

    return {
        "printable": not warnings,
        "printer": printer.name,
        "fits_build_volume": fits_bed,
        "size_mm": size,
        "on_bed": abs(z0) < 1e-6,
        "pieces": len(pieces),
        "watertight": True,
        "volume_cm3": round(volume / 1000, 2),
        "pla_grams_if_solid": round(grams, 1),
        "filament_meters_if_solid": round(meters, 2),
        "bed_contact_mm2": round(contact, 1),
        "overhang_area_mm2": round(overhang_area, 1),
        "thinnest_wall_mm": round(thinnest, 2) if thinnest is not None else None,
        "thin_wall_share": round(thin_share, 3),
        "min_wall_mm": min_wall,
        "warnings": warnings,
        "tips": tips,
    }
