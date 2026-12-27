"""Writes in the catalog: nerves of each structure (FMA) and the vessels touching it (≤ 3 mm, measured on the models)."""
import json,struct,sys,numpy as np
from scipy.spatial import cKDTree as KD
from paths import OUT as D, MODELS as PUB, HERE
cat=json.load(open(D+'body-catalog.json')); P={}
for key,l in cat['layers'].items():
    f=l['url'].split('/')[-1]; b=open((D if key.startswith('vessels') else PUB)+f,'rb').read(); n=struct.unpack('<I',b[12:16])[0]; g=json.loads(b[20:20+n]); B=b[28+n:]
    for nd in g['nodes']:
        a=g['accessors'][g['meshes'][nd['mesh']]['primitives'][0]['attributes']['POSITION']]; v=g['bufferViews'][a['bufferView']]; q=np.frombuffer(B,'<i2',a['count']*4,v.get('byteOffset',0)).reshape(-1,4)[:,:3]
        P[nd['name']]=np.unique(q,axis=0)/32767*nd['scale'][0]+np.array(nd['translation'])
S={s['id']:s for s in cat['structures']}; M={i:P[s.get('mesh',i)] for i,s in S.items()}; T={i:KD(p) for i,p in M.items()}
lo={i:p.min(0) for i,p in M.items()}; hi={i:p.max(0) for i,p in M.items()}
nv=json.load(open(HERE/'nerve-links.json')); lab={s['label']:i for i,s in S.items()}
for i,s in S.items(): # the parts of one muscle share its nerves
    if ', partie' in s['label'] and i in nv:
        side=s['label'].split(' · ')[-1]; same=[j for j,t in S.items() if t['label'].startswith(s['label'].split(',')[0]+', partie') and t['label'].endswith(side)]
        nv[i]=(sorted({x for j in same for x in nv[j][0]}),any(nv[j][1] for j in same))
def dist(a,b): return float(T[a].query(M[b])[0].min())
far=[]
for i,(ids,inc) in nv.items():
    out=set(ids)
    for j in ids: # the thigh part of the tibial and common fibular nerves is drawn inside the ischiatic nerve
        if S[j]['label'].startswith(('Nerf tibial','Nerf fibulaire commun')):
            k=lab['Nerf ischiatique · '+S[j]['label'].split(' · ')[-1]]
            if dist(i,k)<dist(i,j)-5: out.add(k)
    if out:
        d=min(dist(i,j) for j in out)
        if d>40: inc=True; far.append((S[i]['label'],[S[j]['label'] for j in out],round(d)))
        S[i]['nerves']=sorted(out)
    if inc: S[i]['nervesIncomplete']=True
print('nerf à plus de 4 cm :',far)
V=[i for i,s in S.items() if s['layer']=='vessels']; cnt=[]
for i,s in S.items():
    if s['layer']=='vessels': continue
    c=[]
    for j in V:
        if (np.maximum(0,np.maximum(lo[i]-hi[j],lo[j]-hi[i]))>3).any(): continue
        n=int((T[i].query(M[j],distance_upper_bound=3)[0]<=3).sum())
        if n>=5: c.append((n,j))
    if c: s['vessels']=[j for _,j in sorted(c,reverse=True)]; cnt.append(len(c))
print('structures avec vaisseaux',len(cnt),'max',max(cnt),'médiane',sorted(cnt)[len(cnt)//2]); 
for n in ['Deltoïde, partie acromiale · côté droit','Biceps brachial, chef long · côté droit','Semi-tendineux · côté droit','Fémur · côté droit','Soléaire · côté droit','Trapèze, partie ascendante · côté droit','Diaphragme','Foie']: s=S[lab[n]]; print(n,'|',[S[j]['label'].split(' · ')[0] for j in s.get('nerves',[])],s.get('nervesIncomplete'),'|',[S[j]['label'].split(' · ')[0] for j in s.get('vessels',[])])
cat['relations']={'nerves':'Foundational Model of Anatomy (University of Washington), CC BY 4.0, relation « nerve supply », read through the EMBL-EBI Ontology Lookup Service on 2026-12-27','vessels':'Vessels within 3 mm of the structure, measured on these models; not a statement of blood supply'}
open(D+'body-catalog.json','w').write(json.dumps(cat,ensure_ascii=False,indent=2)+'\n')
