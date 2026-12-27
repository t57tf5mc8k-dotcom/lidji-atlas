import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';

const catalog = JSON.parse(await readFile(new URL('../atlas/models/body-catalog.json', import.meta.url)));
assert.equal(new Set(catalog.structures.map(item => item.id)).size, catalog.structures.length, 'Duplicate structure IDs');
const sources = catalog.structures.flatMap(item => item.files ?? []);
assert.equal(new Set(sources).size, sources.length, 'Source mesh included in multiple structures');
const zObjects = catalog.structures.flatMap(item => item.zObjects ?? []);
assert.equal(new Set(zObjects).size, zObjects.length, 'Z-Anatomy object included in multiple structures');
for (const item of catalog.structures) {
  assert.ok(item.label?.trim(), 'Missing French label: ' + item.id);
  assert.ok(item.source?.includes('z-anatomy') ? item.zObjects?.length : item.files?.length, 'Structure without source: ' + item.id);
}
assert.ok(!/vestibulo-?cochl/i.test(JSON.stringify(catalog)), 'Nerve VIII must stay out: its origin is not established');
const COMPONENT = { 5122: ['readInt16LE', 2], 5123: ['readUInt16LE', 2], 5125: ['readUInt32LE', 4], 5126: ['readFloatLE', 4] };
for (const [layer, metadata] of Object.entries(catalog.layers)) {
  const buffer = await readFile(new URL('../atlas/' + metadata.url, import.meta.url));
  assert.equal(buffer.length, metadata.bytes);
  assert.equal(buffer.readUInt32LE(0), 0x46546c67);
  assert.equal(buffer.readUInt32LE(4), 2);
  assert.equal(buffer.readUInt32LE(8), buffer.length);
  assert.equal(createHash('sha256').update(buffer).digest('hex'), metadata.sha256);
  const expected = catalog.structures.filter(item => (item.file ?? item.layer) === layer);
  // Z-Anatomy adaptations stay CC BY-SA, in files of their own (never mixed into a BodyParts3D file).
  const fromZ = expected.filter(item => item.source?.includes('z-anatomy')).length;
  assert.ok(fromZ === 0 || fromZ === expected.length, 'Sources mixed in one file: ' + layer);
  if (fromZ) assert.match(metadata.license ?? '', /by-sa\/4\.0/, 'Z-Anatomy layer without its CC BY-SA licence: ' + layer);
  if (metadata.extends) assert.ok(catalog.layers[metadata.extends], 'Unknown parent layer: ' + layer);
  const jsonLength = buffer.readUInt32LE(12);
  const document = JSON.parse(buffer.subarray(20, 20 + jsonLength));
  const binaryStart = 28 + jsonLength;
  assert.deepEqual(document.nodes.map(node => node.name), expected.map(item => item.id));
  const quantized = document.extensionsRequired?.includes('KHR_mesh_quantization');
  let triangles = 0;
  for (const node of document.nodes) {
    const primitive = document.meshes[node.mesh].primitives[0];
    const positions = document.accessors[primitive.attributes.POSITION];
    const indices = document.accessors[primitive.indices];
    const pv = document.bufferViews[positions.bufferView];
    const iv = document.bufferViews[indices.bufferView];
    assert.equal(indices.count % 3, 0);
    if (quantized) {
      assert.equal(positions.componentType, 5122); assert.equal(positions.normalized, true);
      assert.ok(node.scale.every(value => value > 0 && value === node.scale[0]), 'Quantization scale must be uniform');
    } else assert.equal(positions.componentType, 5126);
    const [readIndex, indexSize] = COMPONENT[indices.componentType];
    for (let i = 0; i < indices.count; i++) assert.ok(buffer[readIndex](binaryStart + iv.byteOffset + i * indexSize) < positions.count);
    const [readPosition, size] = COMPONENT[positions.componentType], stride = pv.byteStride ?? size * 3;
    for (let v = 0; v < positions.count; v++) for (let k = 0; k < 3; k++) assert.ok(Number.isFinite(buffer[readPosition](binaryStart + pv.byteOffset + v * stride + k * size)));
    triangles += indices.count / 3;
  }
  assert.equal(triangles, metadata.triangles);
  assert.equal(document.nodes.length, metadata.structures);
  console.log(`${layer}: ${metadata.structures} structures, ${triangles} triangles, ${(metadata.bytes / 1e6).toFixed(1)} Mo${quantized ? ' quantifiés' : ''}, intégrité valide`);
}
console.log(`${catalog.structures.length} structures, ${sources.length} maillages BodyParts3D et ${zObjects.length} objets Z-Anatomy distincts.`);
