import struct
import zlib

PNG = b"\x89PNG\r\n\x1a\n"
FILTERS = {"Closest": 9728, "Linear": 9729}
WRAPS = {"REPEAT": 10497, "EXTEND": 33071, "MIRROR": 33648}
MAX_PIXELS = 16 * 1024**2
MAX_BYTES = 32 * 1024**2


def dimensions(image):
    if image.source == "GENERATED":
        width, height = image.generated_width, image.generated_height
    elif image.source == "FILE" and image.packed_file and len(image.packed_files) == 1:
        if image.packed_file.size > MAX_BYTES:
            raise ValueError("Packed image exceeds the native size limit")
        header = image.packed_file.data[:29]
        if (len(header) != 29 or header[:16] != PNG + b"\0\0\0\rIHDR" or
                header[24] != 8 or header[25] not in (0, 2, 3, 4, 6)):
            raise ValueError("Use packed 8-bit PNG images")
        width, height = struct.unpack_from(">II", header, 16)
    else:
        raise ValueError("Expected a single packed PNG or generated image")
    if not (1 <= width <= 4096 and 1 <= height <= 4096):
        raise ValueError("Texture dimensions must be between 1 and 4096")
    return width, height


def sampler(node):
    if node.projection != "FLAT" or node.interpolation not in FILTERS or node.extension not in WRAPS:
        raise ValueError("Use flat, Closest or Linear textures with Repeat, Extend or Mirror wrapping")
    return FILTERS[node.interpolation], WRAPS[node.extension]


def chunk(tag, data):
    checksum = zlib.crc32(data, zlib.crc32(tag))
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", checksum)


def png(width, height, rows):
    head = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return PNG + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(rows, 2)) + chunk(b"IEND", b"")


def read_pixels(image, width, height):
    import numpy as np
    if tuple(image.size) != (width, height) or image.is_float or image.channels != 4:
        raise ValueError("Missing texture data or unsupported pixel format. Use 8-bit PNG")
    if image.alpha_mode not in ("STRAIGHT", "CHANNEL_PACKED", "NONE"):
        raise ValueError("Premultiplied image alpha is unsupported")
    values = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(values)
    np.rint(values * 255, out=values)
    # WHY(spec): Blender pixels begin at the lower left. PNG scanlines begin at the upper left.
    return values.astype(np.uint8).reshape(height, width, 4)[::-1]


class ImageBank:
    def __init__(self, doc, payload):
        self.doc = doc
        self.payload = payload
        self.sources = {}
        self.images = {}
        self.textures = {}
        self.input_pixels = self.output_pixels = 0

    def source(self, node, space):
        image = node.image
        if image is None:
            raise ValueError("Image Texture has no image")
        if image.colorspace_settings.name != space:
            raise ValueError(f"Expected {space} image for this material input")
        key = image.as_pointer()
        if key not in self.sources:
            width, height = dimensions(image)
            self.input_pixels += width * height
            if self.input_pixels > MAX_PIXELS or len(self.sources) >= 64:
                raise ValueError("Source textures exceed 64 images or 16 Mi pixels")
            self.sources[key] = read_pixels(image, width, height)
        return key

    def encode(self, channels):
        import numpy as np
        arrays = [self.sources[key] for key, _ in channels if key is not None]
        height, width, _ = arrays[0].shape
        if any(a.shape != arrays[0].shape for a in arrays):
            raise ValueError("Use matching texture dimensions for metallic and roughness")
        self.output_pixels += width * height
        if self.output_pixels > MAX_PIXELS or len(self.images) >= 64:
            raise ValueError("Snapshot exceeds 64 images or 16 Mi pixels")
        rows = np.empty((height, 1 + width * 4), dtype=np.uint8)
        rows[:, 0] = 0
        for i, (key, channel) in enumerate(channels):
            rows[:, i+1::4] = 255 if key is None else self.sources[key][:, :, channel]
        data = png(width, height, rows)
        if len(data) + len(self.payload) > MAX_BYTES:
            raise ValueError("Textures exceed the native GLB size limit")
        views = self.doc["bufferViews"]
        self.doc.setdefault("images", []).append({"bufferView": len(views), "mimeType": "image/png"})
        views.append({"buffer": 0, "byteOffset": len(self.payload), "byteLength": len(data)})
        self.payload.extend(data)
        self.payload.extend(b"\0" * (-len(data) % 4))
        return len(self.doc["images"]) - 1

    def texture(self, channels, sampling):
        if channels not in self.images:
            self.images[channels] = self.encode(channels)
        key = self.images[channels], sampling
        if key not in self.textures:
            mag, wrap = sampling
            samplers = self.doc.setdefault("samplers", [])
            textures = self.doc.setdefault("textures", [])
            if len(textures) >= 64:
                raise ValueError("Snapshot exceeds 64 textures")
            textures.append({"source": key[0], "sampler": len(samplers)})
            samplers.append({"minFilter": mag, "magFilter": mag, "wrapS": wrap, "wrapT": wrap})
            self.textures[key] = len(textures) - 1
        return {"index": self.textures[key]}

    def color(self, node, space="sRGB", alpha=False):
        sampling = sampler(node)
        key = self.source(node, space)
        channels = ((key, 0), (key, 1), (key, 2), (key if alpha else None, 3))
        return self.texture(channels, sampling)

    def metallic_roughness(self, roughness, metallic):
        channels = [(None, i) for i in range(4)]
        sampling = None
        for index, source in enumerate((roughness, metallic), 1):
            if source is None:
                continue
            node, channel = source
            current = sampler(node)
            if sampling and current != sampling:
                raise ValueError("Use matching metallic and roughness sampling")
            sampling = current
            key = self.source(node, "Non-Color")
            if channel is None:
                rgb = self.sources[key][:, :, :3]
                if not (rgb == rgb[:, :, :1]).all():
                    raise ValueError("Use grayscale or Separate Color for metallic and roughness")
                channel = 0
            channels[index] = key, channel
        return self.texture(tuple(channels), sampling)
