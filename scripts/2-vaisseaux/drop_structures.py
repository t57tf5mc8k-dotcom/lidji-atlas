"""Removes structures from a GLB layer and from the catalog: drop_structures.py <models folder> <layer> <text of the id>
The geometry itself leaves the file. Every other mesh is copied unchanged."""
import gzip, hashlib, json, pathlib, struct, sys

models, layer, text = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
catalog = json.loads((models / 'body-catalog.json').read_text())
path = models / catalog['layers'][layer]['url'].split('/')[-1]
data = path.read_bytes()
size = struct.unpack('<I', data[12:16])[0]
old, binary = json.loads(data[20:20 + size]), data[28 + size:]
new = {**old, 'scenes': [{'nodes': []}], 'nodes': [], 'meshes': [], 'bufferViews': [], 'accessors': []}
out, triangles, dropped = bytearray(), 0, []

def copy(index):
    accessor = dict(old['accessors'][index])
    view = dict(old['bufferViews'][accessor['bufferView']])
    start = view.get('byteOffset', 0)
    out.extend(b'\0' * (-len(out) % 4))
    chunk = binary[start:start + view['byteLength']]
    view['byteOffset'] = len(out)
    out.extend(chunk)
    new['bufferViews'].append(view)
    accessor['bufferView'] = len(new['bufferViews']) - 1
    new['accessors'].append(accessor)
    return len(new['accessors']) - 1

for node in old['nodes']:
    if text in node['name']:
        dropped.append(node['name'])
        continue
    primitive = old['meshes'][node['mesh']]['primitives'][0]
    triangles += old['accessors'][primitive['indices']]['count'] // 3
    attributes = {name: copy(i) for name, i in primitive['attributes'].items()}
    new['meshes'].append({'primitives': [{**primitive, 'attributes': attributes, 'indices': copy(primitive['indices'])}]})
    new['scenes'][0]['nodes'].append(len(new['nodes']))
    new['nodes'].append({**node, 'mesh': len(new['meshes']) - 1})
assert dropped, 'nothing to remove'
out.extend(b'\0' * (-len(out) % 4))
new['buffers'] = [{'byteLength': len(out)}]
head = json.dumps(new, separators=(',', ':')).encode()
head += b' ' * (-len(head) % 4)
glb = (struct.pack('<III', 0x46546C67, 2, 28 + len(head) + len(out)) + struct.pack('<II', len(head), 0x4E4F534A) + head
       + struct.pack('<II', len(out), 0x004E4942) + bytes(out))
path.write_bytes(glb)
catalog['structures'] = [item for item in catalog['structures'] if item['id'] not in dropped]
assert not any(set(dropped) & set(item.get('nerves', []) + item.get('vessels', [])) for item in catalog['structures'])
catalog['layers'][layer].update(bytes=len(glb), triangles=triangles, structures=len(new['nodes']),
                                sha256=hashlib.sha256(glb).hexdigest(), gzipBytes=len(gzip.compress(glb, 9)))
(models / 'body-catalog.json').write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + '\n')
print('removed', dropped, '|', len(new['nodes']), 'left,', len(glb), 'bytes')
