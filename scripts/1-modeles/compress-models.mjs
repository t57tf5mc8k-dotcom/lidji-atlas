// Last preparation step: stores every layer of models/body-catalog.json with quantized geometry (glTF
// KHR_mesh_quantization, read natively by three.js GLTFLoader). Positions become 16-bit integers on each mesh's own
// box (step ≤ 0.03 mm on a 1.6 m structure) and indices 16-bit when a mesh has fewer than 65 536 vertices.
// Run after prepare-body.py and prepare-nerves.mjs: node prototypes/anatomy/compress-models.mjs
import { readFile, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { gzipSync } from 'node:zlib';

const root = new URL('./', import.meta.url);
const EXTENSION = 'KHR_mesh_quantization';

function parseGlb(bytes) {
  const jsonLength = bytes.readUInt32LE(12);
  return { json: JSON.parse(bytes.subarray(20, 20 + jsonLength).toString()), bin: bytes.subarray(28 + jsonLength) };
}

function writeGlb(json, chunks) {
  const bin = Buffer.concat(chunks);
  json.buffers = [{ byteLength: bin.length }];
  let text = Buffer.from(JSON.stringify(json));
  text = Buffer.concat([text, Buffer.alloc((4 - text.length % 4) % 4, 0x20)]);
  const header = Buffer.alloc(12);
  header.writeUInt32LE(0x46546c67, 0); header.writeUInt32LE(2, 4); header.writeUInt32LE(28 + text.length + bin.length, 8);
  const chunkHeader = (size, type) => { const b = Buffer.alloc(8); b.writeUInt32LE(size, 0); b.writeUInt32LE(type, 4); return b; };
  return Buffer.concat([header, chunkHeader(text.length, 0x4e4f534a), text, chunkHeader(bin.length, 0x004e4942), bin]);
}

function quantize(bytes) {
  const { json, bin } = parseGlb(bytes);
  if (json.extensionsUsed?.includes(EXTENSION)) return null;
  const out = { asset: { ...json.asset, generator: json.asset.generator + ' + Lidji quantization' }, extensionsUsed: [EXTENSION], extensionsRequired: [EXTENSION],
    scene: 0, scenes: [{ nodes: [] }], nodes: [], meshes: [], bufferViews: [], accessors: [] };
  const chunks = []; let length = 0; let worst = 0;
  const push = (buffer, target, byteStride) => {
    const pad = (4 - length % 4) % 4; if (pad) { chunks.push(Buffer.alloc(pad)); length += pad; }
    out.bufferViews.push({ buffer: 0, byteOffset: length, byteLength: buffer.length, target, ...(byteStride ? { byteStride } : {}) });
    chunks.push(buffer); length += buffer.length; return out.bufferViews.length - 1;
  };
  for (const node of json.nodes) {
    if (node.matrix || node.translation || node.rotation || node.scale) throw new Error('Unexpected node transform: ' + node.name);
    const primitive = json.meshes[node.mesh].primitives[0];
    const positionAccessor = json.accessors[primitive.attributes.POSITION], indexAccessor = json.accessors[primitive.indices];
    if (positionAccessor.componentType !== 5126 || indexAccessor.componentType !== 5125) throw new Error('Unexpected source format: ' + node.name);
    const view = json.bufferViews[positionAccessor.bufferView], indexView = json.bufferViews[indexAccessor.bufferView];
    const positions = new Float32Array(bin.buffer.slice(bin.byteOffset + view.byteOffset, bin.byteOffset + view.byteOffset + positionAccessor.count * 12));
    const indices = new Uint32Array(bin.buffer.slice(bin.byteOffset + indexView.byteOffset, bin.byteOffset + indexView.byteOffset + indexAccessor.count * 4));
    const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < positions.length; i++) { min[i % 3] = Math.min(min[i % 3], positions[i]); max[i % 3] = Math.max(max[i % 3], positions[i]); }
    // One scale for the three axes keeps the shape (and the normals computed by the viewer) undistorted.
    const center = min.map((v, k) => (v + max[k]) / 2), half = Math.max(...max.map((v, k) => (v - min[k]) / 2), 1e-6);
    const packed = Buffer.alloc(positionAccessor.count * 8); const qMin = [32767, 32767, 32767], qMax = [-32767, -32767, -32767];
    for (let v = 0; v < positionAccessor.count; v++) for (let k = 0; k < 3; k++) {
      const q = Math.round((positions[v * 3 + k] - center[k]) / half * 32767);
      packed.writeInt16LE(q, v * 8 + k * 2); qMin[k] = Math.min(qMin[k], q); qMax[k] = Math.max(qMax[k], q);
      worst = Math.max(worst, Math.abs(q / 32767 * half + center[k] - positions[v * 3 + k]));
    }
    const small = positionAccessor.count < 65536;
    const indexBuffer = small ? Buffer.from(Uint16Array.from(indices).buffer) : Buffer.from(indices.buffer);
    const p = push(packed, 34962, 8), i = push(indexBuffer, 34963);
    out.accessors.push({ bufferView: p, componentType: 5122, normalized: true, count: positionAccessor.count, type: 'VEC3',
      min: qMin, max: qMax }); // glTF: integer bounds for a normalized accessor
    out.accessors.push({ bufferView: i, componentType: small ? 5123 : 5125, count: indices.length, type: 'SCALAR' });
    out.meshes.push({ primitives: [{ attributes: { POSITION: out.accessors.length - 2 }, indices: out.accessors.length - 1 }] });
    out.scenes[0].nodes.push(out.nodes.length);
    out.nodes.push({ name: node.name, mesh: out.meshes.length - 1, translation: center, scale: [half, half, half] });
  }
  return { glb: writeGlb(out, [...chunks, Buffer.alloc((4 - length % 4) % 4)]), worst };
}

const catalog = JSON.parse(await readFile(new URL('models/body-catalog.json', root)));
for (const [layer, metadata] of Object.entries(catalog.layers)) {
  const url = new URL(metadata.url, root);
  const result = quantize(await readFile(url));
  if (!result) { console.log(`${layer}: already quantized`); continue; }
  await writeFile(url, result.glb);
  Object.assign(metadata, { bytes: result.glb.length, sha256: createHash('sha256').update(result.glb).digest('hex'),
    gzipBytes: gzipSync(result.glb, { level: 9 }).length, quantization: { positions: 'int16 per mesh', maxErrorMillimetres: +result.worst.toFixed(4) } });
  console.log(`${layer}: ${metadata.bytes} bytes (${metadata.gzipBytes} gzip), max error ${result.worst.toFixed(4)} mm`);
}
await writeFile(new URL('models/body-catalog.json', root), JSON.stringify(catalog, null, 2) + '\n');
