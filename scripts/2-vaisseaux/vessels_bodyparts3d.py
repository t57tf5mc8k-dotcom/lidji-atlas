"""Rebuilds the BodyParts3D vessels layer of the atlas: missing pieces added, branches filed under their own artery.
Input: OBJ files of the official BodyParts3D archive (CRC checked by prepare-body.py), previous catalog. Output: GLB + catalog."""
import collections,csv,gzip,hashlib,json,pathlib,struct,sys
import numpy as np
from paths import SOURCE, HERE
OBJ=SOURCE/'cache'; OUT=pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True,exist_ok=True)
el=collections.defaultdict(set); ids={}
for f in('elements','isa-elements'):
    for r in csv.DictReader(open(SOURCE/(f+'.tsv')),delimiter='\t'): el[r['name']].add(r['element file id'])
for f in('parts','isa-parts'):
    for r in csv.DictReader(open(SOURCE/(f+'.tsv')),delimiter='\t'): ids[r['en']]=r['concept id']
cat=json.load(open(HERE/'base-catalog.json')); V=[s for s in cat['structures'] if s['layer']=='vessels']; by={s['label']:s for s in V}
SIDES=[('right','côté droit'),('left','côté gauche')]
def files(names): return set().union(*(el[n] for n in names))
def move(names,to,src):
    """files of these concepts leave structure src for structure to"""
    fs=files(names)&set(by[src]['files']); assert fs,(names,src); by[src]['files']=[j for j in by[src]['files'] if j not in fs]; by[to]['files']=sorted(set(by[to]['files'])|fs)
def add(name,label,fs=None,after=None):
    fs=sorted(fs or el[name]); used={j for s in V for j in s['files']}; assert fs and not set(fs)&used,(name,set(fs)&used)
    s=dict(id=ids[name],name=name,label=label,layer='vessels',files=fs); assert s['id'] not in{x['id'] for x in cat['structures']},label
    V.insert(V.index(by[after])+1 if after else len(V),s); by[label]=s
for sd,fr in SIDES:
    f=' · '+fr; sub='Artère subclavière'+f; thigh='Artère fémorale'+f
    move([f'{sd} lateral thoracic artery',f'acromial branch of {sd} thoraco-acromial artery',f'deltoid branch of {sd} thoraco-acromial artery',f'pectoral branch of {sd} thoraco-acromial artery',f'trunk of {sd} thoraco-acromial artery',
          f'{sd} subscapular artery','subscapular artery',f'{sd} circumflex scapular artery',f'{sd} thoracodorsal artery',f'{sd} anterior circumflex humeral artery',f'{sd} posterior circumflex humeral artery'],'Artère axillaire'+f,sub)
    move([f'{sd} superior ulnar collateral artery',f'{sd} inferior ulnar collateral artery'],'Artère brachiale'+f,sub)
    deep=files([f'{sd} deep brachial artery']); by[sub]['files']=[j for j in by[sub]['files'] if j not in deep]
    add(f'{sd} deep brachial artery','Artère profonde du bras'+f,deep|files([f'middle collateral branch of {sd} deep brachial artery',f'radial collateral branch of {sd} deep brachial artery']),'Artère brachiale'+f)
    lat=files([f'{sd} lateral circumflex femoral artery']); by[thigh]['files']=[j for j in by[thigh]['files'] if j not in lat]
    add(f'{sd} lateral circumflex femoral artery','Artère circonflexe latérale de la cuisse'+f,lat|files([f'descending branch of {sd} lateral circumflex femoral artery']),thigh)
    for n,l in(('superficial palmar arterial arch','Arcade palmaire superficielle'),('deep palmar arch','Arcade palmaire profonde'),('medial brachial vein','Veines brachiales'),('radial vein','Veines radiales'),('ulnar vein','Veines ulnaires'),
        ('popliteal vein','Veine poplitée'),('anterior tibial vein','Veines tibiales antérieures'),('posterior tibial vein','Veines tibiales postérieures'),('small saphenous vein','Petite veine saphène'),
        ('deep femoral vein','Veine profonde de la cuisse'),('internal iliac vein','Veine iliaque interne')): add(f'{sd} {n}',l+f)
for sd,fr in SIDES: add(f'{sd} fibular vein','Veines fibulaires · '+fr,el[f'{sd} fibular vein']-{'FJ2190'})  # FJ2190 lies in the left thigh although named « right fibular vein »
add('brachiocephalic artery','Tronc brachio-céphalique',{'FJ3417'},"Arc de l'aorte")
add('left gastric artery','Artère gastrique gauche',after='Tronc cœliaque')
for n,l in(('inferior mesenteric vein','Veine mésentérique inférieure'),('hemiazygos vein','Veine hémi-azygos'),('accessory hemiazygos vein','Veine hémi-azygos accessoire')): add(n,l)
# The marginal artery of the colon was drawn twice (FJ2025 and FJ3534, same shape), once in each mesenteric artery.
m1={'FJ2025','FJ3534'}
for l in('Artère mésentérique supérieure','Artère mésentérique inférieure'): by[l]['files']=[j for j in by[l]['files'] if j not in m1]
add('marginal artery of colon','Artère marginale du côlon',{'FJ3534'},'Artère mésentérique inférieure')
def obj(j):
    v=[];t=[]
    for line in open(OBJ/(j+'.obj')):
        w=line.split()
        if not w: continue
        if w[0]=='v': v.append([float(x) for x in w[1:4]])
        elif w[0]=='f':
            q=[int(x.split('/')[0]) for x in w[1:]]; q=[x-1 if x>0 else len(v)+x for x in q]
            for i in range(1,len(q)-1): t.append([q[0],q[i],q[i+1]])
    return np.array(v),np.array(t)
if '--marginal' in sys.argv:
    for j in sorted(m1): v,_=obj(j); print(j,v.min(0).round(),v.max(0).round())
    sys.exit()
for s in V: s.pop('withoutMeshesOfEarlierStructures',None)
HYBRID=('Artère carotide commune','Artère carotide interne','Artère vertébrale','Veine jugulaire interne')  # completed by Z-Anatomy: written by write_completed.py in the CC BY-SA file
if '--all' not in sys.argv: V=[s for s in V if not s['label'].startswith(HYBRID)]
g={'asset':{'version':'2.0','generator':'Lidji BodyParts3D prototype converter + Lidji quantization'},'extensionsUsed':['KHR_mesh_quantization'],'extensionsRequired':['KHR_mesh_quantization'],'scene':0,'scenes':[{'nodes':[]}],'nodes':[],'meshes':[],'bufferViews':[],'accessors':[]}
B=bytearray(); tri=0; worst=0
def push(data,target,stride=None):
    B.extend(b'\0'*(-len(B)%4)); g['bufferViews'].append({'buffer':0,'byteOffset':len(B),'byteLength':len(data),'target':target,**({'byteStride':stride} if stride else {})}); B.extend(data); return len(g['bufferViews'])-1
for s in V:
    P=[];T=[];n=0
    for j in s['files']: v,t=obj(j); P.append(v); T.append(t+n); n+=len(v)
    P=np.concatenate(P); T=np.concatenate(T); lo,hi=P.min(0),P.max(0); c=(lo+hi)/2; h=((hi-lo)/2).max(); q=np.rint((P-c)/h*32767).astype('<i2'); worst=max(worst,abs(q/32767*h+c-P).max())
    pk=np.zeros((n,4),'<i2'); pk[:,:3]=q; a=push(pk.tobytes(),34962,8); small=n<65536; b=push(T.astype('<u2' if small else '<u4').tobytes(),34963)
    g['accessors']+=[{'bufferView':a,'componentType':5122,'normalized':True,'count':n,'type':'VEC3','min':q.min(0).tolist(),'max':q.max(0).tolist()},{'bufferView':b,'componentType':5123 if small else 5125,'count':T.size,'type':'SCALAR'}]
    k=len(g['nodes']); g['meshes'].append({'primitives':[{'attributes':{'POSITION':2*k},'indices':2*k+1}]}); g['scenes'][0]['nodes'].append(k); g['nodes'].append({'name':s['id'],'mesh':k,'translation':c.tolist(),'scale':[h]*3}); tri+=len(T)
B.extend(b'\0'*(-len(B)%4)); g['buffers']=[{'byteLength':len(B)}]; J=json.dumps(g,separators=(',',':')).encode(); J+=b' '*(-len(J)%4)
glb=struct.pack('<III',0x46546c67,2,28+len(J)+len(B))+struct.pack('<II',len(J),0x4e4f534a)+J+struct.pack('<II',len(B),0x4e4942)+bytes(B); (OUT/'body-vessels.glb').write_bytes(glb)
i=next(i for i,s in enumerate(cat['structures']) if s['layer']=='vessels'); rest=[s for s in cat['structures'] if s['layer']!='vessels']; cat['structures']=rest[:i]+V+rest[i:]
cat['layers']['vessels'].update(bytes=len(glb),triangles=tri,structures=len(V),sha256=hashlib.sha256(glb).hexdigest(),gzipBytes=len(gzip.compress(glb,9)),quantization={'positions':'int16 per mesh','maxErrorMillimetres':round(float(worst),4)})
(OUT/'body-catalog.json').write_text(json.dumps(cat,ensure_ascii=False,indent=2)+'\n'); print(len(V),'vaisseaux',tri,'triangles',len(glb),'octets, gzip',cat['layers']['vessels']['gzipBytes'])
