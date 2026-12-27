"""Writes body-vessels-z-anatomy.glb (CC BY-SA 4.0) and its catalog entries, from zlayer.pkl (build_completed.py)."""
from align_bones import *
import hashlib,gzip
cat=json.load(open(OUT+'body-catalog.json')); R=pickle.load(open(S+'zlayer.pkl','rb')); REV='https://github.com/LluisV/Z-Anatomy/tree/6c7f9016bd5899ac8edafd31b9900c151df42ed6'
g={'asset':{'version':'2.0','generator':'Lidji Z-Anatomy vessels converter + Lidji quantization'},'extensionsUsed':['KHR_mesh_quantization'],'extensionsRequired':['KHR_mesh_quantization'],'scene':0,'scenes':[{'nodes':[]}],'nodes':[],'meshes':[],'bufferViews':[],'accessors':[]}
B=bytearray(); tri=0; worst=0; new=[]
def push(data,target,stride=None):
    B.extend(b'\0'*(-len(B)%4)); g['bufferViews'].append({'buffer':0,'byteOffset':len(B),'byteLength':len(data),'target':target,**({'byteStride':stride} if stride else {})}); B.extend(data); return len(g['bufferViews'])-1
for s,(P,T),z in R:
    s=dict(s); s.pop('nerves',None); s.pop('vessels',None); mixed='files' in s; s.update(file='vesselsZ',source='bodyparts3d + z-anatomy' if mixed else 'z-anatomy',zObjects=z)
    lo,hi=P.min(0),P.max(0); c=(lo+hi)/2; h=((hi-lo)/2).max(); q=np.rint((P-c)/h*32767).astype('<i2'); worst=max(worst,abs(q/32767*h+c-P).max()); n=len(P)
    pk=np.zeros((n,4),'<i2'); pk[:,:3]=q; a=push(pk.tobytes(),34962,8); b=push(T.astype('<u2').tobytes(),34963); assert n<65536
    g['accessors']+=[{'bufferView':a,'componentType':5122,'normalized':True,'count':n,'type':'VEC3','min':q.min(0).tolist(),'max':q.max(0).tolist()},{'bufferView':b,'componentType':5123,'count':int(T.size),'type':'SCALAR'}]
    k=len(g['nodes']); g['meshes'].append({'primitives':[{'attributes':{'POSITION':2*k},'indices':2*k+1}]}); g['scenes'][0]['nodes'].append(k); g['nodes'].append({'name':s['id'],'mesh':k,'translation':c.tolist(),'scale':[float(h)]*3}); tri+=len(T); new.append(s)
B.extend(b'\0'*(-len(B)%4)); g['buffers']=[{'byteLength':len(B)}]; J=json.dumps(g,separators=(',',':')).encode(); J+=b' '*(-len(J)%4)
o=struct.pack('<III',0x46546c67,2,28+len(J)+len(B))+struct.pack('<II',len(J),0x4e4f534a)+J+struct.pack('<II',len(B),0x4e4942)+bytes(B); open(OUT+'body-vessels-z-anatomy.glb','wb').write(o)
ids={s['id'] for s in cat['structures']}; assert not ids&{s['id'] for s in new}; i=max(i for i,s in enumerate(cat['structures']) if s['layer']=='vessels')+1; cat['structures'][i:i]=new
cat['layers']['vesselsZ']=dict(url='./models/body-vessels-z-anatomy.glb',extends='vessels',bytes=len(o),triangles=tri,structures=len(new),sha256=hashlib.sha256(o).hexdigest(),source=REV+' ; BodyParts3D (CC BY 4.0) for the other half of the common and internal carotid and vertebral arteries and internal jugular vein',license='https://creativecommons.org/licenses/by-sa/4.0/',
  alignment={'method':'same per-bone similarity as the nerves; no other displacement. Arteries present in both sources switch from one to the other where their courses cross (1 mm or less between centres)','measuredOnSharedArteriesMillimetres':'median distance 1.5 to 1.7 (vertebral), 6 to 11 (limbs)'},gzipBytes=len(gzip.compress(o,9)),quantization={'positions':'int16 per mesh','maxErrorMillimetres':round(float(worst),4)})
open(OUT+'body-catalog.json','w').write(json.dumps(cat,ensure_ascii=False,indent=2)+'\n'); print(len(new),'vaisseaux',tri,'triangles',len(o),'octets')
