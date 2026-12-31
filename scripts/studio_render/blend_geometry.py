import json
import math
import struct

if __package__:
    from .blend_materials import Materials, ambient, light
else:
    from blend_materials import Materials, ambient, light

LIGHTS = "KHR_lights_punctual"
SIZE_LIMIT = 32 * 1024 * 1024


def transform(matrix):
    if not matrix.determinant():
        raise ValueError("Singular object transform")
    return [value for x, y, z, w in matrix.col for value in (x, z, -y, w)]


def projection(camera, graph, width, height):
    lens = camera.data
    if lens.type not in ("PERSP", "ORTHO") or lens.shift_x or lens.shift_y:
        raise ValueError("Rust requires a perspective or orthographic camera without lens shift")
    matrix = camera.calc_matrix_camera(graph, x=width, y=height)
    fx, fy = matrix[0][0], matrix[1][1]
    if min(fx, fy, lens.clip_start) <= 0 or lens.clip_end <= lens.clip_start:
        raise ValueError("Invalid camera projection")
    limits = {"znear": lens.clip_start, "zfar": lens.clip_end}
    if lens.type == "ORTHO":
        return {"type": "orthographic", "orthographic": {**limits, "xmag": 1/fx, "ymag": 1/fy}}
    return {"type": "perspective", "perspective": {**limits, "aspectRatio": fy/fx, "yfov": 2*math.atan(1/fy)}}


def punctual(lamp, warnings, materials=False):
    kinds = {"SUN": "directional", "SPOT": "spot", "POINT": "point", "AREA": "point"}
    if lamp.type not in kinds or lamp.energy < 0:
        raise ValueError("Unsupported light type or negative energy")
    item = {"type": kinds[lamp.type], "color": list(lamp.color), "intensity": lamp.energy * 2**lamp.exposure}
    if lamp.type == "AREA" and not materials:
        warnings.add("Area lights approximated as points")
    if lamp.type == "SPOT":
        outer = lamp.spot_size / 2
        inner = outer * (1 - max(0.0001, lamp.spot_blend))
        item["spot"] = {"outerConeAngle": outer, "innerConeAngle": inner}
    if lamp.type != "SUN" and lamp.use_custom_distance:
        item["range"] = lamp.cutoff_distance
    return item


def columns(items, field, width=1, floating=False):
    import numpy as np
    values = np.empty(len(items)*width, dtype="<f4" if floating else "<i4")
    items.foreach_get(field, values)
    return values.reshape(-1, width) if width > 1 else values


def triangle_tangents(mesh, uv):
    import numpy as np
    loops = columns(mesh.loop_triangles, "loops", 3)
    xyz = columns(mesh.vertices, "co", 3, True)[columns(mesh.loops, "vertex_index")]
    normals = columns(mesh.corner_normals, "vector", 3, True)
    a, b, c = loops.T
    u1, v1 = (uv[b] - uv[a]).T
    u2, v2 = (uv[c] - uv[a]).T
    direction = np.sign(u1 * v2 - u2 * v1)
    edge1, edge2 = xyz[b] - xyz[a], xyz[c] - xyz[a]

    def accumulate(x, y):
        delta = edge1 * (x * direction)[:, None] - edge2 * (y * direction)[:, None]
        result = np.zeros_like(normals)
        for corner in loops.T:
            np.add.at(result, corner, delta)
        return result

    tangent = accumulate(v2, v1)
    tangent -= normals * (normals * tangent).sum(axis=1, keepdims=True)
    length = np.linalg.norm(tangent, axis=1, keepdims=True)
    np.divide(tangent, length, out=tangent, where=length > 0)
    bitangent = accumulate(-u2, -u1)
    sign = np.sign((np.cross(normals, tangent) * bitangent).sum(axis=1))
    return np.column_stack((tangent, sign))


def coordinates(mesh, layer, tangents, warnings):
    import numpy as np
    uv = columns(layer.uv, "vector", 2, True)
    if not np.isfinite(uv).all():
        raise ValueError("Nonfinite UV coordinates")
    attrs = {"TEXCOORD_0": uv}
    # WHY(platform): Blender 5.3 calc_tangents accepts only triangle and quad meshes.
    if tangents and columns(mesh.polygons, "loop_total").max() > 4:
        attrs["TANGENT"] = triangle_tangents(mesh, uv)
        warnings.add("Meshes with n-gons derive normal-map tangents from evaluated triangles")
    elif tangents:
        mesh.calc_tangents(uvmap=layer.name)
        xyz = columns(mesh.loops, "tangent", 3, True)
        sign = columns(mesh.loops, "bitangent_sign", floating=True)
        # WHY(spec): glTF tangent.w preserves the bitangent direction of Blender's OpenGL normal map.
        attrs["TANGENT"] = np.column_stack((xyz, sign))
    uv[:, 1] = 1.0 - uv[:, 1]
    return attrs


def surfaces(mesh, slots, unique, counts, attrs, mapped):
    import numpy as np
    points = columns(mesh.vertices, "co", 3, True)
    normals = columns(mesh.corner_normals, "vector", 3, True)
    vertices = columns(mesh.loops, "vertex_index")
    if len(vertices) != len(normals):
        raise ValueError("Incomplete corner normals")
    # WHY(spec): glTF uses one index for both vertex positions and split normals.
    components = [vertices, normals.view("<i4"), *(x.view("<i4") for x in attrs.values())]
    keys = np.column_stack(components)
    keys = keys.view(f"V{keys.strides[0]}").ravel()
    loops = columns(mesh.loop_triangles, "loops", 3)
    if len(unique) > 1:
        loops = loops[np.argsort(slots, kind="stable")]
    start = 0
    for slot, size in zip(unique, counts, strict=True):
        group = loops[start:start+size].ravel()
        start += size
        _, first, indices = np.unique(keys[group], return_index=True, return_inverse=True)
        selected = group[first]
        coords, directions = points[vertices[selected]], normals[selected]
        if not np.isfinite(coords).all() or not np.isfinite(directions).all() or not directions.any(axis=1).all():
            raise ValueError("Nonfinite mesh data or invalid normals")
        extra = {key: arr[selected] for key, arr in attrs.items() if key != "TANGENT" or slot in mapped}
        if "TANGENT" in extra:
            tangent = extra["TANGENT"]
            if not np.isfinite(tangent).all() or not (abs(tangent[:, 3]) == 1).all():
                raise ValueError("Invalid tangent frame for normal map")
        yield slot, coords, directions, indices.astype("<u4"), extra


class Snapshot:
    def __init__(self, materials=False):
        self.doc = {"asset": {"version": "2.0", "generator": "Studio render snapshot"}, "scene": 0,
                    "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": []}
        self.payload = bytearray()
        self.materials = {}
        self.meshes = {}
        self.lights = []
        self.triangles = self.vertices = self.instances = self.mesh_nodes = 0
        self.warnings = {"Opaque or alpha-tested, two-sided surfaces. No depth of field or motion blur"}
        self.profile = Materials(self.doc, self.payload, self.warnings) if materials else None
        if self.profile:
            self.warnings.add("Direct metallic-roughness lighting and constant ambient. No indirect bounces")
        else:
            self.warnings.add("Viewport material colors only. Shader nodes, textures and world lighting are omitted")

    def camera(self, camera, graph, width, height):
        obj = camera.evaluated_get(graph)
        if not obj.is_evaluated:
            raise ValueError("Camera unavailable in render layer")
        cameras = self.doc.setdefault("cameras", [])
        self.doc["nodes"].append({"name": camera.name, "camera": len(cameras),
                                  "matrix": transform(obj.matrix_world.normalized())})
        cameras.append(projection(obj, graph, width, height))

    def buffer(self, values, indices=False, bounds=False):
        views, accessors = self.doc["bufferViews"], self.doc["accessors"]
        attr = {"bufferView": len(views), "count": len(values), "componentType": 5125 if indices else 5126,
                "type": "SCALAR" if indices else f"VEC{values.shape[1]}"}
        if bounds:
            attr.update(min=values.min(axis=0).tolist(), max=values.max(axis=0).tolist())
        views.append({"buffer": 0, "byteOffset": len(self.payload), "byteLength": values.nbytes,
                      "target": 34963 if indices else 34962})
        if len(self.payload) + values.nbytes > SIZE_LIMIT:
            raise ValueError("Snapshot exceeds native GLB size limit")
        self.payload.extend(values.tobytes())
        accessors.append(attr)
        return len(accessors)-1

    def material(self, mat):
        rgba = tuple(mat.diffuse_color) if mat else (0.8, 0.8, 0.8, 1.0)
        if rgba not in self.materials:
            if any(c < 0 or c > 1 for c in rgba):
                raise ValueError("Material color outside the unit interval")
            entry = {"doubleSided": True, "pbrMetallicRoughness": {"baseColorFactor": rgba, "metallicFactor": 0}}
            if rgba[3] < 1:
                entry.update(alphaMode="MASK", alphaCutoff=0.5)
                self.warnings.add("Material opacity uses a 0.5 cutoff. Blending is unsupported")
            self.materials[rgba] = len(self.doc["materials"])
            self.doc["materials"].append(entry)
        return self.materials[rgba]

    def encode_mesh(self, mesh, materials):
        import numpy as np
        if len(mesh.loops) > 1_500_000 or len(mesh.vertices) > 1_000_000:
            raise ValueError("Mesh exceeds the native geometry budget")
        slots = columns(mesh.loop_triangles, "material_index")
        unique, counts = np.unique(slots, return_counts=True)
        if len(unique) > 1024:
            raise ValueError("Too many material groups")
        layer = next((uv for uv in mesh.uv_layers if uv.active_render), None) if self.profile else None
        groups = {}
        mapped = set()
        for slot in unique:
            material = materials[slot] if 0 <= slot < len(materials) else None
            if self.profile:
                index = self.profile.index(material, layer.name if layer else None)
                if "normalTexture" in self.doc["materials"][index]:
                    mapped.add(slot)
                groups[slot] = index
            else:
                groups[slot] = self.material(material)
        extra = coordinates(mesh, layer, mapped, self.warnings) if layer else {}
        primitives = []
        count = 0
        for slot, points, normals, ids, channels in surfaces(mesh, slots, unique, counts, extra, mapped):
            attrs = {"POSITION": self.buffer(points, bounds=True), "NORMAL": self.buffer(normals)}
            attrs.update({key: self.buffer(values) for key, values in channels.items()})
            primitives.append({"attributes": attrs, "indices": self.buffer(ids, indices=True),
                               "material": groups[slot]})
            count += len(points)
        self.doc["meshes"].append({"primitives": primitives})
        return len(self.doc["meshes"])-1, count

    def mesh(self, obj):
        mesh = obj.data
        if not mesh.polygons:
            self.warnings.add("Loose vertices and edges are omitted")
            return None
        self.triangles += len(mesh.loop_triangles)
        if self.triangles > 500_000:
            raise ValueError("Scene exceeds 500000 triangles")
        materials = tuple(slot.material for slot in obj.material_slots)
        key = mesh.as_pointer(), tuple(mat.as_pointer() if mat else 0 for mat in materials)
        if key not in self.meshes:
            self.meshes[key] = self.encode_mesh(mesh, materials)
        index, count = self.meshes[key]
        self.vertices += count
        self.mesh_nodes += 1
        if self.vertices > 1_000_000:
            raise ValueError("Scene exceeds 1000000 split vertices")
        return index

    def collect(self, graph):
        if self.profile:
            self.ambient = ambient(graph.scene_eval.world)
        for inst in graph.object_instances:
            obj = inst.object
            if not inst.show_self:
                continue
            matrix = inst.matrix_world
            if obj.type == "LIGHT":
                if len(self.lights) >= 16:
                    raise ValueError("Rust supports up to 16 lights")
                entry = {"extensions": {LIGHTS: {"light": len(self.lights)}}}
                item = punctual(obj.data, self.warnings, self.profile is not None)
                if self.profile:
                    matrix = light(item, obj.data, matrix, self.warnings)
                self.lights.append(item)
            elif obj.type == "MESH":
                index = self.mesh(obj)
                if index is None:
                    continue
                entry = {"mesh": index}
                self.instances += int(inst.is_instance)
            else:
                # WHY(platform): Blender 5.3 emits evaluated text and curve surfaces as additional MESH instances.
                if obj.type not in ("CAMERA", "EMPTY", "FONT", "CURVE", "SURFACE", "ARMATURE", "LATTICE"):
                    self.warnings.add(f"Skipped {obj.type} objects")
                continue
            self.doc["nodes"].append({**entry, "name": obj.name, "matrix": transform(matrix)})
            if len(self.doc["nodes"]) > 8192:
                raise ValueError("Scene exceeds 8192 nodes")
        if not self.triangles:
            raise ValueError("No visible render triangles")
        if self.lights:
            self.doc.setdefault("extensionsUsed", []).append(LIGHTS)
            self.doc["extensions"] = {LIGHTS: {"lights": self.lights}}
            if self.profile:
                self.warnings.add("Punctual lights use hard shadows. Light linking and per-light visibility are omitted")
            else:
                self.warnings.add("RAW punctual lighting. No light nodes, temperature, soft shadows or light linking")
        elif not self.profile:
            self.warnings.add("No scene lights. Native lighting uses a default directional light")

    def save(self, path):
        self.doc["scenes"] = [{"nodes": list(range(len(self.doc["nodes"])))}]
        diagnostics = {}
        if self.profile:
            self.doc["scenes"][0]["extras"] = {"studioAmbient": self.ambient}
            diagnostics = {"image_count": len(self.doc.get("images", [])),
                           "texture_count": len(self.doc.get("textures", []))}
        self.doc["buffers"] = [{"byteLength": len(self.payload)}]
        encoded = json.dumps(self.doc, separators=(",", ":"), allow_nan=False).encode()
        encoded += b" " * (-len(encoded) % 4)
        length = 28 + len(encoded) + len(self.payload)
        if length > SIZE_LIMIT or sum(encoded.count(c) for c in b"[{,") > 100_000:
            raise ValueError("Snapshot exceeds native GLB size or metadata limit")
        with path.open("xb") as out:
            out.write(struct.pack("<4sIII4s", b"glTF", 2, length, len(encoded), b"JSON"))
            out.write(encoded)
            out.write(struct.pack("<I4s", len(self.payload), b"BIN\0"))
            out.write(self.payload)
        return {**diagnostics, "triangles": self.triangles, "vertices": self.vertices, "instances": self.instances,
                "mesh_nodes": self.mesh_nodes, "lights": len(self.lights), "warnings": sorted(self.warnings)}
