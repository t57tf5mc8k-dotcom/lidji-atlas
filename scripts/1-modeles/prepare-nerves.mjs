// Nerves layer: Z-Anatomy nerves (CC BY-SA 4.0) placed on the BodyParts3D body (CC BY 4.0).
// The Z-Anatomy skeleton has the BodyParts3D bone shapes (1 to 4 mm apart once superimposed) but another posture
// and scale: one transform for the whole body leaves 1 to 2 cm. So each reference bone gets its own similarity
// transform (centroids, then ICP on its surface), and every nerve point follows its nearest bones (inverse-square
// distance blend). The distance from each nerve to its nearest bone is measured before and after, as a check.
// Run after prepare-body.py: node --import ./register-three.mjs prepare-nerves.mjs
import { readFile, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import * as THREE from 'three';
import { FBXLoader } from './vendor/loaders/FBXLoader.js';

THREE.TextureLoader.prototype.load = function () { return new THREE.Texture(); };
const root = new URL('./', import.meta.url);
const read = path => readFile(new URL(path, root));
const LICENSE = 'https://creativecommons.org/licenses/by-sa/4.0/';
const SIDES = [['r', 'right', 'côté droit'], ['l', 'left', 'côté gauche']];

// Bones of both sources: BodyParts3D concept name → Z-Anatomy object name (r/l suffix: side).
const ORDINALS = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth'];
const capital = word => word[0].toUpperCase() + word.slice(1);
const PAIRED_BONES = ['femur:Femur', 'humerus:Humerus', 'tibia:Tibia', 'fibula:Fibula', 'radius:Radius', 'ulna:Ulna',
  'hip bone:Hip_bone', 'scapula:Scapula', 'clavicle:Clavicle', 'patella:Patella', 'parietal bone:Parietal_bone',
  'temporal bone:Temporal_bone', 'maxilla:Maxilla', 'nasal bone:Nasal_bone', ...ORDINALS.map(o => `${o} rib:${capital(o)}_rib`)];
const SINGLE_BONES = ['sacrum:Sacrum', 'mandible:Mandible', 'frontal bone:Frontal_bone', 'occipital bone:Occipital_bone',
  'sphenoid bone:Sphenoid_bone', 'atlas:Atlas_(C1)', 'axis:Axis_(C2)',
  ...[3, 4, 5, 6, 7].map(n => `${ORDINALS[n - 1]} cervical vertebra:Vertebra_C${n}`),
  ...ORDINALS.map((o, i) => `${o} thoracic vertebra:Vertebra_T${i + 1}`),
  ...ORDINALS.slice(0, 5).map((o, i) => `${o} lumbar vertebra:Vertebra_L${i + 1}`)];

// Nerves of the PASS/LSPS programmes (Z-Anatomy object name without side → TA2 French label, to review).
const NERVES = [
  ['Olfactory_nerve_(I)', 'Nerf olfactif (I)'], ['Optic_nerve_(II)', 'Nerf optique (II)'],
  ['Oculomotor_nerve_(III)', 'Nerf oculomoteur (III)'], ['Trochlear_nerve_(IV)', 'Nerf trochléaire (IV)'],
  ['Trigeminal_nerve_(V)', 'Nerf trijumeau (V)'], ['Abducens_nerve_(VI)', 'Nerf abducens (VI)'],
  ['Facial_nerve_(VII)', 'Nerf facial (VII)'], // Vestibulocochlear nerve (VIII) left out: it may derive from a non-commercial model.
  ['Glossopharyngeal_nerve_(IX)', 'Nerf glossopharyngien (IX)'], ['Vagus_nerve_(X)', 'Nerf vague (X)'],
  ['Accessory_nerve_(XI)', 'Nerf accessoire (XI)'], ['Hypoglossal_nerve_(XII)', 'Nerf hypoglosse (XII)'],
  ['Musculocutaneous_nerve', 'Nerf musculocutané'], ['Axillary_nerve', 'Nerf axillaire'],
  ['Radial_nerve', 'Nerf radial'], ['Median_nerve', 'Nerf médian'], ['Ulnar_nerve', 'Nerf ulnaire'],
  ['Intercostal_nerves', 'Nerfs intercostaux'], ['Sympathetic_trunk', 'Tronc sympathique'],
  ['Femoral_nerve', 'Nerf fémoral'], ['Obturator_nerve', 'Nerf obturateur'], ['Saphenous_nerve', 'Nerf saphène'],
  ['Sciatic_nerve', 'Nerf ischiatique'], ['Tibial_nerve', 'Nerf tibial'], ['Common_fibular_nerve', 'Nerf fibulaire commun'],
  ['Superficial_fibular_nerve', 'Nerf fibulaire superficiel'], ['Deep_fibular_nerve', 'Nerf fibulaire profond'],
  ['Pudendal_nerve', 'Nerf pudendal'],
];
// Grouped per side: every Z-Anatomy object of the brachial plexus (roots, trunks, divisions, cords).
const PLEXUS = { pattern: /^Roots_of_brachial_plexus|(?:trunk|cord)_of_brachial_plexus/i, label: 'Plexus brachial' };
const SINGLE_NERVES = [['Cauda_equina', 'Queue de cheval']];

function loadFbx(bytes) {
  const model = new FBXLoader().parse(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength), '');
  model.updateMatrixWorld(true);
  const meshes = new Map();
  // Objects ending in j or i are Z-Anatomy text labels (12 triangles): ignored.
  model.traverse(mesh => { if (mesh.isMesh && !meshes.has(mesh.name)) meshes.set(mesh.name, mesh); });
  return meshes;
}

function worldPositions(mesh) {
  const geometry = mesh.geometry.clone();
  geometry.applyMatrix4(mesh.matrixWorld);
  return geometry;
}

// Surface centroid (area-weighted): independent of how densely each source meshed the same bone.
function centroid(positions, index) {
  const sum = [0, 0, 0]; let area = 0;
  const count = index ? index.length : positions.length / 3;
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
  for (let t = 0; t < count; t += 3) {
    const [i, j, k] = index ? [index[t], index[t + 1], index[t + 2]] : [t, t + 1, t + 2];
    a.fromArray(positions, i * 3); b.fromArray(positions, j * 3); c.fromArray(positions, k * 3);
    const w = new THREE.Vector3().subVectors(b, a).cross(new THREE.Vector3().subVectors(c, a)).length() / 2;
    area += w;
    for (let d = 0; d < 3; d++) sum[d] += w * (a.getComponent(d) + b.getComponent(d) + c.getComponent(d)) / 3;
  }
  return sum.map(value => value / area);
}

// Minimal GLB reader for the BodyParts3D bones written by prepare-body.py (float positions, one mesh per node).
async function glbNodes(path) {
  const bytes = await read(path);
  const jsonLength = bytes.readUInt32LE(12);
  const json = JSON.parse(bytes.subarray(20, 20 + jsonLength).toString());
  const bin = bytes.subarray(28 + jsonLength);
  const nodes = new Map();
  if (json.extensionsUsed?.includes('KHR_mesh_quantization')) throw new Error('Bones already quantized: run prepare-body.py, then this script, then compress-models.mjs');
  for (const node of json.nodes) {
    const accessor = json.accessors[json.meshes[node.mesh].primitives[0].attributes.POSITION];
    const view = json.bufferViews[accessor.bufferView];
    const data = new Float32Array(bin.buffer.slice(bin.byteOffset + view.byteOffset, bin.byteOffset + view.byteOffset + accessor.count * 12));
    const indexAccessor = json.accessors[json.meshes[node.mesh].primitives[0].indices];
    const indexView = json.bufferViews[indexAccessor.bufferView];
    const index = new Uint32Array(bin.buffer.slice(bin.byteOffset + indexView.byteOffset, bin.byteOffset + indexView.byteOffset + indexAccessor.count * 4));
    nodes.set(node.name, { positions: data, index });
  }
  return nodes;
}

// Horn (1987): best rotation, uniform scale and translation mapping points a onto points b.
function similarity(a, b) {
  const ca = [0, 1, 2].map(k => a.reduce((s, p) => s + p[k], 0) / a.length);
  const cb = [0, 1, 2].map(k => b.reduce((s, p) => s + p[k], 0) / b.length);
  const A = a.map(p => p.map((v, k) => v - ca[k])), B = b.map(p => p.map((v, k) => v - cb[k]));
  const S = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
  A.forEach((p, i) => { for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++) S[r][c] += p[r] * B[i][c]; });
  const [[xx, xy, xz], [yx, yy, yz], [zx, zy, zz]] = S;
  const N = [[xx + yy + zz, yz - zy, zx - xz, xy - yx], [yz - zy, xx - yy - zz, xy + yx, zx + xz],
    [zx - xz, xy + yx, -xx + yy - zz, yz + zy], [xy - yx, zx + xz, yz + zy, -xx - yy + zz]];
  const [w, x, y, z] = largestEigenvector(N);
  const rotation = new THREE.Matrix4().makeRotationFromQuaternion(new THREE.Quaternion(x, y, z, w));
  const norm = points => points.reduce((s, p) => s + p[0] ** 2 + p[1] ** 2 + p[2] ** 2, 0);
  const scale = Math.sqrt(norm(B) / norm(A));
  const rotated = new THREE.Vector3(...ca).applyMatrix4(rotation).multiplyScalar(scale);
  const matrix = rotation.clone().premultiply(new THREE.Matrix4().makeScale(scale, scale, scale));
  matrix.setPosition(cb[0] - rotated.x, cb[1] - rotated.y, cb[2] - rotated.z);
  return { matrix, scale };
}

function largestEigenvector(M) {
  // Jacobi rotations on a symmetric 4×4 matrix.
  const a = M.map(row => [...row]), v = [0, 1, 2, 3].map(i => [0, 1, 2, 3].map(j => +(i === j)));
  for (let sweep = 0; sweep < 100; sweep++) {
    let off = 0;
    for (let p = 0; p < 4; p++) for (let q = p + 1; q < 4; q++) off += a[p][q] ** 2;
    if (off < 1e-18) break;
    for (let p = 0; p < 4; p++) for (let q = p + 1; q < 4; q++) {
      if (Math.abs(a[p][q]) < 1e-30) continue;
      const theta = (a[q][q] - a[p][p]) / (2 * a[p][q]);
      const t = Math.sign(theta || 1) / (Math.abs(theta) + Math.sqrt(theta * theta + 1));
      const c = 1 / Math.sqrt(t * t + 1), s = t * c;
      for (let k = 0; k < 4; k++) { const akp = a[k][p], akq = a[k][q]; a[k][p] = c * akp - s * akq; a[k][q] = s * akp + c * akq; }
      for (let k = 0; k < 4; k++) { const apk = a[p][k], aqk = a[q][k]; a[p][k] = c * apk - s * aqk; a[q][k] = s * apk + c * aqk; }
      for (let k = 0; k < 4; k++) { const vkp = v[k][p], vkq = v[k][q]; v[k][p] = c * vkp - s * vkq; v[k][q] = s * vkp + c * vkq; }
    }
  }
  const best = [0, 1, 2, 3].reduce((m, i) => a[i][i] > a[m][m] ? i : m, 0);
  return v.map(row => row[best]);
}

const catalog = JSON.parse(await read('models/body-catalog.json'));
const bpBones = await glbNodes('models/body-bones.glb');
const zBones = loadFbx(await read('source/z-anatomy/SkeletalSystem100.fbx'));
const zNerves = loadFbx(await read('source/z-anatomy/NervousSystem100.fbx'));

const byName = new Map(catalog.structures.map(item => [item.name, item]));
const toVectors = array => { const out = []; for (let i = 0; i < array.length; i += 3) out.push([array[i], array[i + 1], array[i + 2]]); return out; };
const sample = (points, count) => points.length <= count ? points : Array.from({ length: count }, (_, i) => points[Math.floor(i * points.length / count)]);
const bones = [];
const addBone = (bpName, zName) => {
  const bp = byName.get(bpName), z = zBones.get(zName);
  if (!bp || !z) throw new Error(`Missing reference bone: ${bpName} / ${zName}`);
  const zGeometry = worldPositions(z), bpGeometry = bpBones.get(bp.id);
  bones.push({ name: bpName, bpCentroid: centroid(bpGeometry.positions, bpGeometry.index), zCentroid: centroid(zGeometry.attributes.position.array, zGeometry.index?.array),
    bpPoints: toVectors(bpGeometry.positions), zPoints: toVectors(zGeometry.attributes.position.array) });
};
for (const entry of PAIRED_BONES) { const [bp, z] = entry.split(':'); for (const [s, side] of SIDES) addBone(`${side} ${bp}`, z + s); }
for (const entry of SINGLE_BONES) { const [bp, z] = entry.split(':'); addBone(bp, z); }

// Nearest-point search on a uniform grid (no dependency).
class Grid {
  constructor(points, cell, tags = null) {
    this.cell = cell; this.cells = new Map();
    points.forEach((p, i) => { const key = this.key(p); if (!this.cells.has(key)) this.cells.set(key, []); this.cells.get(key).push(i); });
    this.points = points; this.tags = tags;
  }
  key(p) { return p.map(v => Math.floor(v / this.cell)).join(','); }
  // Nearest point (or, with tags, nearest point of each of the `want` closest tags).
  query(p, want = 1, maxRing = 40) {
    const c = p.map(v => Math.floor(v / this.cell)); const best = new Map();
    for (let ring = 0; ring <= maxRing; ring++) {
      for (let x = -ring; x <= ring; x++) for (let y = -ring; y <= ring; y++) for (let z = -ring; z <= ring; z++) {
        if (Math.max(Math.abs(x), Math.abs(y), Math.abs(z)) !== ring) continue;
        for (const i of this.cells.get(`${c[0] + x},${c[1] + y},${c[2] + z}`) ?? []) {
          const q = this.points[i], d = Math.hypot(q[0] - p[0], q[1] - p[1], q[2] - p[2]), tag = this.tags ? this.tags[i] : 0;
          if (!best.has(tag) || d < best.get(tag).d) best.set(tag, { d, i, tag });
        }
      }
      const sorted = [...best.values()].sort((a, b) => a.d - b.d);
      if (sorted.length >= want && sorted[want - 1].d <= ring * this.cell) return sorted.slice(0, want);
    }
    return [...best.values()].sort((a, b) => a.d - b.d).slice(0, want);
  }
}

// 1. Whole body, from centroids: starting point of every bone.
const global = similarity(bones.map(b => b.zCentroid), bones.map(b => b.bpCentroid));
if (global.matrix.determinant() <= 0) throw new Error('Alignment would mirror the nerves');
const applyTo = (m, p) => new THREE.Vector3(...p).applyMatrix4(m).toArray();
const centroidResidual = m => bones.map(b => new THREE.Vector3(...applyTo(m, b.zCentroid)).distanceTo(new THREE.Vector3(...b.bpCentroid)));
const globalResiduals = centroidResidual(global.matrix);

// 2. Each bone: ICP (similarity) of its Z-Anatomy surface onto the BodyParts3D surface, from the global transform.
for (const bone of bones) {
  const target = sample(bone.bpPoints, 6000), grid = new Grid(target, 8);
  const source = sample(bone.zPoints, 1500);
  let matrix = global.matrix.clone(), rms = Infinity;
  for (let iteration = 0; iteration < 40; iteration++) {
    const moved = source.map(p => applyTo(matrix, p));
    const matches = moved.map(p => grid.query(p)[0]);
    const distances = matches.map((m, i) => Math.hypot(...target[m.i].map((v, k) => v - moved[i][k])));
    const next = Math.sqrt(distances.reduce((s, d) => s + d * d, 0) / distances.length);
    // Ignore the worst 10 % (ends of the bone that the other source cut differently).
    const limit = [...distances].sort((a, b) => a - b)[Math.floor(distances.length * .9)];
    const kept = source.map((p, i) => [p, target[matches[i].i], distances[i]]).filter(([, , d]) => d <= limit);
    matrix = similarity(kept.map(k => k[0]), kept.map(k => k[1])).matrix;
    if (Math.abs(rms - next) < 1e-3) { rms = next; break; }
    rms = next;
  }
  if (matrix.determinant() <= 0) throw new Error('Mirrored bone: ' + bone.name);
  const moved = source.map(p => applyTo(matrix, p)), distances = moved.map(p => grid.query(p)[0].d).sort((a, b) => a - b);
  bone.matrix = matrix;
  bone.surfaceMillimetres = { median: +distances[Math.floor(distances.length / 2)].toFixed(1), p95: +distances[Math.floor(distances.length * .95)].toFixed(1) };
}

// 3. Nerve points follow the three nearest bones (Z-Anatomy frame), weighted by inverse-square distance.
const zReference = [], zTags = [];
bones.forEach((bone, b) => sample(bone.zPoints, 3000).forEach(p => { zReference.push(p); zTags.push(b); }));
const zGrid = new Grid(zReference, 2, zTags);
const bpReference = [], bpTags = [];
bones.forEach((bone, b) => sample(bone.bpPoints, 3000).forEach(p => { bpReference.push(p); bpTags.push(b); }));
const bpGrid = new Grid(bpReference, 20, bpTags);
function warp(p) {
  const near = zGrid.query(p, 3);
  let total = 0; const out = [0, 0, 0];
  for (const { d, tag } of near) {
    const w = 1 / (d + .5) ** 2, q = applyTo(bones[tag].matrix, p);
    total += w; for (let k = 0; k < 3; k++) out[k] += w * q[k];
  }
  return { position: out.map(v => v / total), boneDistance: near[0].d * global.scale };
}

const residualReport = bones.map((b, i) => ({ bone: b.name, centroidMillimetresGlobal: +globalResiduals[i].toFixed(1),
  centroidMillimetresPerBone: +new THREE.Vector3(...applyTo(b.matrix, b.zCentroid)).distanceTo(new THREE.Vector3(...b.bpCentroid)).toFixed(1),
  surface: b.surfaceMillimetres }));
const rms = values => Math.sqrt(values.reduce((s, v) => s + v * v, 0) / values.length);
console.log(`Reference bones: ${bones.length}; whole-body centroid RMS ${rms(globalResiduals).toFixed(1)} mm; per-bone surface median ${
  rms(bones.map(b => b.surfaceMillimetres.median)).toFixed(1)} mm (worst p95 ${Math.max(...bones.map(b => b.surfaceMillimetres.p95))} mm)`);

// One indexed mesh per selectable structure, in the BodyParts3D frame (millimetres).
const selected = [];
for (const [name, label] of NERVES) for (const [s, side, french] of SIDES)
  selected.push({ id: `z-${name}-${side}`.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/-+$/, ''), name: `${name}${s}`, label: `${label} · ${french}`, objects: [name + s] });
for (const [s, side, french] of SIDES)
  selected.push({ id: `z-brachial-plexus-${side}`, name: `Brachial plexus ${side}`, label: `${PLEXUS.label} · ${french}`,
    objects: [...zNerves.keys()].filter(n => n.endsWith(s) && PLEXUS.pattern.test(n)).sort() });
for (const [name, label] of SINGLE_NERVES) selected.push({ id: `z-${name.toLowerCase().replace(/_/g, '-')}`, name, label, objects: [name] });

// Writes one Z-Anatomy layer file: every point warped into the BodyParts3D frame.
async function writeLayer({ key, file, layer, selected, meshes, generator }) {
const document = { asset: { version: '2.0', generator }, scene: 0, scenes: [{ nodes: [] }], nodes: [], meshes: [], buffers: [{}], bufferViews: [], accessors: [] };
const chunks = []; let length = 0, triangles = 0;
const push = (typed, target) => {
  const pad = (4 - (length % 4)) % 4; if (pad) { chunks.push(Buffer.alloc(pad)); length += pad; }
  const buffer = Buffer.from(typed.buffer, typed.byteOffset, typed.byteLength);
  document.bufferViews.push({ buffer: 0, byteOffset: length, byteLength: buffer.length, target });
  chunks.push(buffer); length += buffer.length; return document.bufferViews.length - 1;
};
const structures = [];
for (const item of selected) {
  if (!item.objects.length) throw new Error('Empty selection: ' + item.name);
  const positions = [], indices = [], unique = new Map(), clearance = [];
  for (const name of item.objects) {
    const mesh = meshes.get(name);
    if (!mesh) throw new Error('Missing Z-Anatomy object: ' + name);
    const geometry = worldPositions(mesh), p = geometry.attributes.position.array;
    const count = p.length / 3;
    const index = geometry.index ? geometry.index.array : Array.from({ length: count }, (_, i) => i);
    // FBX vertices are split per face: identical positions are merged (smaller file, same surface).
    const remap = new Array(count);
    for (let i = 0; i < count; i++) {
      const source = [p[i * 3], p[i * 3 + 1], p[i * 3 + 2]];
      if (!source.every(Number.isFinite)) throw new Error('Invalid vertex: ' + name);
      const key = source.map(v => v.toFixed(4)).join(',');
      if (!unique.has(key)) {
        const { position, boneDistance } = warp(source);
        unique.set(key, positions.length / 3); positions.push(...position);
        if (unique.size % 25 === 0) clearance.push([boneDistance, bpGrid.query(position)[0].d]);
      }
      remap[i] = unique.get(key);
    }
    for (const i of index) indices.push(remap[i]);
  }
  // Distance from the nerve to the nearest bone, before (Z-Anatomy, rescaled) and after placement.
  const shift = clearance.map(([before, after]) => Math.abs(before - after)).sort((a, b) => a - b);
  item.boneDistanceChange = shift.length ? { median: +shift[Math.floor(shift.length / 2)].toFixed(1), p95: +shift[Math.floor(shift.length * .95)].toFixed(1) } : null;
  const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < positions.length; i++) { min[i % 3] = Math.min(min[i % 3], positions[i]); max[i % 3] = Math.max(max[i % 3], positions[i]); }
  const p = push(new Float32Array(positions), 34962), ind = push(new Uint32Array(indices), 34963);
  document.accessors.push({ bufferView: p, componentType: 5126, count: positions.length / 3, type: 'VEC3', min, max });
  document.accessors.push({ bufferView: ind, componentType: 5125, count: indices.length, type: 'SCALAR' });
  document.meshes.push({ primitives: [{ attributes: { POSITION: document.accessors.length - 2 }, indices: document.accessors.length - 1 }] });
  document.scenes[0].nodes.push(document.nodes.length); document.nodes.push({ name: item.id, mesh: document.meshes.length - 1 });
  triangles += indices.length / 3;
  structures.push({ id: item.id, name: item.name, label: item.label, layer, ...(key !== layer ? { file: key } : {}), source: 'z-anatomy', zObjects: item.objects, boneDistanceChangeMillimetres: item.boneDistanceChange });
}
const bin = Buffer.concat(chunks); document.buffers[0].byteLength = bin.length;
let json = Buffer.from(JSON.stringify(document)); json = Buffer.concat([json, Buffer.alloc((4 - json.length % 4) % 4, 0x20)]);
const binPadded = Buffer.concat([bin, Buffer.alloc((4 - bin.length % 4) % 4)]);
const header = Buffer.alloc(12); header.writeUInt32LE(0x46546c67, 0); header.writeUInt32LE(2, 4); header.writeUInt32LE(28 + json.length + binPadded.length, 8);
const chunkHeader = (size, type) => { const b = Buffer.alloc(8); b.writeUInt32LE(size, 0); b.writeUInt32LE(type, 4); return b; };
const glb = Buffer.concat([header, chunkHeader(json.length, 0x4e4f534a), json, chunkHeader(binPadded.length, 0x004e4942), binPadded]);
await writeFile(new URL('models/' + file, root), glb);
catalog.structures = catalog.structures.filter(item => (item.file ?? item.layer) !== key).concat(structures);
catalog.layers[key] = { url: './models/' + file, ...(key !== layer ? { extends: layer } : {}), bytes: glb.length, triangles, structures: structures.length,
  sha256: createHash('sha256').update(glb).digest('hex'), source: `https://github.com/LluisV/Z-Anatomy/tree/${revision}`, license: LICENSE, alignment };
console.log(JSON.stringify({ layer: key, structures: structures.length, triangles, bytes: glb.length }));
}

const revision = JSON.parse(await read('source/z-anatomy/revision.json')).sha;
const alignment = { method: 'per-bone similarity (centroids then ICP, Horn 1987), points blended over their 3 nearest bones',
  bones: bones.length, wholeBodyScale: +global.scale.toFixed(5), residuals: residualReport };
await writeLayer({ key: 'nerves', file: 'body-nerves.glb', layer: 'nerves', selected, meshes: zNerves, generator: 'Lidji Z-Anatomy nerves converter' });
// Bones that BodyParts3D does not model, shown with the bones but kept in their own CC BY-SA file.
await writeLayer({ key: 'bonesZ', file: 'body-bones-z-anatomy.glb', layer: 'bones', meshes: zBones, generator: 'Lidji Z-Anatomy bones converter',
  selected: [{ id: 'z-coccyx', name: 'Coccyx', label: 'Coccyx', objects: ['Coccyx'] }] });
await writeFile(new URL('models/body-catalog.json', root), JSON.stringify(catalog, null, 2) + '\n');
