import zipfile

import manifold3d as mf
import pytest

from design_client import DesignError
from design_client import meshio


def box(x=0.0):
    return mf.Manifold.cube((10, 10, 10)).translate((x, 0, 0))


def test_stl_round_trip(tmp_path):
    path = tmp_path / "a.stl"
    solid = box() - mf.Manifold.cylinder(20, 2, 2, 32).translate((5, 5, -5))
    assert meshio.write_stl(str(path), [solid]) == solid.num_tri()
    data = path.read_bytes()
    assert len(data) == 84 + 50 * solid.num_tri()
    back = meshio.from_arrays(*meshio.read_stl(data))
    assert back.volume() == pytest.approx(solid.volume(), rel=1e-5)
    assert back.genus() == 1


def test_ascii_stl_is_read():
    text = "solid t\n"
    pts = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    for a, b, c in [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]:
        text += "facet normal 0 0 0\nouter loop\n"
        for i in (a, b, c):
            text += "vertex {} {} {}\n".format(*pts[i])
        text += "endloop\nendfacet\n"
    text += "endsolid t\n"
    solid = meshio.from_arrays(*meshio.read_stl(text.encode()))
    assert solid.volume() == pytest.approx(1 / 6)


def test_open_mesh_is_rejected():
    verts = [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
    with pytest.raises(DesignError, match="watertight"):
        meshio.from_arrays(verts, [[0, 1, 2]])


def test_3mf_round_trip_keeps_names_and_objects(tmp_path):
    path = tmp_path / "plate.3mf"
    meshio.write_3mf(str(path), [("left & right", box()), ("other", box(20))], title="t")
    with zipfile.ZipFile(path) as zf:
        assert set(zf.namelist()) == {"[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model"}
        assert 'unit="millimeter"' in zf.read("3D/3dmodel.model").decode()
    objects = meshio.read_3mf(path.read_bytes())
    assert [name for name, _, _ in objects] == ["left & right", "other"]
    second = meshio.from_arrays(objects[1][1], objects[1][2])
    assert second.bounding_box()[0] == pytest.approx(20)


def test_3mf_components_in_separate_files_are_followed(tmp_path):
    """Bambu Studio projects keep meshes under 3D/Objects and refer to them."""
    path = tmp_path / "bambu.3mf"
    meshio.write_3mf(str(tmp_path / "inner.3mf"), [("cube", box())])
    with zipfile.ZipFile(tmp_path / "inner.3mf") as zf:
        inner = zf.read("3D/3dmodel.model").decode().replace('<object id="1"', '<object id="7"')
    root = (
        f'<?xml version="1.0"?><model unit="millimeter" xmlns="{meshio.NS_3MF}" xmlns:p="{meshio.NS_PROD}">'
        '<resources><object id="2" name="Cube A" type="model"><components>'
        '<component p:path="/3D/Objects/object_1.model" objectid="7" transform="1 0 0 0 1 0 0 0 1 100 0 0"/>'
        '</components></object></resources>'
        '<build><item objectid="2" transform="1 0 0 0 1 0 0 0 1 0 50 0"/></build></model>'
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("3D/3dmodel.model", root)
        zf.writestr("3D/Objects/object_1.model", inner)
    (name, verts, tris), = meshio.read_3mf(path.read_bytes())
    assert name == "Cube A"
    solid = meshio.from_arrays(verts, tris)
    assert solid.bounding_box()[:3] == pytest.approx((100, 50, 0))


def test_bad_3mf():
    with pytest.raises(DesignError, match="zip"):
        meshio.read_3mf(b"not a zip")
