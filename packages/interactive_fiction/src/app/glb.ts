/**
 * Reads a mesh room: the binary glTF `tools/worlds/own/build.py` writes — one
 * mesh whose primitives share one picture, with float positions, texture
 * coordinates as floats or normalised 16-bit numbers, and 16- or 32-bit
 * indices. Not a general glTF reader: the page and the build draw the picture
 * themselves, without a loader that would fetch it through a `blob:` URL the
 * site's Content-Security-Policy refuses.
 */

export interface MeshRoom {
  /** Three numbers a vertex, in the world's axes (y down, z forward). */
  positions: Float32Array;
  /** Two numbers a vertex, from the picture's top-left corner. */
  uvs: Float32Array;
  indices: Uint32Array;
  /** The picture the mesh is textured with, as the file holds it. */
  image: { bytes: Uint8Array; mime: string };
}

const GLTF = 0x46546c67;
const JSON_CHUNK = 0x4e4f534a;
const BIN_CHUNK = 0x004e4942;
const UNSIGNED_SHORT = 5123;
const UNSIGNED_INT = 5125;
const FLOAT = 5126;
const BYTES: Record<number, number> = { [UNSIGNED_SHORT]: 2, [UNSIGNED_INT]: 4, [FLOAT]: 4 };

interface Accessor {
  bufferView: number;
  byteOffset?: number;
  componentType: number;
  normalized?: boolean;
  count: number;
  type: string;
}

interface BufferView {
  byteOffset?: number;
  byteLength: number;
  byteStride?: number;
}

export function readMeshRoom(file: ArrayBuffer): MeshRoom {
  const data = new DataView(file);
  if (file.byteLength < 20 || data.getUint32(0, true) !== GLTF || data.getUint32(4, true) !== 2) throw new Error("Not a binary glTF 2 file.");
  let json: any;
  let bin: Uint8Array | undefined;
  for (let at = 12; at + 8 <= file.byteLength; ) {
    const length = data.getUint32(at, true);
    const kind = data.getUint32(at + 4, true);
    const chunk = new Uint8Array(file, at + 8, length);
    if (kind === JSON_CHUNK) json = JSON.parse(new TextDecoder().decode(chunk));
    else if (kind === BIN_CHUNK) bin = chunk;
    at += 8 + length;
  }
  const primitives = json?.meshes?.[0]?.primitives as { attributes?: Record<string, number>; indices?: number }[] | undefined;
  if (!bin || !primitives?.length) throw new Error("A mesh room needs one mesh and its binary chunk.");
  const all = bin;

  const view = (index: number): Uint8Array => {
    const v = json.bufferViews?.[index] as BufferView | undefined;
    if (!v || v.byteStride) throw new Error("A mesh room's data is tightly packed.");
    return all.subarray(v.byteOffset ?? 0, (v.byteOffset ?? 0) + v.byteLength);
  };
  /** An accessor of one of `types`, and its bytes copied so they are aligned whatever the file's offsets. */
  const read = (index: number | undefined, type: string, per: number, types: number[]): { a: Accessor; buffer: ArrayBuffer } => {
    const a = json.accessors?.[index ?? -1] as Accessor | undefined;
    if (!a || a.type !== type || !types.includes(a.componentType)) throw new Error(`A mesh room's ${type} accessor is missing or of another type.`);
    const length = a.count * per * BYTES[a.componentType];
    const bytes = view(a.bufferView).subarray(a.byteOffset ?? 0, (a.byteOffset ?? 0) + length);
    if (bytes.byteLength !== length) throw new Error("A mesh room's accessor runs past its data.");
    return { a, buffer: bytes.slice().buffer };
  };

  const parts = primitives.map((primitive) => {
    const positions = new Float32Array(read(primitive.attributes?.POSITION, "VEC3", 3, [FLOAT]).buffer);
    const uv = read(primitive.attributes?.TEXCOORD_0, "VEC2", 2, [FLOAT, UNSIGNED_SHORT]);
    if (uv.a.componentType === UNSIGNED_SHORT && !uv.a.normalized) throw new Error("A mesh room's 16-bit texture coordinates are normalised.");
    const uvs = uv.a.componentType === FLOAT ? new Float32Array(uv.buffer) : Float32Array.from(new Uint16Array(uv.buffer), (n) => n / 65535);
    const index = read(primitive.indices, "SCALAR", 1, [UNSIGNED_SHORT, UNSIGNED_INT]);
    const indices = index.a.componentType === UNSIGNED_INT ? new Uint32Array(index.buffer) : new Uint16Array(index.buffer);
    if (uvs.length / 2 !== positions.length / 3) throw new Error("A mesh room has a texture coordinate for every vertex.");
    return { positions, uvs, indices };
  });

  const vertices = parts.reduce((n, p) => n + p.positions.length / 3, 0);
  const positions = new Float32Array(vertices * 3);
  const uvs = new Float32Array(vertices * 2);
  const indices = new Uint32Array(parts.reduce((n, p) => n + p.indices.length, 0));
  let vertex = 0;
  let at = 0;
  for (const p of parts) {
    positions.set(p.positions, vertex * 3);
    uvs.set(p.uvs, vertex * 2);
    for (let i = 0; i < p.indices.length; i++) indices[at + i] = p.indices[i] + vertex;
    at += p.indices.length;
    vertex += p.positions.length / 3;
  }
  const image = json.images?.[0];
  if (image?.bufferView === undefined || typeof image.mimeType !== "string") throw new Error("A mesh room embeds its picture.");
  return { positions, uvs, indices, image: { bytes: view(image.bufferView).slice(), mime: image.mimeType } };
}
