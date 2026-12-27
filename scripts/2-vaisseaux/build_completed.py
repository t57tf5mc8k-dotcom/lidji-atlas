"""Second vessels file (CC BY-SA 4.0): Z-Anatomy arteries absent from BodyParts3D, placed by the bones only.
Where one artery is half in each source, the switch is made where the two courses cross; nothing is bent or drawn."""
from z_vessels import *
import hashlib,gzip
OBJ=str(HERE.parent/'1-modeles/source/cache')+'/'
def obj(j):
    v=[];t=[]
    for l in open(OBJ+j+'.obj'):
        w=l.split()
        if w and w[0]=='v': v.append([float(x) for x in w[1:4]])
        elif w and w[0]=='f':
            q=[int(x.split('/')[0])-1 for x in w[1:]]; t+=[[q[0],q[i],q[i+1]] for i in range(1,len(q)-1)]
    return np.array(v),np.array(t)
def merge(L):
    P=[];T=[];n=0
    for v,t in L: P.append(v);T.append(t+n);n+=len(v)
    P=np.concatenate(P);T=np.concatenate(T); u,i=np.unique(P.round(4),axis=0,return_inverse=True); T=i.ravel()[T]; T=T[(T[:,0]!=T[:,1])&(T[:,1]!=T[:,2])&(T[:,0]!=T[:,2])]; k=np.unique(T); m=np.zeros(len(u),int); m[k]=range(len(k)); return u[k],m[T]
def keep(m,z,above,over=1.):
    v,t=m; c=v[t][:,:,2]; k=(c.max(1)>z-over) if above else (c.min(1)<z+over); return v,t[k]
def cl(p,z,w=2.5):
    k=p[abs(p[:,2]-z)<w]; return k.mean(0) if len(k)>5 else None
def centre_at(m,z):  # true section of the tube by the plane z
    v,t=m; pts=[]
    for a,b in((0,1),(1,2),(2,0)):
        p,q=v[t[:,a]],v[t[:,b]]; k=(p[:,2]-z)*(q[:,2]-z)<0; s=(z-p[k,2])/(q[k,2]-p[k,2]); pts.append(p[k]+s[:,None]*(q[k]-p[k]))
    pts=np.concatenate(pts); return ((pts.min(0)+pts.max(0))/2,np.ptp(pts,axis=0)[:2].mean()/2) if len(pts)>5 else None
def cross(a,b,lo,hi):
    best=None
    for z in np.arange(lo,hi,1.):
        x,y=centre_at(a,z),centre_at(b,z)
        if x and y:
            d=np.linalg.norm(x[0]-y[0])
            if best is None or d<best[0]: best=(d,z,x[1],y[1])
    return best
zm=lambda n:(warp(Z[n][0]),Z[n][1])
if __name__=='__main__':
    R=[];rep={}; bones=KD(np.concatenate(W['bp']))
    for s,sd,fr,cc in (('r','right','côté droit','Right_'),('l','left','côté gauche','Left_')):
        f=' · '+fr; F=lambda l:lab[l+f]
        trunk=lambda l,j:(j,obj(j))
        cca=zm(cc+'common_carotid_artery'); ica=zm('Internal_carotid_artery'+s); ver=zm('Vertebral_artery'+s)
        b=merge([obj(j) for j in F('Artère carotide commune')['files']]); d,z,r1,r2=cross(cca,b,1330,1370); rep['carotide commune'+f]=dict(raccord=round(d,1),z=z,rayons=(round(r1,1),round(r2,1)))
        R.append((F('Artère carotide commune'),[keep(b,z,False),keep(cca,z,True)],[cc+'common_carotid_artery']))
        jug=zm('Internal_jugular_vein'+s); b=merge([obj(j) for j in F('Veine jugulaire interne')['files']]); d,z,r1,r2=cross(jug,b,1344,1370); rep['jugulaire interne'+f]=dict(raccord=round(d,1),z=z,rayons=(round(r1,1),round(r2,1)))
        R.append((F('Veine jugulaire interne'),[keep(b,z,False),keep(jug,z,True)],['Internal_jugular_vein'+s]))
        for l,m,lo,hi,zfirst,zn in(('Artère carotide interne',ica,1518,1532,True,'Internal_carotid_artery'+s),('Artère vertébrale',ver,1402,1460,True,'Vertebral_artery'+s)):
            fs=F(l)['files']; O={j:obj(j) for j in fs}; low=min(fs,key=lambda j:O[j][0][:,2].min()); d,z,r1,r2=cross(m,O[low],lo,hi); rep[l+f]=dict(raccord=round(d,1),z=z,rayons=(round(r1,1),round(r2,1)),fichier=low)
            R.append((F(l),[keep(m,z,False),keep(O[low],z,True)]+[O[j] for j in fs if j!=low],[zn]))
        for l,n in(('Artère carotide externe','External_carotid_artery'),('Artère profonde de la cuisse','Deep_femoral_artery'),('Artère fibulaire','Fibular_artery')):
            R.append((dict(id=f"z-{n.lower().replace('_','-')}-{sd}",name=f"{sd} {n.replace('_',' ').lower()}",label=l+f,layer='vessels'),[zm(n+s)],[n+s]))
    for k,v in rep.items(): print(k,v)
    G={r[0]['label']:merge(r[1]) for r in R}; others={l:BP(l) for l in lab if lab[l]['layer']=='vessels'}
    def gap(a,b):
        q=G[b][0] if b in G else others[b]; d,i=KD(q).query(G[a][0]); k=d.argmin(); return round(float(d[k]),1),G[a][0][k].round()
    for fr in('côté droit','côté gauche'):
        f=' · '+fr
        for a,b in(('Artère vertébrale','Artère subclavière'),('Artère carotide externe','Artère carotide commune'),('Artère carotide interne','Artère carotide commune'),('Artère profonde de la cuisse','Artère fémorale'),('Artère profonde de la cuisse','Artère circonflexe latérale de la cuisse'),('Artère fibulaire','Artère poplitée'),('Artère fibulaire','Artère tibiale postérieure')): print(a,'→',b,fr,*gap(a+f,b+f))
    # inside a bone? (signed by nearest bone normal is unreliable: distance to bone surface only)
    pickle.dump([(r[0],G[r[0]['label']],r[2]) for r in R],open(S+'zlayer.pkl','wb')); print({l:len(m[1]) for l,m in G.items()})
