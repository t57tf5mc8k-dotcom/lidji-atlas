import * as THREE from 'three';
import { GLTFLoader } from './vendor/GLTFLoader.js';
import { OrbitControls } from './vendor/OrbitControls.js';
import { heartNames } from './heart-labels.js';
import { matchRank, searchWords } from './search.js';

const $ = id => document.getElementById(id);
const layerNames = { bones: 'Os', muscles: 'Muscles', organs: 'Organes', vessels: 'Vaisseaux', nerves: 'Nerfs' };
const layerColors = { bones: 0xe7dfc9, muscles: 0xb66662, organs: 0xba809b, vessels: 0xc0393b, nerves: 0xf0cf5a };
const veinColor = 0x3f67b5;
// Used by no layer, so that the chosen structure stands out on bones, muscles, vessels and nerves alike.
const selectionColor = 0x16d9bd;
// Loaded with the page; the other layers are loaded when they are switched on or a structure of theirs is chosen.
const initialLayers = ['bones', 'organs'];
const datasets = new Map();
let current, selected = null, solo = null, generation = 0, dimOthers = true;
const hidden = new Set();
// Shown around an isolated structure: 'nerves', 'arteries', 'veins'.
const added = new Set();
// Layers loaded only for an isolated structure: « Tout réafficher » does not switch them on.
const quietLayers = new Set();
const isVein = info => /\bvein\b/.test(info.name ?? '');
const visibleLayers = new Set(['bones', 'organs']);

async function start() {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  $('viewport').append(renderer.domElement);
  renderer.domElement.setAttribute('aria-label', 'Modèle anatomique. Les structures sont aussi accessibles dans la liste.');
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(38, 1, .001, 100);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.minDistance = .025;
  controls.maxDistance = 15;
  scene.add(new THREE.HemisphereLight(0xdceaff, 0x34374a, 2.5));
  const key = new THREE.DirectionalLight(0xffeee2, 3.2);
  key.position.set(3, 4, 5); scene.add(key);
  const rim = new THREE.DirectionalLight(0xa4d1ed, 2);
  rim.position.set(-4, 1, -3); scene.add(rim);
  // The chosen structure is drawn after the faded ones, which write no depth: nothing in front can hide it.
  const selectedMaterial = new THREE.MeshStandardMaterial({ color: selectionColor, emissive: selectionColor, emissiveIntensity: .28, roughness: .5, side: THREE.DoubleSide, transparent: true, forceSinglePass: true });
  // Widened by a constant number of screen pixels: a nerve seen from afar stays readable, a large muscle hardly changes.
  const viewportSize = { value: new THREE.Vector2(1, 1) };
  const widen = (material, pixels) => { material.onBeforeCompile = shader => {
    shader.uniforms.viewportSize = viewportSize;
    shader.vertexShader = 'uniform vec2 viewportSize;\n' + shader.vertexShader.replace('#include <project_vertex>', `#include <project_vertex>
      vec2 outward = (projectionMatrix * vec4(normalMatrix * objectNormal, 0.0)).xy;
      gl_Position.xy += outward / max(length(outward), 1e-6) * ${pixels.toFixed(1)} / viewportSize * gl_Position.w;`);
  }; material.customProgramCacheKey = () => `widened-${pixels}`; return material; };
  widen(selectedMaterial, 3);
  // Nerves added around an isolated structure: thin, and often inside or behind it.
  const addedNerveMaterial = widen(new THREE.MeshStandardMaterial({ color: layerColors.nerves, emissive: layerColors.nerves, emissiveIntensity: .35, roughness: .6, side: THREE.DoubleSide }), 3);
  const fadedMaterial = new THREE.MeshStandardMaterial({ color: 0xb9c6d6, roughness: 1, transparent: true, opacity: .1, depthWrite: false });
  const anchor = new THREE.Vector3();
  const render = () => { renderer.render(scene, camera); placeTag(); };
  function placeTag() {
    const tag = $('tag'); tag.hidden = !selected;
    if (!selected) return;
    const point = selected.localToWorld(anchor.copy(selected.geometry.boundingBox.getCenter(anchor))).project(camera);
    const { clientWidth: width, clientHeight: height } = renderer.domElement;
    tag.hidden = point.z > 1 || Math.abs(point.x) > 1 || Math.abs(point.y) > 1;
    // The name sits beside the structure, on the side that has room.
    const x = (point.x + 1) / 2 * width, left = x > width / 2;
    tag.classList.toggle('left', left);
    $('tag-name').style.maxWidth = `${Math.min(190, (left ? x : width - x) - 46)}px`;
    tag.style.left = `${x}px`; tag.style.top = `${(1 - point.y) / 2 * height}px`;
  }
  controls.addEventListener('change', render);
  const resize = () => {
    const { width, height } = $('viewport').getBoundingClientRect();
    renderer.setSize(width, height); viewportSize.value.set(Math.max(width, 1), Math.max(height, 1));
    camera.aspect = width / Math.max(height, 1);
    camera.updateProjectionMatrix(); render();
  };
  new ResizeObserver(resize).observe($('viewport'));
  renderer.domElement.addEventListener('webglcontextlost', event => {
    event.preventDefault(); $('status').hidden = false;
    $('status').textContent = 'Affichage 3D interrompu. Recharge la page pour réessayer.';
  });
  function fit(box, initial = false, margin = 1.2) {
    if (box.isEmpty()) return;
    const target = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const angle = THREE.MathUtils.degToRad(camera.fov / 2);
    const distance = Math.max(size.y / 2 / Math.tan(angle), size.x / 2 / (Math.tan(angle) * camera.aspect)) * margin + size.z / 2;
    const direction = initial ? new THREE.Vector3(0, 0, 1) : camera.position.clone().sub(controls.target).normalize();
    if (!direction.lengthSq()) direction.set(0, 0, 1);
    controls.target.copy(target);
    camera.position.copy(target).addScaledVector(direction, Math.max(distance, .05));
    controls.update(); render();
  }
  /** Catalog entries linked to the isolated structure: its nerves (FMA) and the vessels that touch it. */
  function related() {
    const byId = new Map((current?.catalog?.structures ?? []).map(info => [info.id, info])), info = byId.get(solo);
    const entriesOf = ids => (ids ?? []).map(id => byId.get(id)).filter(Boolean), vessels = entriesOf(info?.vessels);
    return { info, nerves: entriesOf(info?.nerves), arteries: vessels.filter(item => !isVein(item)), veins: vessels.filter(isVein) };
  }
  function updateRelations() {
    const links = related(), notes = [];
    $('relations').hidden = !links.info || !['nerves', 'arteries', 'veins'].some(kind => links[kind].length) && !links.info.nervesIncomplete;
    for (const kind of ['nerves', 'arteries', 'veins']) { $('add-' + kind).disabled = !links[kind].length; $('add-' + kind).setAttribute('aria-pressed', String(added.has(kind))); }
    const names = items => [...new Set(items.map(item => item.label.split(' · ')[0]))].join(', ');
    if (added.has('nerves')) notes.push(`Innervation (source FMA) : ${names(links.nerves)}.`);
    if (links.info?.nervesIncomplete) notes.push(links.nerves.length ? 'Une partie de son innervation n’est pas dessinée dans l’atlas.' : 'Son nerf n’est pas relié dans l’atlas.');
    if (added.has('arteries') || added.has('veins')) notes.push(`Au contact, sans dire qu’ils la nourrissent : ${names([...(added.has('arteries') ? links.arteries : []), ...(added.has('veins') ? links.veins : [])])}.`);
    $('relation-note').textContent = $('relations').hidden ? '' : notes.join(' '); $('relation-note').hidden = !$('relation-note').textContent;
    return new Set([...added].flatMap(kind => links[kind].map(item => item.id)));
  }
  function updateVisibility() {
    const companions = updateRelations();
    for (const mesh of current?.meshes ?? []) {
      mesh.visible = !hidden.has(mesh.name) && (solo ? mesh.name === solo || companions.has(mesh.name) : visibleLayers.has(mesh.userData.layer));
    }
    if (selected && !selected.visible) selected = null;
    // Nerves and vessels behind the isolated structure are seen through it.
    const seeThrough = solo && companions.size > 0 && selected?.name === solo;
    selectedMaterial.opacity = seeThrough ? .32 : 1; selectedMaterial.depthWrite = !seeThrough;
    for (const mesh of current?.meshes ?? []) {
      const faded = selected && dimOthers && !solo;
      mesh.material = mesh === selected ? selectedMaterial : faded ? fadedMaterial : companions.has(mesh.name) && mesh.userData.layer === 'nerves' ? addedNerveMaterial : mesh.userData.material;
      mesh.renderOrder = mesh === selected ? 1 : 0;
    }
    if (selected && !selected.geometry.boundingBox) selected.geometry.computeBoundingBox();
    $('tag-name').textContent = selected?.userData.label ?? '';
    for (const input of $('layers').querySelectorAll('input')) input.checked = visibleLayers.has(input.value);
    $('selected-name').textContent = selected?.userData.label ?? 'Chaque structure a sa place.';
    $('selected-hint').textContent = selected ? `${layerNames[selected.userData.layer]} · ${solo ? '« Tout réafficher » pour revenir' : 'touche le fond pour revenir'} à la vue complète.` : 'Choisis une structure dans la liste ou directement sur le modèle.';
    $('selection').classList.toggle('empty', !selected); $('selection').classList.toggle('solo', Boolean(solo));
    $('selection-state').textContent = solo ? 'STRUCTURE ISOLÉE · TOUT RÉAFFICHER POUR REVENIR' : 'À TOI D’EXPLORER';
    for (const id of ['isolate', 'hide', 'focus']) $(id).disabled = !selected;
    $('isolate').disabled ||= selected?.name === solo;
    // A name on two lines makes the card taller and the view shorter.
    resize();
  }
  const searchIndex = new Map();
  function indexOf({ label, sourceName, layer }) {
    const key = label + sourceName;
    if (!searchIndex.has(key)) searchIndex.set(key, searchWords(label, sourceName, layerNames[layer]));
    return searchIndex.get(key);
  }
  function list() {
    const container = $('structures'), scroll = container.scrollTop; container.replaceChildren();
    const meshes = entries();
    // Complete names first: « sciatique » gives the ischiatic nerve before its branches.
    const ranks = new Map(meshes.map(mesh => [mesh, matchRank($('search').value, indexOf(mesh.userData))]));
    const matches = meshes.filter(mesh => ranks.get(mesh)).sort((a, b) => ranks.get(b) - ranks.get(a));
    $('count').textContent = `${matches.length} / ${meshes.length}`;
    for (const mesh of matches) {
      const button = document.createElement('button'); button.className = 'structure';
      button.setAttribute('aria-pressed', String(mesh === selected));
      const label = document.createElement('span'); label.className = 'structure-name'; label.textContent = mesh.userData.label; button.append(label);
      const badge = document.createElement('span'); badge.textContent = mesh.isMesh && !mesh.visible ? 'masqué' : layerNames[mesh.userData.layer]; button.append(badge);
      button.onclick = async () => {
        const layer = mesh.userData.layer; let target = mesh; togglePanel(false);
        if (!target.isMesh) { await showLayer(layer); target = current?.meshes.find(item => item.name === mesh.name); if (!target) return; }
        visibleLayers.add(layer); quietLayers.delete(layer); hidden.delete(target.name); solo = null; selected = target; refresh();
        const box = new THREE.Box3().setFromObject(target);
        // Small structures keep enough of their surroundings to be located (about 20 cm of the body).
        fit(box.union(new THREE.Box3().setFromCenterAndSize(box.getCenter(new THREE.Vector3()), new THREE.Vector3(.35, .35, 0))), false, 1.8);
      };
      container.append(button);
    }
    container.scrollTop = scroll;
    const chosen = container.querySelector('[aria-pressed=true]');
    if (chosen) {
      const row = chosen.getBoundingClientRect(), frame = container.getBoundingClientRect();
      if (row.top < frame.top || row.bottom > frame.bottom) container.scrollTop += row.top - frame.top - (frame.height - row.height) / 2;
    }
    if (!matches.length) container.textContent = meshes.length ? 'Aucun résultat. Cette structure n’est peut-être pas encore dans l’atlas.' : 'Chargement des structures…';
  }
  // Loaded meshes, plus the catalog entries of layers not loaded yet (so that search covers the whole selection).
  function entries() {
    const meshes = current?.meshes ?? [];
    if (current?.kind !== 'body') return meshes;
    const waiting = current.catalog.structures.filter(info => !current.loaded.has(info.layer))
      .map(info => ({ name: info.id, isMesh: false, userData: { label: info.label, sourceName: info.name, layer: info.layer } }));
    return [...meshes, ...waiting].sort((a, b) => a.userData.label.localeCompare(b.userData.label, 'fr'));
  }
  function refresh() { updateVisibility(); list(); }
  const layerCount = (data, layer) => data.catalog.structures.filter(info => info.layer === layer).length;
  async function showLayer(layer, reveal = true) {
    const data = current; if (!data || data.kind !== 'body') return;
    if (reveal) { visibleLayers.add(layer); quietLayers.delete(layer); } else if (!data.loaded.has(layer)) quietLayers.add(layer);
    if (!data.loaded.has(layer)) {
      const ticket = generation; $(layer + '-state').textContent = 'Chargement…'; $('status').hidden = false;
      $('status').textContent = `Chargement : ${layerNames[layer].toLowerCase()}…`; $('retry').hidden = true;
      try { await loadLayer(data, layer); }
      catch (error) {
        console.error('Chargement anatomie :', error); visibleLayers.delete(layer);
        if (ticket === generation) { $(layer + '-state').textContent = 'Échec'; $('status').textContent = 'Chargement incomplet. Les structures déjà chargées restent disponibles.'; }
        refresh(); return;
      }
      if (ticket !== generation) return;
      $(layer + '-state').textContent = `${layerCount(data, layer)}`; $('status').hidden = true;
    }
    refresh();
  }
  function configureMeshes(model, metadata, layer) {
    const meshes = [];
    model.traverse(mesh => {
      if (!mesh.isMesh) return;
      const info = metadata.get(mesh.name);
      // « mesh » in the catalog: the file holds this structure under another identifier.
      if (!info) throw new Error('Structure sans libellé : ' + mesh.name);
      mesh.name = info.id ?? mesh.name;
      mesh.userData = { label: info.label, sourceName: info.name ?? mesh.name, layer };
      if (!mesh.geometry.attributes.normal) mesh.geometry.computeVertexNormals();
      const previous = Array.isArray(mesh.material) ? mesh.material : [mesh.material]; previous.forEach(material => material.dispose());
      const color = layer === 'vessels' && isVein(info) ? veinColor : layerColors[layer];
      mesh.material = new THREE.MeshStandardMaterial({ color, roughness: .72, side: THREE.DoubleSide });
      mesh.userData.material = mesh.material;
      meshes.push(mesh);
    });
    return meshes;
  }
  async function getDataset(kind) {
    if (datasets.has(kind)) return datasets.get(kind);
    const data = { kind, root: new THREE.Group(), meshes: [], loaded: new Set(), pending: new Map(), box: new THREE.Box3() };
    if (kind === 'body') {
      const response = await fetch('./models/body-catalog.json');
      if (!response.ok) throw new Error('Catalogue indisponible');
      data.catalog = await response.json();
      const [min, max] = data.catalog.bounds;
      const rawBox = new THREE.Box3(new THREE.Vector3(...min), new THREE.Vector3(...max));
      const scale = 3 / (max[2] - min[2]);
      data.root.rotation.x = -Math.PI / 2;
      data.root.scale.setScalar(scale); data.root.updateMatrix();
      data.root.position.copy(rawBox.getCenter(new THREE.Vector3()).applyMatrix4(data.root.matrix).negate());
      data.root.updateMatrix(); data.box.copy(rawBox).applyMatrix4(data.root.matrix);
    }
    data.root.visible = false; scene.add(data.root); datasets.set(kind, data);
    return data;
  }
  async function loadLayer(data, layer) {
    if (data.loaded.has(layer)) return;
    if (data.pending.has(layer)) return data.pending.get(layer);
    const task = (async () => {
      // A layer may span several files: the extra ones (« extends ») hold structures under another licence.
      const urls = data.kind === 'body'
        ? [data.catalog.layers[layer].url, ...Object.values(data.catalog.layers).filter(item => item.extends === layer).map(item => item.url)]
        : ['./models/heart-female-v1.3.glb'];
      const models = await Promise.all(urls.map(url => new GLTFLoader().loadAsync(url).then(result => result.scene)));
      const metadata = data.kind === 'body' ? new Map(data.catalog.structures.map(info => [info.mesh ?? info.id, info])) : new Map(Object.entries(heartNames).map(([id, label]) => [id, { label }]));
      for (const model of models) { data.meshes.push(...configureMeshes(model, metadata, layer)); data.root.add(model); }
      const model = models[0]; data.loaded.add(layer);
      data.meshes.sort((a, b) => a.userData.label.localeCompare(b.userData.label, 'fr'));
      if (data.kind === 'heart') {
        const box = new THREE.Box3().setFromObject(model);
        const scale = 2 / Math.max(...box.getSize(new THREE.Vector3()).toArray());
        data.root.scale.setScalar(scale); data.root.position.copy(box.getCenter(new THREE.Vector3()).multiplyScalar(-scale));
        data.root.updateMatrixWorld(true); data.box.setFromObject(data.root);
      }
    })();
    data.pending.set(layer, task);
    try { await task; } finally { data.pending.delete(layer); }
  }
  async function switchDataset() {
    const ticket = ++generation; const kind = $('dataset').value;
    selected = null; solo = null; hidden.clear(); added.clear(); visibleLayers.clear();
    visibleLayers.add('organs'); if (kind === 'body') visibleLayers.add('bones');
    for (const data of datasets.values()) data.root.visible = false;
    current = null; $('search').value = ''; $('layers').hidden = kind !== 'body';
    $('search').placeholder = kind === 'body' ? 'Fémur, poumon, deltoïde…' : 'Ventricule, valve, atrium…';
    $('coverage').textContent = kind === 'body' ? 'Sélection de structures du corps, non exhaustive. Muscles, vaisseaux et nerfs se chargent quand on les active.' : 'Cœur féminin HRA · 14 structures. Ce modèle reste distinct du corps masculin.';
    $('status').hidden = false; $('status').textContent = 'Chargement des structures…'; $('retry').hidden = true;
    for (const input of $('layers').querySelectorAll('input')) { input.disabled = true; $(input.value + '-state').textContent = 'En attente'; }
    refresh();
    try {
      const data = await getDataset(kind);
      if (ticket !== generation) return;
      current = data; data.root.visible = true;
      const layers = kind === 'body' ? initialLayers : ['organs'];
      if (kind === 'body') for (const input of $('layers').querySelectorAll('input')) {
        input.disabled = false;
        if (!data.loaded.has(input.value)) $(input.value + '-state').textContent = `${layerCount(data, input.value)} · à charger`;
      }
      let fitted = false;
      for (const layer of layers) {
        $('status').textContent = `Chargement : ${kind === 'body' ? layerNames[layer].toLowerCase() : 'cœur'}…`;
        await loadLayer(data, layer);
        if (ticket !== generation) return;
        if (kind === 'body') {
          $('layers').querySelector(`input[value="${layer}"]`).disabled = false;
          $(layer + '-state').textContent = `${layerCount(data, layer)}`;
        }
        refresh(); if (!fitted) { fit(data.box, true); fitted = true; }
      }
      $('status').hidden = true;
    } catch (error) {
      if (ticket !== generation) return;
      console.error('Chargement anatomie :', error);
      $('status').hidden = false; $('status').textContent = 'Chargement incomplet. Les structures déjà chargées restent disponibles.'; $('retry').hidden = false;
    }
  }
  // On a phone the model comes first; the search and the layers open over it.
  function togglePanel(open) {
    if (document.body.classList.contains('panel-open') === open) return;
    document.body.classList.toggle('panel-open', open); $('open-panel').setAttribute('aria-expanded', String(open));
    $(open ? 'close-panel' : 'open-panel').focus();
  }
  $('open-panel').onclick = () => togglePanel(true); $('close-panel').onclick = () => togglePanel(false);
  document.addEventListener('keydown', event => { if (event.key === 'Escape') togglePanel(false); });
  $('dataset').onchange = switchDataset; $('retry').onclick = switchDataset; $('search').oninput = list;
  for (const input of $('layers').querySelectorAll('input')) input.onchange = () => {
    solo = null;
    if (input.checked) showLayer(input.value); else { visibleLayers.delete(input.value); refresh(); }
  };
  for (const [kind, layer] of [['nerves', 'nerves'], ['arteries', 'vessels'], ['veins', 'vessels']]) $('add-' + kind).onclick = async () => {
    const structure = solo; if (added.has(kind)) { added.delete(kind); refresh(); return; }
    await showLayer(layer, false);
    if (solo !== structure || !current?.loaded.has(layer)) return;
    added.add(kind); for (const item of related()[kind]) hidden.delete(item.id);
    refresh(); fit(new THREE.Box3().setFromObject(current.meshes.find(mesh => mesh.name === solo)), false, 1.8);
  };
  $('isolate').onclick = () => { if (selected) { added.clear(); solo = selected.name; refresh(); fit(new THREE.Box3().setFromObject(selected)); } };
  // Hiding a nerve or a vessel added around an isolated structure keeps the isolation.
  $('hide').onclick = () => { if (selected) { hidden.add(selected.name); if (selected.name === solo) solo = null; selected = solo && current.meshes.find(mesh => mesh.name === solo); refresh(); } };
  $('dim').onchange = () => { dimOthers = $('dim').checked; refresh(); };
  $('focus').onclick = () => { if (selected) fit(new THREE.Box3().setFromObject(selected)); };
  $('reset').onclick = () => {
    if (!current) return;
    hidden.clear(); added.clear(); solo = null; selected = null; $('search').value = '';
    for (const layer of current.loaded) if (!quietLayers.has(layer)) visibleLayers.add(layer);
    refresh(); fit(current.box, true);
  };
  $('center').onclick = () => { if (current) fit(selected ? new THREE.Box3().setFromObject(selected) : current.box); };
  $('turn').onclick = () => { camera.position.sub(controls.target).applyAxisAngle(new THREE.Vector3(0, 1, 0), Math.PI / 2).add(controls.target); controls.update(); render(); };
  function zoom(factor) {
    const offset = camera.position.clone().sub(controls.target);
    offset.setLength(THREE.MathUtils.clamp(offset.length() * factor, controls.minDistance, controls.maxDistance));
    camera.position.copy(controls.target).add(offset); controls.update(); render();
  }
  $('zoom-in').onclick = () => zoom(.8); $('zoom-out').onclick = () => zoom(1.25);
  const raycaster = new THREE.Raycaster(); let pointerStart = null; const pointers = new Set();
  renderer.domElement.addEventListener('pointerdown', event => { pointers.add(event.pointerId); pointerStart = pointers.size === 1 ? { x: event.clientX, y: event.clientY } : null; });
  renderer.domElement.addEventListener('pointercancel', event => { pointers.delete(event.pointerId); pointerStart = null; });
  renderer.domElement.addEventListener('pointerup', event => {
    pointers.delete(event.pointerId); const start = pointerStart; pointerStart = null;
    if (!start || pointers.size || Math.hypot(event.clientX - start.x, event.clientY - start.y) > 5) return;
    const rect = renderer.domElement.getBoundingClientRect();
    raycaster.setFromCamera(new THREE.Vector2((event.clientX - rect.left) / rect.width * 2 - 1, -(event.clientY - rect.top) / rect.height * 2 + 1), camera);
    const hit = raycaster.intersectObjects((current?.meshes ?? []).filter(mesh => mesh.visible), false)[0];
    if (hit) selected = hit.object; else if (!solo) selected = null;
    refresh();
  });
  camera.position.set(0, 0, 5); resize(); await switchDataset();
}
start().catch(error => { console.error('Prototype anatomie :', error); $('status').hidden = false; $('status').textContent = 'La vue 3D est indisponible. Vérifie que ton navigateur autorise WebGL.'; });
