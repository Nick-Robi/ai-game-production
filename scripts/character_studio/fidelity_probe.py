import json
from pathlib import Path
import sys
import tempfile

import bmesh
import bpy
from mathutils import Matrix

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
import fidelity
import frames


def _figure(name, crest):
    parts = [
        (0, 1.15, .5, .28, .7),
        (0, 1.72, .36, .32, .4),
        (-.57, 1.4, .62, .18, .18),
        (.57, 1.4, .62, .18, .18),
        (-.13, .39, .21, .23, .78),
        (.13, .39, .21, .23, .78),
    ]
    if crest:
        parts.append((0, 2.02, .022, .04, .18))
    bm = bmesh.new()
    for x, z, width, depth, height in parts:
        transform = Matrix.Translation((x, 0, z)) @ Matrix.Diagonal((width, depth, height, 1))
        bmesh.ops.create_cube(bm, size=1, matrix=transform, calc_uvs=False)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = (1, -2, .5)
    obj.rotation_euler = (.21, .33, -.43)
    obj.scale = (1.2, .85, 1.1)
    bpy.context.view_layer.update()
    return obj


def _copy(obj):
    result = obj.copy()
    result.data = obj.data.copy()
    bpy.context.scene.collection.objects.link(result)
    return result


def _head():
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2, calc_uvs=False)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=5, use_grid_fill=True)
    for vertex in bm.verts:
        vertex.co.normalize()
        vertex.co.x *= .8
        vertex.co.y *= .9
    for edge in bm.edges:
        edge.seam = all(abs(v.co.x) < 1e-6 for v in edge.verts)
    mesh = bpy.data.meshes.new("Head")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("Head", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location.z = 1
    mesh.materials.append(bpy.data.materials.new("Clay"))
    for face in mesh.polygons:
        face.use_smooth = True
    return obj


def _state(obj):
    return (
        obj.matrix_world.copy(), tuple(tuple(v.co) for v in obj.data.vertices),
        tuple(tuple(f.vertices) for f in obj.data.polygons),
        tuple(e.use_seam for e in obj.data.edges),
        tuple(tuple(p.vector) for layer in obj.data.uv_layers for p in layer.uv),
    )


def run():
    source = _figure("Sculpt", True)
    cage = _figure("Cage", True)
    cage.data.transform(cage.matrix_world)
    cage.matrix_world = Matrix.Identity(4)
    cage.data.edges[0].use_seam = True
    movable = next(i for i in range(8) if i not in cage.data.edges[0].vertices)
    cage.data.vertices[movable].co += (cage.data.vertices[movable].co - source.location) * .002
    cage.data.update()
    bpy.context.view_layer.update()
    original = _state(source), _state(cage)
    prepared = fidelity.prepare(source, cage)
    before = _state(prepared)
    result = {"valid": fidelity.compare(source, prepared)}
    old_uv = [tuple(v.vector) for v in prepared.data.uv_layers.active.uv]
    replacement = fidelity.prepare(source, prepared, new_uv=True, transfer=True)
    assert len(replacement.data.uv_layers) == 2 and replacement.data.has_custom_normals
    assert old_uv == [tuple(v.vector) for v in replacement.data.uv_layers[0].uv]
    assert fidelity.compare(source, replacement)["status"] == "PASS"
    with tempfile.TemporaryDirectory() as folder:
        frames.publish(folder, "cage", [replacement])
        frame = frames.pending(folder, set())
        assert bpy.ops.wm.ply_import(filepath=str(frame), merge_verts=False) == {"FINISHED"}
        preview = bpy.context.active_object.data
        assert len(preview.vertices) == len(replacement.data.vertices)
        assert len(preview.polygons) == len(replacement.data.polygons)
    second = fidelity.prepare(source, prepared)
    result["independent"] = (
        prepared.data != cage.data and prepared.name in bpy.context.scene.objects
        and second.data != prepared.data and before == _state(prepared)
        and before[2:] == _state(second)[2:] and before[2] == original[1][2]
        and prepared.data.edges[0].use_seam
        and original == (_state(source), _state(cage))
    )
    result["projection"] = (prepared.data.vertices[movable].co - cage.data.vertices[movable].co).length
    try:
        fidelity.prepare(source, None)
    except ValueError as exc:
        result["missing_cage"] = str(exc)
    result["no_uv"] = fidelity.compare(source, cage)
    thin = fidelity.prepare(source, _figure("WithoutCrest", False))
    result["thin"] = fidelity.compare(source, thin)
    result["extra"] = fidelity.compare(thin, prepared)
    overlap = _copy(prepared)
    uv = overlap.data.uv_layers.active.uv
    for i in range(4):
        uv[4 + i].vector = uv[i].vector
    result["overlap"] = fidelity.compare(source, overlap)
    stretched = _copy(prepared)
    for corner in stretched.data.uv_layers.active.uv:
        corner.vector.x *= .01
    result["distortion"] = fidelity.compare(source, stretched)
    pinched = _copy(prepared)
    uv = pinched.data.uv_layers.active.uv
    uv[1].vector = uv[0].vector
    result["pinched"] = fidelity.compare(source, pinched)
    shifted = _copy(prepared)
    shifted.location.x += .4
    result["shifted"] = fidelity.compare(source, shifted)
    opened = _copy(prepared)
    bm = bmesh.new()
    bm.from_mesh(opened.data)
    bm.faces.remove(next(iter(bm.faces)))
    bm.to_mesh(opened.data)
    bm.free()
    result["open"] = fidelity.compare(source, opened)
    collapsed = _copy(prepared)
    for vertex in collapsed.data.vertices:
        vertex.co = (0, 0, 0)
    collapsed.data.update()
    result["collapse"] = fidelity.compare(source, collapsed)
    inverted = _copy(prepared)
    inverted.data.flip_normals()
    result["inverted"] = fidelity.compare(source, inverted)
    triangulated = _copy(prepared)
    bm = bmesh.new()
    bm.from_mesh(triangulated.data)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bm.to_mesh(triangulated.data)
    bm.free()
    result["triangles"] = fidelity.compare(source, triangulated)
    rotated = _head()
    rotated.rotation_euler.z = 1.5707963267948966
    bpy.context.view_layer.update()
    flat = _copy(rotated)
    for face in flat.data.polygons:
        face.use_smooth = False
    bpy.context.view_layer.update()
    transferred = fidelity.prepare(rotated, flat, transfer=True)
    bpy.context.view_layer.update()
    agreement = fidelity.compare(rotated, transferred)["metrics"]["source_to_candidate"]["normal_cosine"]
    assert agreement > .999, agreement
    head = _head()
    rounded = fidelity.prepare(head, head)
    result["rounded"] = fidelity.compare(head, rounded)
    result["retained_seams"] = sum(
        edge.use_seam and rounded.data.edges[edge.index].use_seam for edge in head.data.edges
    )
    unsplit = next(edge for edge in rounded.data.edges if not edge.use_seam)
    unsplit.use_seam = True
    result["uncut"] = fidelity.compare(head, rounded)
    result["version"] = bpy.app.version[:2]
    return result


if __name__ == "__main__":
    print("FIDELITY=" + json.dumps(run(), allow_nan=False))
