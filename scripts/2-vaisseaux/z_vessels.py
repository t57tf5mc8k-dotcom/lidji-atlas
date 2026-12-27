"""Z-Anatomy vessels placed by the bones; run alone, it compares them with the arteries both sources have."""
from align_bones import *
W=pickle.load(open(S+'warp.pkl','rb')); T=[KD(z) for z in W['z']]
def warp(p):
    D=np.stack([t.query(p)[0] for t in T],1); near=np.argsort(D,1)[:,:3]; w=1/(np.take_along_axis(D,near,1)+.05)**2
    A=np.stack([ap(m,p) for m in W['M']],1); q=np.take_along_axis(A,near[:,:,None],1); return (q*w[:,:,None]).sum(1)/w.sum(1)[:,None]
Z={}
for o in json.load(open(S+'zvessels.json')):
    p=np.array(o['p']).reshape(-1,3); Z.setdefault(o['name'],(p,np.array(o['i'] if o['i'] else range(len(p))).reshape(-1,3)))
cat=json.load(open(OUT+'full/body-catalog.json')); lab={s['label']:s for s in cat['structures']}; V=glb(OUT+'full/body-vessels.glb'); BP=lambda l:V[lab[l].get('mesh',lab[l]['id'])][0]
if __name__=='__main__':
    for z,l in [('Femoral_artery','Artère fémorale'),('Popliteal_artery','Artère poplitée'),('Posterior_tibial_artery','Artère tibiale postérieure'),('Anterior_tibial_artery','Artère tibiale antérieure'),('Lateral_circumflex_femoral_artery','Artère circonflexe latérale de la cuisse'),('Internal_carotid_artery','Artère carotide interne'),('Vertebral_artery','Artère vertébrale'),('common_carotid_artery','Artère carotide commune'),('Brachial_artery','Artère brachiale')]:
        for s,fr in (('r','droit'),('l','gauche')):
            n=z+s if z+s in Z else {'r':'Right_','l':'Left_'}[s]+z
            if n not in Z: print('absent',n); continue
            q=warp(Z[n][0]); b=BP(f'{l} · côté {fr}'); d=KD(b).query(q)[0]; e=KD(q).query(b)[0]; nn=KD(b).query(q)[1]
            k=e<=np.quantile(e,.9); off=np.median((b[nn]-q),axis=0)
            print(f'{n:38} Z→BP méd {np.median(d):5.1f} p90 {np.quantile(d,.9):5.1f} | BP→Z méd {np.median(e):5.1f} p90 {np.quantile(e,.9):5.1f} décalage {off.round(1)}  z Z[{q[:,2].min():.0f},{q[:,2].max():.0f}] BP[{b[:,2].min():.0f},{b[:,2].max():.0f}]')
    print([n for n in Z if any(k in n for k in('carotid','Carotid','rachioc','ubclavian_artery','Aort','thyroid_artery','ingual_artery'))])
    # connections, inside Z-Anatomy itself (mm)
    for a,b in [('Deep_femoral_artery','Femoral_artery'),('Lateral_circumflex_femoral_artery','Deep_femoral_artery'),('Medial_circumflex_femoral_artery','Deep_femoral_artery'),('Perforating_femoral_arteries','Deep_femoral_artery'),('Fibular_artery','Posterior_tibial_artery'),('External_carotid_artery','Internal_carotid_artery')]:
        for s in 'rl':
            if a+s in Z and b+s in Z:
                p,q=warp(Z[a+s][0]),warp(Z[b+s][0]); d=KD(q).query(p)[0]; i=d.argmin(); print(a+s,'→',b,round(d[i],1),'mm à',p[i].round())
