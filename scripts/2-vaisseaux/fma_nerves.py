"""Which nerves of the atlas supply each muscle, read in the Foundational Model of Anatomy (CC BY 4.0) through EBI OLS4."""
import re,pathlib,urllib.request,urllib.parse,json,collections
from concurrent.futures import ThreadPoolExecutor
from paths import DATA as S, MODELS, HERE
cat=json.load(open(MODELS+'body-catalog.json')); CACHE=pathlib.Path(S+'fma.json')
def get(i):
    q=urllib.parse.quote(urllib.parse.quote(f'http://purl.org/sig/ont/fma/fma{i}',safe=''),safe='')
    for k in range(3):
        try: return i,json.loads(urllib.request.urlopen(urllib.request.Request('https://www.ebi.ac.uk/ols4/api/v2/ontologies/fma/classes/'+q,headers={'User-Agent':'anatomy-check/1.0'}),timeout=25).read())
        except Exception as e: er=str(e)
    return i,{'err':er}
num=lambda u:u.rsplit('fma',1)[-1]
DB=json.loads(CACHE.read_text()) if CACHE.exists() else {}
def fetch(l):
    l=[i for i in dict.fromkeys(l) if i not in DB and i.isdigit()]
    with ThreadPoolExecutor(6) as p: DB.update(p.map(get,l))
def rels(i): return [(r['property'].rsplit('/',1)[-1],num(r['value']),((DB[i].get('linkedEntities') or {}).get(r['value'],{}).get('label') or ['?'])[0]) for r in DB.get(i,{}).get('relatedTo',[]) if isinstance(r['value'],str) and '/fma/fma' in r['value']]
par=lambda i:[num(u) for u in DB.get(i,{}).get('directParent',[]) if 'fma' in u]
UP=('branch_of','tributary_of','regional_part_of','constitutional_part_of','part_of','continuous_proximally_with','continuous_with_proximally','member_of','nerve_of_origin','arises_from','origin_of')
nl=[s for s in cat['structures'] if s['layer']=='nerves']
KEY=[('olfactory nerve','olfactif'),('optic nerve','optique'),('oculomotor nerve','oculo-moteur'),('trochlear nerve','trochléaire'),('trigeminal nerve','trijumeau'),('mandibular nerve','trijumeau'),('abducens nerve','abducens'),('facial nerve','facial'),('glossopharyngeal nerve','glosso'),('vagus nerve','vague'),('accessory nerve','accessoire'),('hypoglossal nerve','hypoglosse'),('musculocutaneous nerve','musculo-cutané'),('axillary nerve','axillaire'),('radial nerve','Nerf radial'),('median nerve','médian'),('ulnar nerve','ulnaire'),('intercostal nerve','intercostaux'),('femoral nerve','Nerf fémoral'),('obturator nerve','obturateur'),('saphenous nerve','saphène'),('superficial (?:fibular|peroneal) nerve','fibulaire superficiel'),('deep (?:fibular|peroneal) nerve','fibulaire profond'),('common (?:fibular|peroneal) nerve','fibulaire commun'),('tibial nerve','Nerf tibial'),('sciatic nerve','ischiatique'),('pudendal nerve','pudendal'),('(?:(?:superior|middle|inferior|upper|lower) trunk of |(?:lateral|medial|posterior) cord of |.*root of )?(?:right |left )?brachial (?:nerve )?plexus','Plexus brachial')]
def hit(l):
    t=re.sub(r'\b(right|left|spinal) ','',l.lower()).strip(); t=re.sub(r'^(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|trunk of) ','',t) 
    for k,v in KEY:
        if re.fullmatch(k,t): return v
def lab(i): return (DB.get(i,{}).get('label') or ['?'])[0]
BAD={'Adult human body','Female adult human body','Male adult human body','Set of all nerves','Neural tree organ','Variant anatomical structure','?'}
def inner(l):
    m=re.search(r'of ((?:right |left )?(?:spinal )?[a-z ]+? nerve)\b',l.lower()); return hit(m[1]) if m else None
def climb(i,seen=frozenset()):
    """atlas nerves reached from an FMA nerve through its « branch of / part of » relations, else by its own FMA name"""
    if i in seen: return set()
    l=lab(i); h=hit(l)
    if h: return {h}
    out=set()
    for p,x,_ in rels(i):
        if p in UP and lab(x) not in BAD: out|=climb(x,seen|{i})
    if not out and inner(l): out={inner(l)}
    if not out and ('erve to' in l or 'ranch' in l):
        for x in par(i)[:1]:
            if lab(x) not in BAD: out=climb(x,seen|{i})
    return out
def search(name):
    import urllib.request,urllib.parse
    r=json.loads(urllib.request.urlopen('https://www.ebi.ac.uk/ols4/api/search?ontology=fma&exact=true&queryFields=label&q='+urllib.parse.quote(name),timeout=25).read()); return [d['iri'].rsplit('fma',1)[-1] for d in r['response']['docs'] if d['label'].lower()==name.lower()]
WHOLE={'Rond pronateur':'pronator teres','Fléchisseur ulnaire du carpe':'flexor carpi ulnaris'}
def supply(s):
    n=set()
    for c in (s.get('sourceConcepts') or [s['id']]):
        if not c.startswith('FMA'): continue
        i=c[3:]; whole=[x for p,x,_ in rels(i) if p=='regional_part_of']; fetch(whole)
        for lv in ([i],whole,par(i),[q for p in whole+par(i) for q in par(p)]):
            k={x for j in lv for p,x,_ in rels(j) if p=='nerve_supply'}
            if k: n|=k; break
    base=s['label'].split(' · ')[0]
    if not n and base in WHOLE:
        sd='right ' if 'droit' in s['label'] else 'left '; w=search(sd+WHOLE[base])+search(WHOLE[base]); fetch(w)
        n={x for j in w for p,x,_ in rels(j) if p=='nerve_supply'}
    for _ in range(6):
        fetch(n); todo={x for i in n for p,x,_ in rels(i) if p in UP and x not in DB}|{x for i in n for x in par(i)[:1] if x not in DB}
        fetch(todo)
        if not todo: break
    return n
mus=[s for s in cat['structures'] if s['layer'] in('muscles','organs')]; R={}
fetch(c[3:] for s in mus for c in (s.get('sourceConcepts') or [s['id']]) if c.startswith('FMA')); own=list(DB)
fetch(p for i in own for p in par(i)); fetch(q for i in own for p in par(i) for q in par(p))
for s in mus:
    n=supply(s); fr=set(n)
    for _ in range(6):
        nx={x for i in fr for p,x,_ in rels(i) if p in UP and x not in DB}|{x for i in fr for x in par(i)[:1] if x not in DB and not hit(lab(i))}
        if not nx: break
        fetch(nx); fr=nx
    per=[climb(i) for i in n]; R[s['label']]=(set().union(*per) if per else set(), any(not p for p in per) or not n)
CACHE.parent.mkdir(parents=True,exist_ok=True); CACHE.write_text(json.dumps(DB))
for s in mus: # one side may be described less completely than the other
    a=s['label']; b=a.replace('droit','gauche') if 'droit' in a else a.replace('gauche','droit')
    if b in R and b!=a and 'côté' in a: u=R[a][0]|R[b][0]; R[a]=(u,R[a][1]); R[b]=(u,R[b][1])
N={}
for s in nl: N.setdefault(s['label'],s['id'])
def nid(k,label):
    side=re.search(r'côté (droit|gauche)',label); return [i for l,i in N.items() if k in l and (not side or side[0] in l)]
nv={}
for s in mus:
    H,inc=R[s['label']]; ids=sorted({i for k in H for i in nid(k,s['label'])}); nv[s['id']]=(ids,bool(inc or 'Plexus brachial' in H))
    if 'gauche' not in s['label']: print(s['label'].split(' · ')[0],'→',', '.join(sorted(H)) or '—','(incomplet)' if nv[s['id']][1] else '')
json.dump(nv,open(HERE/'nerve-links.json','w'))
