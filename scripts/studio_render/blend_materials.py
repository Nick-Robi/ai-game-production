import math

if __package__:
    from .blend_images import ImageBank
else:
    from blend_images import ImageBank

EMISSION = "KHR_materials_emissive_strength"
SUPPORTED = {"Base Color", "Alpha", "Metallic", "Roughness", "Normal", "Emission Color"}
LOBE_DEFAULTS = {"IOR": 1.5, "Specular IOR Level": 0.5, "Coat Weight": 0, "Sheen Weight": 0,
                 "Subsurface Weight": 0, "Transmission Weight": 0, "Anisotropic": 0,
                 "Diffuse Roughness": 0, "Thin Film Thickness": 0, "Thin Wall": False}


def source(socket):
    if not socket.is_linked or len(socket.links) != 1:
        raise ValueError(f"Missing direct link for {socket.name}")
    link = socket.links[0]
    if not link.is_valid or link.is_muted or link.from_node.mute:
        raise ValueError(f"Invalid or muted node link for {socket.name}")
    return link.from_node, link.from_socket.name


def direct(socket, kind, output):
    node, name = source(socket)
    if (node.type, name) != (kind, output):
        raise ValueError(f"Unsupported {socket.name} connection. Expected direct {kind} {output}")
    return node


def check_links(node, supported):
    for socket in node.inputs:
        if socket.is_linked and socket.name not in supported:
            raise ValueError(f"Unsupported {node.type} link to {socket.name}")


def shader(tree, kind, output):
    terminal = tree.get_output_node("CYCLES") if tree else None
    if terminal is None or terminal.mute:
        raise ValueError(f"Missing active output for {kind}")
    check_links(terminal, {"Surface"})
    return direct(terminal.inputs["Surface"], kind, output)


def radiance(tree, kind, output):
    node = shader(tree, kind, output)
    check_links(node, set())
    strength = node.inputs["Strength"].default_value
    values = [c * strength for c in node.inputs["Color"].default_value[:3]]
    if any(not 0 <= c <= 1e9 for c in values):
        raise ValueError(f"Invalid {kind} radiance")
    return values


def ambient(world):
    if world is None:
        return [0, 0, 0]
    return radiance(world.node_tree, "BACKGROUND", "Background")


def light(item, lamp, matrix, warnings):
    rgb = radiance(lamp.node_tree, "EMISSION", "Emission")
    if lamp.use_temperature:
        rgb = [c * t for c, t in zip(rgb, lamp.temperature_color, strict=True)]
    color = [c * power for c, power in zip(lamp.color, rgb, strict=True)]
    scale = max(1, *color)
    item["color"] = [c / scale for c in color]
    item["intensity"] *= scale if lamp.type == "SUN" else scale / (4 * math.pi)
    if not lamp.normalize:
        raise ValueError("Material previews require normalized light power")
    if lamp.type == "AREA":
        if lamp.shape not in ("SQUARE", "RECTANGLE") or abs(lamp.spread - math.pi) > 1e-5:
            raise ValueError("Use a square or rectangular area light with full spread")
        x, y = matrix.to_scale()[:2]
        size_y = lamp.size if lamp.shape == "SQUARE" else lamp.size_y
        size = [lamp.size * abs(x), size_y * abs(y)]
        if min(size) <= 0:
            raise ValueError("Area light dimensions must be positive")
        item["extras"] = {"studioArea": size}
        warnings.add("Rectangular area lights use four direct samples each")
    axes = matrix.normalized()
    if not axes.to_3x3().is_orthogonal:
        raise ValueError("Sheared light transforms are unsupported")
    return axes


def require_uv(node, uv):
    if not uv:
        raise ValueError("Textured materials require a render UV map")
    if node.uv_map and node.uv_map != uv:
        raise ValueError("Textures must use the active render UV map")


def image_node(socket, uv):
    node = direct(socket, "TEX_IMAGE", "Color")
    if not uv:
        raise ValueError("Textured materials require a render UV map")
    vector = node.inputs["Vector"]
    if vector.is_linked:
        coords, name = source(vector)
        if coords.type not in ("UVMAP", "TEX_COORD") or name != "UV" or coords.from_instancer:
            raise ValueError("Unsupported texture coordinates. Use the active render UV map")
        if coords.type == "UVMAP":
            require_uv(coords, uv)
    return node


def scalar(socket, uv):
    if not socket.is_linked:
        return None
    node, name = source(socket)
    if node.type == "SEPARATE_COLOR" and node.mode == "RGB":
        return image_node(node.inputs["Color"], uv), ("Red", "Green", "Blue").index(name)
    return image_node(socket, uv), None


def normal_map(socket, uv, images):
    node = direct(socket, "NORMAL_MAP", "Normal")
    require_uv(node, uv)
    check_links(node, {"Color"})
    if node.space != "TANGENT":
        raise ValueError("Use tangent-space normal maps")
    info = images.color(image_node(node.inputs["Color"], uv), "Non-Color")
    return {**info, "scale": node.inputs["Strength"].default_value}


def color(inputs, uv, images, pbr):
    base, alpha = inputs["Base Color"], inputs["Alpha"]
    rgb = list(base.default_value[:3])
    if base.is_linked:
        node = image_node(base, uv)
        if alpha.is_linked and direct(alpha, "TEX_IMAGE", "Alpha") != node:
            raise ValueError("Alpha must come from the Base Color texture")
        pbr["baseColorTexture"] = images.color(node, alpha=alpha.is_linked)
        rgb = [1, 1, 1]
    elif alpha.is_linked:
        raise ValueError("Alpha must come from the Base Color texture")
    rgba = [*rgb, 1 if alpha.is_linked else alpha.default_value]
    if any(not 0 <= c <= 1 for c in rgba):
        raise ValueError("Invalid Principled base color or alpha")
    pbr["baseColorFactor"] = rgba
    return alpha.is_linked or rgba[3] < 1


def emission(inputs, uv, images, entry, doc):
    socket = inputs["Emission Color"]
    strength = inputs["Emission Strength"].default_value
    rgb = list(socket.default_value[:3])
    if socket.is_linked:
        entry["emissiveTexture"] = images.color(image_node(socket, uv))
        rgb = [1, 1, 1]
    if min(rgb) < 0 or strength < 0:
        raise ValueError("Negative emission is unsupported")
    scale = max(1, *rgb)
    entry["emissiveFactor"] = [c / scale for c in rgb]
    if strength * scale != 1:
        entry["extensions"] = {EMISSION: {"emissiveStrength": strength * scale}}
        if EMISSION not in doc.setdefault("extensionsUsed", []):
            doc["extensionsUsed"].append(EMISSION)


class Materials:
    def __init__(self, doc, payload, warnings):
        self.doc = doc
        self.warnings = warnings
        self.images = ImageBank(doc, payload)
        self.indices = {}

    def index(self, mat, uv):
        key = (mat.as_pointer() if mat else 0, uv)
        if key not in self.indices:
            if mat:
                entry = self.principled(mat, uv)
            else:
                entry = {"doubleSided": True, "pbrMetallicRoughness": {
                    "baseColorFactor": [0.8, 0.8, 0.8, 1], "metallicFactor": 0, "roughnessFactor": 0.5}}
                self.warnings.add("Unassigned faces use neutral diffuse gray")
            self.indices[key] = len(self.doc["materials"])
            self.doc["materials"].append(entry)
        return self.indices[key]

    def principled(self, mat, uv):
        bsdf = shader(mat.node_tree, "BSDF_PRINCIPLED", "BSDF")
        check_links(bsdf, SUPPORTED)
        inputs = bsdf.inputs
        if (any(inputs[k].default_value != v for k, v in LOBE_DEFAULTS.items()) or
                tuple(inputs["Specular Tint"].default_value[:3]) != (1, 1, 1)):
            self.warnings.add("Additional Principled lobes, specular settings and IOR use glTF defaults")
        roughness, metallic = scalar(inputs["Roughness"], uv), scalar(inputs["Metallic"], uv)
        pbr = {"roughnessFactor": 1 if roughness else inputs["Roughness"].default_value,
               "metallicFactor": 1 if metallic else inputs["Metallic"].default_value}
        entry = {"name": mat.name, "doubleSided": True, "pbrMetallicRoughness": pbr}
        if color(inputs, uv, self.images, pbr):
            entry.update(alphaMode="MASK", alphaCutoff=0.5)
            self.warnings.add("Alpha uses a 0.5 cutoff. Blending is unsupported")
        if roughness or metallic:
            pbr["metallicRoughnessTexture"] = self.images.metallic_roughness(roughness, metallic)
        if inputs["Normal"].is_linked:
            entry["normalTexture"] = normal_map(inputs["Normal"], uv, self.images)
        emission(inputs, uv, self.images, entry, self.doc)
        return entry
