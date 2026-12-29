import fs from "node:fs";
import path from "node:path";

export function walkFiles(rootDir, baseDir = rootDir, out = []) {
  for (const e of fs.readdirSync(rootDir, { withFileTypes: true })) {
    const full = path.join(rootDir, e.name), rel = path.relative(baseDir, full).replace(/\\/g, "/");
    if (e.isDirectory() && !(e.name === "node_modules" && (rel === "node_modules" || rel === "humanoit-bridge/node_modules"))) walkFiles(full, baseDir, out);
    else if (e.isFile()) out.push({ rel, full });
  }
  return out;
}

export function readAccessor(bin, accessor, view) {
  const Type = { 5126: Float32Array, 5125: Uint32Array, 5123: Uint16Array, 5121: Uint8Array }[accessor.componentType];
  const width = { VEC3: 3, VEC2: 2, VEC4: 4, SCALAR: 1 }[accessor.type];
  if (!Type || !width || accessor.sparse) throw new Error("Unsupported GLB accessor");
  const offset = accessor.byteOffset ?? 0, start = view.byteOffset ?? 0, count = accessor.count;
  const packed = width * Type.BYTES_PER_ELEMENT, stride = view.byteStride ?? packed;
  if (![offset, start, count, stride, view.byteLength].every(Number.isSafeInteger) ||
      offset < 0 || start < 0 || count < 1 || stride < packed || stride % Type.BYTES_PER_ELEMENT ||
      start + view.byteLength > bin.byteLength || offset + (count - 1) * stride + packed > view.byteLength) {
    throw new Error("Invalid GLB accessor bounds or stride");
  }
  const values = new Type(count * width);
  for (let i = 0; i < count; i++) {
    values.set(new Type(bin.buffer, bin.byteOffset + start + offset + i * stride, width), i * width);
  }
  return values;
}
