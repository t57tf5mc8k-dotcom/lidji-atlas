"""Places the Z-Anatomy skeleton on the BodyParts3D one. Same method as prepare-nerves.mjs (per-bone similarity ICP, blend of the 3 nearest bones), in numpy. Saves the transforms."""
import json,struct,numpy as np,pickle
from concurrent.futures import ThreadPoolExecutor
from scipy.spatial import cKDTree as KD
from paths import DATA as S, MODELS as PUB, OUT, HERE
def glb(path):
    b=open(path,'rb').read(); n=struct.unpack('<I',b[12:16])[0]; g=json.loads(b[20:20+n]); B=b[28+n:]; out={}
    for nd in g['nodes']:
        pr=g['meshes'][nd['mesh']]['primitives'][0]; a=g['accessors'][pr['attributes']['POSITION']]; v=g['bufferViews'][a['bufferView']]
        q=np.frombuffer(B,'<i2',a['count']*4,v.get('byteOffset',0)).reshape(-1,4)[:,:3]/32767*nd['scale'][0]+np.array(nd['translation'])
        i=g['accessors'][pr['indices']]; w=g['bufferViews'][i['bufferView']]; out[nd['name']]=(q,np.frombuffer(B,'<u2' if i['componentType']==5123 else '<u4',i['count'],w.get('byteOffset',0)).reshape(-1,3).astype(int))
    return out
def cen(p,t):
    a,b,c=p[t[:,0]],p[t[:,1]],p[t[:,2]]; w=np.linalg.norm(np.cross(b-a,c-a),axis=1); return (w[:,None]*(a+b+c)/3).sum(0)/w.sum()
def sim(a,b):
    ca,cb=a.mean(0),b.mean(0); A,B=a-ca,b-cb; U,_,Vt=np.linalg.svd(A.T@B); d=np.sign(np.linalg.det(Vt.T@U.T)); R=Vt.T@np.diag([1,1,d])@U.T
    s=np.sqrt((B**2).sum()/(A**2).sum()); return s*R,cb-s*R@ca,s
ap=lambda m,p:p@m[0].T+m[1]
sam=lambda p,n:p if len(p)<=n else p[(np.arange(n)*len(p)//n)]
O='first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth'.split(); cap=str.capitalize
P=['femur:Femur','humerus:Humerus','tibia:Tibia','fibula:Fibula','radius:Radius','ulna:Ulna','hip bone:Hip_bone','scapula:Scapula','clavicle:Clavicle','patella:Patella','parietal bone:Parietal_bone','temporal bone:Temporal_bone','maxilla:Maxilla','nasal bone:Nasal_bone']+[f'{o} rib:{cap(o)}_rib' for o in O]
Q=['sacrum:Sacrum','mandible:Mandible','frontal bone:Frontal_bone','occipital bone:Occipital_bone','sphenoid bone:Sphenoid_bone','atlas:Atlas_(C1)','axis:Axis_(C2)']+[f'{O[n-1]} cervical vertebra:Vertebra_C{n}' for n in range(3,8)]+[f'{o} thoracic vertebra:Vertebra_T{i+1}' for i,o in enumerate(O)]+[f'{o} lumbar vertebra:Vertebra_L{i+1}' for i,o in enumerate(O[:5])]
if __name__=='__main__':
    cat=json.load(open(PUB+'body-catalog.json')); by={s['name']:s for s in cat['structures']}; bp=glb(PUB+'body-bones.glb')
    Z={}
    for o in json.load(open(S+'zbones.json')):
        p=np.array(o['p']).reshape(-1,3); Z.setdefault(o['name'],(p,np.array(o['i'] if o['i'] else range(len(p))).reshape(-1,3)))
    pairs=[(f'{sd} {b}',z+s) for e in P for b,z in [e.split(':')] for s,sd in (('r','right'),('l','left'))]+[tuple(e.split(':')) for e in Q]
    miss=[x for x in pairs if x[0] not in by or x[1] not in Z]; print('absents',miss)
    B=[(n,)+bp[by[n].get('mesh',by[n]['id'])]+Z[z] for n,z in pairs if (n,z) not in miss]
    G=sim(np.array([cen(b[3],b[4]) for b in B]),np.array([cen(b[1],b[2]) for b in B])); assert np.linalg.det(G[0])>0; print('échelle',round(G[2],4))
    def icp(b):
        tgt=sam(b[1],20000); T=KD(tgt); src=sam(b[3],3000); m=G; last=9e9
        for _ in range(80):
            q=ap(m,src); d,i=T.query(q); k=d<=np.quantile(d,.9); m=sim(src[k],tgt[i[k]]); r=np.sqrt((d*d).mean())
            if abs(last-r)<1e-4: break
            last=r
        d=T.query(ap(m,src))[0]; return b[0],m,float(np.median(d)),float(np.quantile(d,.95))
    with ThreadPoolExecutor(4) as ex: M=list(ex.map(icp,B))
    for n,m,a,c in M:
        if a>2.5 or c>8 or n in('right femur','left femur','right tibia','right fibula','axis','mandible','right clavicle','right hip bone'): print(n,'médiane',round(a,1),'p95',round(c,1),'échelle',round(m[2],3))
    pickle.dump(dict(names=[m[0] for m in M],M=[m[1] for m in M],G=G,z=[sam(b[3],3000) for b in B],bp=[sam(b[1],3000) for b in B]),open(S+'warp.pkl','wb'))
