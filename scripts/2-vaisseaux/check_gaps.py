"""Pieces of vessels that touch nothing: check_gaps.py <folder with body-catalog.json and the vessel files>"""
import json,struct,sys,collections,numpy as np
from scipy.spatial import cKDTree as KD
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components as CC
D=sys.argv[1]; cat=json.load(open(D+'/body-catalog.json')); L={s.get('mesh',s['id']):s for s in cat['structures']}
pcs=[]
for key in('vessels','vesselsZ'):
    if key not in cat['layers']: continue
    b=open(D+'/'+cat['layers'][key]['url'].split('/')[-1],'rb').read(); n=struct.unpack('<I',b[12:16])[0]; g=json.loads(b[20:20+n]); B=b[28+n:]
    for nd in g['nodes']:
        p=g['meshes'][nd['mesh']]['primitives'][0]; a=g['accessors'][p['attributes']['POSITION']]; v=g['bufferViews'][a['bufferView']]; P=np.frombuffer(B,'<i2',a['count']*4,v['byteOffset']).reshape(-1,4)[:,:3]
        c=g['accessors'][p['indices']]; w=g['bufferViews'][c['bufferView']]; T=np.frombuffer(B,'<u2' if c['componentType']==5123 else '<u4',c['count'],w['byteOffset']).reshape(-1,3).astype(int)
        u,inv=np.unique(P,axis=0,return_inverse=True); inv=inv.ravel(); T=inv[T]; e=np.concatenate([T[:,:2],T[:,1:]]); k,lab=CC(coo_matrix((np.ones(len(e)),(e[:,0],e[:,1])),shape=(len(u),len(u))),directed=False)
        W=u/32767*nd['scale'][0]+np.array(nd['translation'])
        for i in range(k):
            q=W[lab==i]
            if len(q)>5: pcs.append((L[nd['name']]['label'],q))
T=[KD(q) for _,q in pcs]; lo=np.array([q.min(0) for _,q in pcs]); hi=np.array([q.max(0) for _,q in pcs])
def dist(i,j): return T[i].query(pcs[j][1],distance_upper_bound=200)[0].min()
def boxd(i,j): return np.linalg.norm(np.maximum(0,np.maximum(lo[i]-hi[j],lo[j]-hi[i])))
def groups(idx,gap):
    par={i:i for i in idx}
    def f(x):
        while par[x]!=x: x=par[x]
        return x
    for a,i in enumerate(idx):
        for j in idx[a+1:]:
            if f(i)!=f(j) and boxd(i,j)<gap and dist(i,j)<gap: par[f(i)]=f(j)
    G=collections.defaultdict(list)
    for i in idx: G[f(i)].append(i)
    return sorted(G.values(),key=lambda x:-sum(len(pcs[i][1]) for i in x))
def report(title,idx,names=False,gap=4):
    G=groups(idx,gap)
    if len(G)<2: return
    print(title,len(G),'groupes')
    for x in G[1:]:
        r=[j for j in idx if j not in x]; d,near=min((dist(i,j),pcs[j][0]) for i in x for j in r); q=np.concatenate([pcs[i][1] for i in x])
        print('    ',sorted({pcs[i][0] for i in x})[:6] if names else '',len(q),'écart',round(float(d),1),'de',near,'centre',q.mean(0).round().astype(int).tolist())
vein=lambda n:'eine' in n or 'inus' in n
by=collections.defaultdict(list)
for i,(n,_) in enumerate(pcs): by[n].append(i)
print('# par structure'); [report(n,i) for n,i in by.items()]
print('# toutes les artères'); report('A',[i for i,(n,_) in enumerate(pcs) if not vein(n)],True)
print('# toutes les veines'); report('V',[i for i,(n,_) in enumerate(pcs) if vein(n)],True)
