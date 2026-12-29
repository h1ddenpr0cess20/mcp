"""Mesh conversion and the STL and 3MF file formats, in millimeters.

The writers are small and dependency-free so exported files open the same way
in Bambu Studio, OrcaSlicer, PrusaSlicer, and Cura. The readers cover binary
and ASCII STL and plain or slicer-made 3MF (including Bambu Studio projects,
which keep each object's mesh in its own file under ``3D/Objects/``).
"""

import io
import re
import struct
import zipfile
import xml.etree.ElementTree as ET

import manifold3d as mf
import numpy as np

from .errors import DesignError

NS_3MF = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
NS_PROD = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
MAX_IMPORT_BYTES = 200 * 1024 * 1024


def to_arrays(solid: mf.Manifold) -> tuple[np.ndarray, np.ndarray]:
    """Return (vertices Nx3 float64, triangles Mx3 int64) for a manifold."""
    mesh = solid.to_mesh()
    verts = np.asarray(mesh.vert_properties, dtype=np.float64)[:, :3]
    tris = np.asarray(mesh.tri_verts, dtype=np.int64)
    return verts, tris


def from_arrays(verts, tris) -> mf.Manifold:
    """Build a manifold from raw triangles, welding duplicate vertices first.

    Raises DesignError when the triangles don't close into a watertight solid.
    """
    verts = np.asarray(verts, dtype=np.float64).reshape(-1, 3)
    tris = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
    if len(tris) == 0:
        raise DesignError("The file has no triangles.")
    if not np.isfinite(verts).all():
        raise DesignError("The file has vertices that aren't finite numbers.")
    # Weld vertices that share a position (STL stores every corner separately).
    rounded = np.round(verts, 5)
    unique, inverse = np.unique(rounded, axis=0, return_inverse=True)
    tris = inverse.reshape(-1)[tris]
    keep = (tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])
    tris = tris[keep]
    mesh = mf.Mesh(vert_properties=np.ascontiguousarray(unique, dtype=np.float32),
                   tri_verts=np.ascontiguousarray(tris, dtype=np.uint32))
    for candidate in (mesh, mesh.merge(0.001)):
        try:
            solid = mf.Manifold(candidate)
        except Exception:
            continue
        if not solid.is_empty():
            return solid
    raise DesignError("The mesh isn't watertight (it has holes or stray faces), so it can't be "
                      "used as a solid. Repair it first, for example in Bambu Studio "
                      "(right-click > Repair) or with Meshmixer.")


# --- STL -------------------------------------------------------------------

def write_stl(path: str, solids: list[mf.Manifold], name: str = "design") -> int:
    """Write one binary STL holding every solid. Returns the triangle count."""
    chunks, total = [], 0
    for solid in solids:
        verts, tris = to_arrays(solid)
        if len(tris) == 0:
            continue
        tri_pts = verts[tris]  # (M, 3, 3)
        normals = np.cross(tri_pts[:, 1] - tri_pts[:, 0], tri_pts[:, 2] - tri_pts[:, 0])
        lengths = np.linalg.norm(normals, axis=1, keepdims=True)
        normals = np.divide(normals, lengths, out=np.zeros_like(normals), where=lengths > 0)
        record = np.zeros(len(tris), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("attr", "<u2")])
        record["n"] = normals
        record["v"] = tri_pts
        chunks.append(record)
        total += len(tris)
    header = f"{name} - exported by design_mcp, units mm".encode()[:80].ljust(80, b" ")
    with open(path, "wb") as f:
        f.write(header)
        f.write(struct.pack("<I", total))
        for record in chunks:
            f.write(record.tobytes())
    return total


def read_stl(data: bytes) -> tuple[np.ndarray, np.ndarray]:
    """Parse binary or ASCII STL bytes into (vertices, triangles)."""
    if len(data) >= 84:
        count = struct.unpack("<I", data[80:84])[0]
        if 84 + count * 50 == len(data):
            record = np.frombuffer(data, dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("attr", "<u2")],
                                   count=count, offset=84)
            pts = record["v"].reshape(-1, 3).astype(np.float64)
            return pts, np.arange(len(pts)).reshape(-1, 3)
    text = data.decode("ascii", errors="ignore")
    if "vertex" not in text:
        raise DesignError("This doesn't look like an STL file.")
    nums = re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", text)
    try:
        pts = np.array(nums, dtype=np.float64)
    except ValueError as exc:
        raise DesignError("The ASCII STL has a vertex that isn't a number.") from exc
    if len(pts) % 3:
        raise DesignError("The ASCII STL has an incomplete triangle.")
    return pts, np.arange(len(pts)).reshape(-1, 3)


# --- 3MF -------------------------------------------------------------------

_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
    '</Types>'
)
_RELS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
    '</Relationships>'
)


def _xml_attr(value: str) -> str:
    return (value.replace("&", "&amp;").replace('"', "&quot;")
            .replace("<", "&lt;").replace(">", "&gt;"))


def _fmt(values: np.ndarray) -> list[str]:
    return [f"{v:.4f}".rstrip("0").rstrip(".") or "0" for v in values]


def write_3mf(path: str, objects: list[tuple[str, mf.Manifold]], title: str = "design") -> int:
    """Write a 3MF with one named object per part, in millimeters.

    Parts keep their own positions, so lay them out on the plate before calling.
    Returns the total triangle count.
    """
    out = io.StringIO()
    out.write('<?xml version="1.0" encoding="UTF-8"?>\n')
    out.write(f'<model unit="millimeter" xml:lang="en-US" xmlns="{NS_3MF}">')
    out.write(f'<metadata name="Title">{_xml_attr(title)}</metadata>')
    out.write('<metadata name="Application">design_mcp</metadata>')
    out.write("<resources>")
    total = 0
    ids = []
    for index, (name, solid) in enumerate(objects, start=1):
        verts, tris = to_arrays(solid)
        if len(tris) == 0:
            continue
        out.write(f'<object id="{index}" name="{_xml_attr(name)}" type="model"><mesh><vertices>')
        for x, y, z in zip(*(_fmt(verts[:, i]) for i in range(3))):
            out.write(f'<vertex x="{x}" y="{y}" z="{z}"/>')
        out.write("</vertices><triangles>")
        for a, b, c in tris:
            out.write(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>')
        out.write("</triangles></mesh></object>")
        ids.append(index)
        total += len(tris)
    out.write("</resources><build>")
    for index in ids:
        out.write(f'<item objectid="{index}"/>')
    out.write("</build></model>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _CONTENT_TYPES)
        zf.writestr("_rels/.rels", _RELS)
        zf.writestr("3D/3dmodel.model", out.getvalue())
    return total


def _parse_transform(text: str | None) -> np.ndarray:
    matrix = np.eye(4)
    if text:
        values = [float(v) for v in text.split()]
        if len(values) != 12:
            raise DesignError("The 3MF has a transform that isn't 12 numbers.")
        matrix[:3, :3] = np.array(values[:9]).reshape(3, 3)
        matrix[3, :3] = values[9:]
    return matrix  # row-vector convention: p' = [p, 1] @ matrix


def read_3mf(data: bytes) -> list[tuple[str, np.ndarray, np.ndarray]]:
    """Parse a 3MF into a list of (object name, vertices, triangles) per build item."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise DesignError("This doesn't look like a 3MF file (it isn't a zip archive).") from exc
    with zf:
        names = set(zf.namelist())
        root_name = next((n for n in ("3D/3dmodel.model", "3d/3dmodel.model") if n in names), None)
        if root_name is None:
            root_name = next((n for n in names if n.lower().endswith(".model")), None)
        if root_name is None:
            raise DesignError("The 3MF has no 3D model inside.")
        cache: dict[str, ET.Element] = {}

        def model(part: str) -> ET.Element:
            part = part.lstrip("/")
            if part not in cache:
                if part not in names:
                    raise DesignError(f"The 3MF refers to a missing part: {part}")
                cache[part] = ET.fromstring(zf.read(part))
            return cache[part]

        def objects_in(part: str) -> dict[str, ET.Element]:
            return {o.get("id"): o for o in model(part).iter(f"{{{NS_3MF}}}object")}

        def collect(part: str, object_id: str, matrix: np.ndarray, depth: int, out: list):
            if depth > 16:
                raise DesignError("The 3MF nests components too deeply.")
            obj = objects_in(part).get(object_id)
            if obj is None:
                raise DesignError(f"The 3MF refers to a missing object id {object_id}.")
            mesh = obj.find(f"{{{NS_3MF}}}mesh")
            if mesh is not None:
                verts = np.array([[float(v.get("x")), float(v.get("y")), float(v.get("z"))]
                                  for v in mesh.iter(f"{{{NS_3MF}}}vertex")], dtype=np.float64)
                tris = np.array([[int(t.get("v1")), int(t.get("v2")), int(t.get("v3"))]
                                 for t in mesh.iter(f"{{{NS_3MF}}}triangle")], dtype=np.int64)
                if len(verts) and len(tris):
                    homogeneous = np.hstack([verts, np.ones((len(verts), 1))]) @ matrix
                    out.append((homogeneous[:, :3], tris))
            for comp in obj.iter(f"{{{NS_3MF}}}component"):
                sub_part = comp.get(f"{{{NS_PROD}}}path") or part
                collect(sub_part, comp.get("objectid"), _parse_transform(comp.get("transform")) @ matrix,
                        depth + 1, out)

        root = model(root_name)
        build = root.find(f"{{{NS_3MF}}}build")
        items = list(build.iter(f"{{{NS_3MF}}}item")) if build is not None else []
        top = objects_in(root_name)
        results = []
        for item in items:
            pieces: list = []
            collect(root_name, item.get("objectid"), _parse_transform(item.get("transform")), 0, pieces)
            if not pieces:
                continue
            offset, all_v, all_t = 0, [], []
            for verts, tris in pieces:
                all_v.append(verts)
                all_t.append(tris + offset)
                offset += len(verts)
            obj = top.get(item.get("objectid"))
            name = (obj.get("name") if obj is not None else None) or f"object_{item.get('objectid')}"
            results.append((name, np.vstack(all_v), np.vstack(all_t)))
        if not results:
            raise DesignError("The 3MF has no printable objects on its build plate.")
        return results
