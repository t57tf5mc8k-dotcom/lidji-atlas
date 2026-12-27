"""Prepare a bounded BodyParts3D sample from official OBJ data (standard library only)."""
import collections
import concurrent.futures
import csv
import hashlib
import json
import math
import pathlib
import re
import struct
import time
import urllib.request
import zlib

ROOT = pathlib.Path(__file__).resolve().parent
SOURCE = ROOT / 'source'
ARCHIVE = 'https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/isa_BP3D_4.0_obj_99.zip'
# The archive is republished from time to time (27/11/2026: 142 717 267 bytes): its size and ZIP directory
# are read from the server, and every mesh is still checked against the CRC of that directory.
ARCHIVE_SIZE = None

def archive_layout():
    global ARCHIVE_SIZE
    with urllib.request.urlopen(urllib.request.Request(ARCHIVE, method='HEAD'), timeout=60) as response:
        ARCHIVE_SIZE = int(response.headers['Content-Length'])
        modified = response.headers.get('Last-Modified')
    tail = request_range(ARCHIVE_SIZE - 65536, ARCHIVE_SIZE - 1)
    end = tail.rfind(b'PK\x05\x06')
    if end < 0: raise ValueError('ZIP end record not found')
    _, _, _, _, count, size, offset, _ = struct.unpack_from('<4s4H2IH', tail, end)
    return offset, offset + size - 1, count, modified

def rows(name):
    with (SOURCE / name).open() as handle:
        return list(csv.DictReader(handle, delimiter='\t'))

def catalog():
    concepts = {}
    for filename in ['parts.tsv', 'isa-parts.tsv']:
        for row in rows(filename):
            concepts[row['en']] = row['concept id']
    members = collections.defaultdict(set)
    # ISA and PART-OF describe different aggregations; retain PART-OF when present.
    for filename in ['isa-elements.tsv', 'elements.tsv']:
        current = collections.defaultdict(set)
        for row in rows(filename):
            current[row['name']].add(row['element file id'])
        members.update(current)
    selected = []
    def add(name, label, layer):
        if name not in members:
            raise ValueError('Missing anatomical concept: ' + name)
        selected.append(dict(id=concepts[name], name=name, label=label, layer=layer, files=sorted(members[name])))
    def pair(name, label, layer):
        for side, french in [('right', 'côté droit'), ('left', 'côté gauche')]:
            add(side + ' ' + name, label + ' · ' + french, layer)
    for name, label in {
        'femur':'Fémur', 'humerus':'Humérus', 'tibia':'Tibia', 'fibula':'Fibula',
        'radius':'Radius', 'ulna':'Ulna', 'hip bone':'Os coxal', 'scapula':'Scapula',
        'clavicle':'Clavicule', 'patella':'Patella', 'parietal bone':'Os pariétal',
        'temporal bone':'Os temporal', 'maxilla':'Maxillaire', 'nasal bone':'Os nasal',
        'zygomatic bone':'Os zygomatique', 'lacrimal bone':'Os lacrymal', 'palatine bone':'Os palatin',
        'inferior nasal concha':'Cornet nasal inférieur',
    }.items():
        pair(name, label, 'bones')
    for name, label in {'sternum':'Sternum','sacrum':'Sacrum','mandible':'Mandibule',
                        'frontal bone':'Os frontal','occipital bone':'Os occipital',
                        'sphenoid bone':'Os sphénoïde','atlas':'Atlas (C1)','axis':'Axis (C2)',
                        'ethmoid':'Os ethmoïde','vomer':'Vomer','hyoid bone':'Os hyoïde'}.items():
        add(name,label,'bones')
    ordinals = ['first','second','third','fourth','fifth','sixth','seventh','eighth','ninth','tenth','eleventh','twelfth']
    for i, ordinal in enumerate(ordinals, 1):
        pair(ordinal + ' rib', 'Côte ' + str(i), 'bones')
    for region, letter, count, start in [('cervical','C',7,3),('thoracic','T',12,1),('lumbar','L',5,1)]:
        for number in range(start,count+1):
            add(ordinals[number-1]+' '+region+' vertebra', 'Vertèbre '+letter+str(number),'bones')
    # Costal cartilages: BodyParts3D models the first seven pairs only.
    for i, ordinal in enumerate(ordinals[:7], 1):
        pair(ordinal + ' costal cartilage', 'Cartilage costal ' + str(i), 'bones')
    # Intervertebral disks, named by the vertebra above them (C2-C3 to L5-S1). The T12-L1 disk has no named
    # concept in the source (only the generic « intervertebral symphysis »): it is left out.
    add('intervertebral disk of axis', 'Disque intervertébral C2-C3', 'bones')
    for region, letter, count, start in [('cervical','C',7,3),('thoracic','T',11,1),('lumbar','L',5,1)]:
        for number in range(start, count+1):
            below = 'S1' if (letter, number) == ('L', 5) else letter + str(number + 1)
            add('intervertebral disk of '+ordinals[number-1]+' '+region+' vertebra', f'Disque intervertébral {letter}{number}-{below}', 'bones')
    # The source aggregate « skeleton of hand proper » only holds the 5 metacarpals: each hand is built like the foot,
    # from its 27 bones (8 carpals, 5 metacarpals, 14 phalanges).
    for side, side_fr in [('right','droite'),('left','gauche')]:
        hand_names = [name for name in members if (
            re.fullmatch(side + r' (scaphoid|lunate|triquetral|pisiform|trapezium|trapezoid|capitate|hamate|(?:first|second|third|fourth|fifth) metacarpal bone)', name)
            or re.fullmatch(r'(proximal|middle|distal) phalanx of '+side+r' (thumb|index finger|middle finger|ring finger|little finger)', name)
        )]
        if len(hand_names) != 27: raise ValueError('Incomplete hand selection: '+side+' '+str(len(hand_names)))
        selected.append(dict(id='bp3d-hand-'+side, name='selected bones of '+side+' hand',
                             label='Os de la main '+side_fr, layer='bones',
                             sourceConcepts=[concepts[n] for n in sorted(hand_names)],
                             files=sorted({f for n in hand_names for f in members[n]})))
    for side, side_fr in [('right','droit'),('left','gauche')]:
        foot_names = [name for name in members if (
            re.fullmatch(side + r' (talus|calcaneus|cuboid bone|(?:medial|intermediate|lateral) cuneiform bone|(?:first|second|third|fourth|fifth) metatarsal bone)', name)
            or name == 'navicular bone of ' + side + ' foot'
            or re.fullmatch(r'(proximal|middle|distal) phalanx of '+side+r' (big|second|third|fourth|little) toe',name)
            or name == 'sesamoid bone of ' + side + ' foot'
        )]
        if len(foot_names) != 27: raise ValueError('Incomplete foot selection: '+side)
        selected.append(dict(id='bp3d-foot-'+side, name='selected bones of '+side+' foot',
                             label='Os du pied '+side_fr, layer='bones',
                             sourceConcepts=[concepts[n] for n in sorted(foot_names)],
                             files=sorted({f for n in foot_names for f in members[n]})))
    for name, label in {'gluteus maximus':'Grand fessier','gluteus medius':'Moyen fessier',
                        'sartorius':'Sartorius','rectus femoris':'Droit fémoral',
                        'tibialis anterior':'Tibial antérieur','soleus':'Soléaire',
                        'external oblique':'Oblique externe','pectoralis major':'Grand pectoral',
                        'pectoralis minor':'Petit pectoral'}.items():
        pair(name,label,'muscles')
    for muscle, french, sections in [
        ('deltoid','Deltoïde',[('clavicular part','portion claviculaire'),('acromial part','portion acromiale'),('spinal part','portion spinale')]),
        ('trapezius','Trapèze',[('ascending part','portion ascendante'),('transverse part','portion transverse'),('descending part','portion descendante')]),
        ('biceps brachii','Biceps brachial',[('short head','chef court'),('long head','chef long')]),
        ('triceps brachii','Triceps brachial',[('long head','chef long'),('medial head','chef médial'),('lateral head','chef latéral')]),
        ('gastrocnemius','Gastrocnémien',[('medial head','chef médial'),('lateral head','chef latéral')]),
    ]:
        for part, part_fr in sections:
            for side, side_fr in [('right','côté droit'),('left','côté gauche')]:
                add(f'{part} of {side} {muscle}',f'{french}, {part_fr} · {side_fr}','muscles')
    for name,label in {'heart':'Cœur','right lung':'Poumon droit','left lung':'Poumon gauche',
                       'brain':'Encéphale','liver':'Foie','stomach':'Estomac',
                       'right kidney':'Rein droit','left kidney':'Rein gauche',
                       'large intestine':'Gros intestin','pancreas':'Pancréas',
                       'urinary bladder':'Vessie'}.items():
        add(name,label,'organs')
    muscles(selected, members, concepts)
    vessels(selected, members, concepts)
    return selected

# Main vessels of the PASS/LSPS programmes, most specific first: a larger concept listed later keeps only
# the meshes not already shown (e.g. subclavian artery without its vertebral branch). Labels: TA2 French, to review.
VESSELS = [
    # Distal before proximal: BodyParts3D trunks include their continuations (e.g. external iliac → tibial arteries).
    ('ascending aorta', 'Aorte ascendante'), ('arch of aorta', "Arc de l'aorte"), ('abdominal aorta', 'Aorte abdominale'),
    ('descending aorta', 'Aorte thoracique descendante'), ('pulmonary trunk', 'Tronc pulmonaire'),
    ('right pulmonary artery', 'Artère pulmonaire droite'), ('left pulmonary artery', 'Artère pulmonaire gauche'),
    ('basilar artery', 'Artère basilaire'), ('cerebral arterial circle', 'Cercle artériel du cerveau'),
    ('*internal carotid artery', 'Artère carotide interne'), ('*common carotid artery', 'Artère carotide commune'),
    ('*vertebral artery', 'Artère vertébrale'),
    ('*radial artery', 'Artère radiale'), ('*ulnar artery', 'Artère ulnaire'), ('*brachial artery', 'Artère brachiale'),
    ('*axillary artery', 'Artère axillaire'), ('*subclavian artery', 'Artère subclavière'),
    ('common hepatic artery', 'Artère hépatique commune'), ('splenic artery', 'Artère splénique'), ('celiac trunk', 'Tronc cœliaque'),
    ('superior mesenteric artery', 'Artère mésentérique supérieure'), ('inferior mesenteric artery', 'Artère mésentérique inférieure'),
    ('*renal artery', 'Artère rénale'),
    ('*anterior tibial artery', 'Artère tibiale antérieure'), ('*posterior tibial artery', 'Artère tibiale postérieure'),
    ('*popliteal artery', 'Artère poplitée'), ('*femoral artery', 'Artère fémorale'),
    ('*external iliac artery', 'Artère iliaque externe'), ('*internal iliac artery', 'Artère iliaque interne'),
    ('*common iliac artery', 'Artère iliaque commune'),
    ('*internal jugular vein', 'Veine jugulaire interne'), ('*cephalic vein', 'Veine céphalique'), ('*basilic vein', 'Veine basilique'),
    ('*axillary vein', 'Veine axillaire'), ('*subclavian vein', 'Veine subclavière'), ('*brachiocephalic vein', 'Veine brachiocéphalique'),
    ('superior vena cava', 'Veine cave supérieure'), ('azygos vein', 'Veine azygos'),
    ('right hepatic vein', 'Veine hépatique droite'), ('middle hepatic vein', 'Veine hépatique intermédiaire'), ('left hepatic vein', 'Veine hépatique gauche'),
    ('*renal vein', 'Veine rénale'),
    ('*great saphenous vein', 'Grande veine saphène'), ('*femoral vein', 'Veine fémorale'), ('*external iliac vein', 'Veine iliaque externe'),
    ('*common iliac vein', 'Veine iliaque commune'), ('inferior vena cava', 'Veine cave inférieure'),
    ('splenic vein', 'Veine splénique'), ('superior mesenteric vein', 'Veine mésentérique supérieure'),
    ('hepatic portal vein', 'Veine porte hépatique'),
    ('right superior pulmonary vein', 'Veine pulmonaire supérieure droite'), ('left superior pulmonary vein', 'Veine pulmonaire supérieure gauche'),
]

# Muscles, lot 2 (by region). '{side}' marks a paired concept; several patterns are merged into one muscle
# (heads of a muscle). Muscles that BodyParts3D 4.0 does not model (latissimus dorsi, abdominal wall, masseter,
# temporalis, facial muscles, multifidus) are not here.
MUSCLES = [
    # Épaule et bras
    ('{side} supraspinatus', 'Supra-épineux'), ('{side} infraspinatus muscle', 'Infra-épineux'),
    ('{side} teres minor', 'Petit rond'), ('{side} teres major', 'Grand rond'), ('{side} subscapularis', 'Subscapulaire'),
    ('{side} coracobrachialis', 'Coracobrachial'), ('{side} brachialis', 'Brachial'), ('{side} anconeus', 'Anconé'),
    ('{side} levator scapulae', 'Élévateur de la scapula'), ('{side} rhomboid major', 'Grand rhomboïde'),
    ('{side} rhomboid minor', 'Petit rhomboïde'), ('{side} serratus anterior', 'Dentelé antérieur'), ('{side} subclavius', 'Subclavier'),
    # Avant-bras
    (['humeral head of {side} pronator teres', 'ulnar head of {side} pronator teres'], 'Rond pronateur'),
    ('{side} flexor carpi radialis', 'Fléchisseur radial du carpe'), ('{side} palmaris longus', 'Long palmaire'),
    (['humeral head of {side} flexor carpi ulnaris', 'ulnar head of {side} flexor carpi ulnaris'], 'Fléchisseur ulnaire du carpe'),
    ('{side} flexor digitorum superficialis', 'Fléchisseur superficiel des doigts'),
    ('{side} flexor digitorum profundus', 'Fléchisseur profond des doigts'), ('{side} flexor pollicis longus', 'Long fléchisseur du pouce'),
    ('{side} pronator quadratus', 'Carré pronateur'), ('{side} brachioradialis', 'Brachioradial'),
    ('{side} extensor carpi radialis longus', 'Long extenseur radial du carpe'),
    ('{side} extensor carpi radialis brevis', 'Court extenseur radial du carpe'), ('{side} extensor digitorum', 'Extenseur des doigts'),
    ('{side} extensor digiti minimi', 'Extenseur du petit doigt'), ('{side} extensor carpi ulnaris', 'Extenseur ulnaire du carpe'),
    ('{side} supinator', 'Supinateur'), ('{side} abductor pollicis longus', 'Long abducteur du pouce'),
    ('{side} extensor pollicis brevis', 'Court extenseur du pouce'), ('{side} extensor pollicis longus', 'Long extenseur du pouce'),
    ('{side} extensor indicis', "Extenseur de l'index"),
    # Main
    ('{side} abductor pollicis brevis', 'Court abducteur du pouce'), ('{side} flexor pollicis brevis', 'Court fléchisseur du pouce'),
    ('{side} opponens pollicis', 'Opposant du pouce'), ('abductor digiti minimi of {side} hand', 'Abducteur du petit doigt'),
    ('flexor digiti minimi brevis of {side} hand', 'Court fléchisseur du petit doigt'),
    ('opponens digiti minimi of {side} hand', 'Opposant du petit doigt'),
    # Hanche et cuisse
    ('{side} psoas major', 'Grand psoas'), ('{side} iliacus', 'Iliaque'), ('{side} gluteus minimus', 'Petit fessier'),
    ('{side} tensor fasciae latae', 'Tenseur du fascia lata'), ('{side} piriformis', 'Piriforme'),
    ('{side} obturator internus', 'Obturateur interne'), ('{side} obturator externus', 'Obturateur externe'),
    ('{side} gemellus superior', 'Jumeau supérieur'), ('{side} gemellus inferior', 'Jumeau inférieur'),
    ('{side} quadratus femoris', 'Carré fémoral'), ('{side} vastus lateralis', 'Vaste latéral'),
    ('{side} vastus medialis', 'Vaste médial'), ('{side} vastus intermedius', 'Vaste intermédiaire'),
    ('{side} pectineus', 'Pectiné'), ('{side} adductor longus', 'Long adducteur'), ('{side} adductor brevis', 'Court adducteur'),
    ('{side} adductor magnus', 'Grand adducteur'), ('{side} adductor minimus', 'Petit adducteur'), ('{side} gracilis', 'Gracile'),
    ('{side} semitendinosus', 'Semi-tendineux'), ('{side} semimembranosus', 'Semi-membraneux'),
    (['long head of {side} biceps femoris', 'short head of {side} biceps femoris'], 'Biceps fémoral'),
    # Jambe et pied
    ('{side} extensor digitorum longus', 'Long extenseur des orteils'), ('{side} extensor hallucis longus', "Long extenseur de l'hallux"),
    ('{side} fibularis tertius', 'Troisième fibulaire'), ('{side} fibularis longus', 'Long fibulaire'),
    ('{side} fibularis brevis', 'Court fibulaire'), ('{side} plantaris', 'Plantaire'), ('{side} popliteus', 'Poplité'),
    ('{side} flexor digitorum longus', 'Long fléchisseur des orteils'), ('{side} flexor hallucis longus', "Long fléchisseur de l'hallux"),
    ('{side} tibialis posterior', 'Tibial postérieur'), ('{side} extensor hallucis brevis', "Court extenseur de l'hallux"),
    ('{side} abductor hallucis', "Abducteur de l'hallux"), ('{side} flexor digitorum brevis', 'Court fléchisseur des orteils'),
    ('{side} flexor accessorius', 'Carré plantaire'), ('abductor digiti minimi of {side} foot', 'Abducteur du petit orteil'),
    ('flexor digiti minimi brevis of {side} foot', 'Court fléchisseur du petit orteil'),
    ('opponens digiti minimi of {side} foot', 'Opposant du petit orteil'),
    (['first lumbrical of {side} foot', 'second lumbrical of {side} foot', 'third lumbrical of {side} foot', 'fourth lumbrical of {side} foot'], 'Lombricaux du pied'),
    (['first plantar interosseous of {side} foot', 'second plantar interosseous of {side} foot', 'third plantar interosseous of {side} foot'], 'Interosseux plantaires'),
    # Cou
    ('{side} platysma', 'Platysma'), ('{side} sternocleidomastoid', 'Sterno-cléido-mastoïdien'),
    ('{side} scalenus anterior', 'Scalène antérieur'), ('{side} scalenus medius', 'Scalène moyen'), ('{side} scalenus posterior', 'Scalène postérieur'),
    ('{side} longus capitis', 'Long de la tête'), ('{side} rectus capitis anterior', 'Droit antérieur de la tête'),
    ('{side} rectus capitis lateralis', 'Droit latéral de la tête'), ('{side} digastric', 'Digastrique'),
    ('{side} stylohyoid', 'Stylo-hyoïdien'), ('{side} mylohyoid', 'Mylo-hyoïdien'), ('{side} geniohyoid', 'Génio-hyoïdien'),
    ('{side} sternohyoid', 'Sterno-hyoïdien'), ('{side} sternothyroid', 'Sterno-thyroïdien'), ('{side} thyrohyoid', 'Thyro-hyoïdien'),
    ('{side} omohyoid', 'Omo-hyoïdien'),
    # Dos
    ('{side} splenius capitis', 'Splénius de la tête'), ('{side} splenius cervicis', 'Splénius du cou'),
    ('{side} serratus posterior superior', 'Dentelé postérieur supérieur'), ('{side} serratus posterior inferior', 'Dentelé postérieur inférieur'),
    ('{side} iliocostalis lumborum', 'Ilio-costal des lombes'), ('{side} iliocostalis thoracis', 'Ilio-costal du thorax'),
    ('{side} iliocostalis cervicis', 'Ilio-costal du cou'), ('{side} longissimus thoracis', 'Longissimus du thorax'),
    ('{side} longissimus cervicis', 'Longissimus du cou'), ('{side} longissimus capitis', 'Longissimus de la tête'),
    ('{side} spinalis thoracis', 'Épineux du thorax'), ('{side} semispinalis thoracis', 'Semi-épineux du thorax'),
    ('{side} semispinalis cervicis', 'Semi-épineux du cou'), ('{side} semispinalis capitis', 'Semi-épineux de la tête'),
    ('{side} rectus capitis posterior major', 'Grand droit postérieur de la tête'),
    ('{side} rectus capitis posterior minor', 'Petit droit postérieur de la tête'),
    ('{side} obliquus capitis superior', 'Oblique supérieur de la tête'), ('{side} obliquus capitis inferior', 'Oblique inférieur de la tête'),
    # Thorax et bassin
    ('diaphragm', 'Diaphragme'), ('external intercostal muscle', 'Muscles intercostaux externes'),
    ('internal intercostal muscle', 'Muscles intercostaux internes'), ('innermost intercostal muscle', 'Muscles intercostaux intimes'),
    ('{side} transversus thoracis', 'Transverse du thorax'), ('{side} coccygeus', 'Ischio-coccygien'),
    # Œil et langue
    ('{side} levator palpebrae superioris', 'Releveur de la paupière supérieure'), ('{side} superior rectus', "Droit supérieur de l'œil"),
    ('{side} inferior rectus', "Droit inférieur de l'œil"), ('{side} medial rectus', "Droit médial de l'œil"),
    ('{side} lateral rectus', "Droit latéral de l'œil"), ('{side} superior oblique', "Oblique supérieur de l'œil"),
    ('{side} inferior oblique', "Oblique inférieur de l'œil"), ('{side} genioglossus', 'Génioglosse'), ('{side} hyoglossus', 'Hyoglosse'),
]

def muscles(selected, members, concepts):
    taken = {f for item in selected for f in item['files']}
    report = []
    for patterns, label in MUSCLES:
        patterns = patterns if isinstance(patterns, list) else [patterns]
        paired = '{side}' in patterns[0]
        for side, french in ([('right', 'côté droit'), ('left', 'côté gauche')] if paired else [(None, None)]):
            names = [p.format(side=side) for p in patterns]
            for name in names:
                if name not in members: raise ValueError('Missing muscle concept: ' + name)
            files = sorted(set().union(*(members[n] for n in names)) - taken)
            if not files:
                report.append(f'{names[0]}: skipped, all meshes already shown'); continue
            taken.update(files)
            item = dict(id=concepts[names[0]] if len(names) == 1 else 'bp3d-' + label.lower().replace(' ', '-').replace("'", '-') + ('-' + side if side else ''),
                        name=names[0] if len(names) == 1 else ' + '.join(names), label=label + (' · ' + french if french else ''), layer='muscles', files=files)
            if len(names) > 1: item['sourceConcepts'] = [concepts[n] for n in names]
            selected.append(item)
    print('\n'.join(report) or 'muscles: no overlap', flush=True)

def vessels(selected, members, concepts):
    taken = {f for item in selected for f in item['files']}
    report = []
    for name, label in VESSELS:
        sides = [(name[1:].replace('*', ''), side, french) for side, french in [('right', 'côté droit'), ('left', 'côté gauche')]] if name.startswith('*') else [(name, None, None)]
        for base, side, french in sides:
            full = f'{side} {base}' if side else base
            if full not in members:
                raise ValueError('Missing vascular concept: ' + full)
            files = sorted(members[full] - taken)
            if not files:
                # Already shown inside an earlier structure (e.g. coronary vessels within the heart): not duplicated.
                report.append(f'{full}: skipped, all meshes already shown')
                continue
            dropped = len(members[full]) - len(files)
            taken.update(files)
            selected.append(dict(id=concepts[full], name=full, label=label + (' · ' + french if french else ''), layer='vessels', files=files,
                                 **({'withoutMeshesOfEarlierStructures': dropped} if dropped else {})))
            if dropped: report.append(f'{full}: {dropped} mesh(es) left to earlier structures')
    print('\n'.join(report), flush=True)

def entries():
    data=(SOURCE/'isa-index.bin').read_bytes()
    result={}
    pos=0
    while data[pos:pos+4]==b'PK\x01\x02':
        fields=struct.unpack_from('<4s6H3I5H2I',data,pos)
        name_len, extra_len, comment_len=fields[10:13]
        name=data[pos+46:pos+46+name_len].decode()
        if name.endswith('.obj'):
            result[pathlib.Path(name).stem]=dict(name=name,offset=fields[16],compressed=fields[8],crc=fields[7])
        pos+=46+name_len+extra_len+comment_len
    if len(result)<1000: raise ValueError('Incomplete ZIP directory')
    return result

def request_range(start,end):
    for attempt in range(3):
        try:
            request=urllib.request.Request(ARCHIVE,headers={'Range':f'bytes={start}-{end}'})
            with urllib.request.urlopen(request,timeout=60) as response:
                if response.status!=206: raise ValueError('Server did not honor range')
                data=response.read()
            if len(data)!=end-start+1: raise ValueError('Truncated range')
            return data
        except Exception:
            if attempt==2: raise
            time.sleep(1+attempt)

def download(selected):
    index=entries()
    cache=SOURCE/'cache';cache.mkdir(exist_ok=True)
    required=sorted({f for item in selected for f in item['files']})
    missing=[f for f in required if f not in index]
    if missing: raise ValueError('Missing source meshes: '+str(missing))
    chunks=[]
    for file in sorted(required,key=lambda f:index[f]['offset']):
        if (cache/(file+'.obj')).exists():continue
        info=index[file];start=info['offset'];end=min(ARCHIVE_SIZE-1,start+info['compressed']+1024)
        if chunks and start-chunks[-1][1]<8192 and end-chunks[-1][0]<524288:
            chunks[-1][1]=max(chunks[-1][1],end);chunks[-1][2].append(file)
        else: chunks.append([start,end,[file]])
    print(f'{len(selected)} structures, {len(required)} meshes; downloading {sum(b-a+1 for a,b,_ in chunks)/1e6:.1f} MB in {len(chunks)} ranges',flush=True)
    def fetch(chunk):
        start,end,files=chunk;data=request_range(start,end)
        for file in files:
            info=index[file];offset=info['offset']-start
            fields=struct.unpack_from('<4s5H3I2H',data,offset)
            if fields[0]!=b'PK\x03\x04':raise ValueError('Invalid local ZIP header')
            payload=offset+30+fields[9]+fields[10]
            compressed=data[payload:payload+info['compressed']]
            raw=zlib.decompress(compressed,-15) if fields[3]==8 else compressed
            if zlib.crc32(raw)!=info['crc']:raise ValueError('CRC mismatch: '+file)
            (cache/(file+'.obj')).write_bytes(raw)
        return len(files)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        done=0
        for future in concurrent.futures.as_completed([pool.submit(fetch,c) for c in chunks]):
            done+=future.result()
            print(f'{done} meshes received',flush=True)

def read_obj(file):
    vertices=[];triangles=[]
    for line in (SOURCE/'cache'/(file+'.obj')).read_text().splitlines():
        fields=line.split()
        if not fields:continue
        if fields[0]=='v':
            v=list(map(float,fields[1:4]))
            if len(v)!=3 or not all(math.isfinite(x) for x in v):raise ValueError('Invalid vertex')
            vertices.append(v)
        elif fields[0]=='f':
            face=[int(v.split('/')[0]) for v in fields[1:]]
            face=[v-1 if v>0 else len(vertices)+v for v in face]
            for i in range(1,len(face)-1):triangles.extend([face[0],face[i],face[i+1]])
    if not vertices or not triangles or min(triangles)<0 or max(triangles)>=len(vertices):raise ValueError('Invalid topology: '+file)
    return vertices,triangles

def build(selected):
    # glTF binary with one indexed mesh per selectable concept, no added simplification.
    bounds=[[float('inf')]*3,[float('-inf')]*3]
    manifest={'source':ARCHIVE,'license':'https://creativecommons.org/licenses/by/4.0/', 'layers':{},'structures':[]}
    used=set()
    for layer in ['bones','muscles','organs','vessels']:
        document={'asset':{'version':'2.0','generator':'Lidji BodyParts3D prototype converter'},'scene':0,'scenes':[{'nodes':[]}], 'nodes':[], 'meshes':[], 'buffers':[{}], 'bufferViews':[], 'accessors':[]}
        binary=bytearray();tri_count=0
        def accessor(values,fmt,component,kind,target,extents=None):
            while len(binary)%4:binary.append(0)
            offset=len(binary);binary.extend(struct.pack('<'+str(len(values))+fmt,*values))
            view=len(document['bufferViews']);document['bufferViews'].append({'buffer':0,'byteOffset':offset,'byteLength':len(binary)-offset,'target':target})
            item={'bufferView':view,'componentType':component,'count':len(values)//(3 if kind=='VEC3' else 1),'type':kind}
            if extents:item.update(min=extents[0],max=extents[1])
            document['accessors'].append(item);return len(document['accessors'])-1
        for item in [i for i in selected if i['layer']==layer]:
            positions=[];indices=[]
            for file in item['files']:
                if file in used:raise ValueError('Overlapping concepts: '+file+' in '+item['name'])
                used.add(file)
                vertices,faces=read_obj(file);offset=len(positions)//3
                positions.extend(x for vertex in vertices for x in vertex);indices.extend(i+offset for i in faces)
            minimum=[min(positions[i::3]) for i in range(3)];maximum=[max(positions[i::3]) for i in range(3)]
            for i in range(3):bounds[0][i]=min(bounds[0][i],minimum[i]);bounds[1][i]=max(bounds[1][i],maximum[i])
            p=accessor(positions,'f',5126,'VEC3',34962,[minimum,maximum]);ind=accessor(indices,'I',5125,'SCALAR',34963)
            mesh=len(document['meshes']);document['meshes'].append({'primitives':[{'attributes':{'POSITION':p},'indices':ind}]})
            document['scenes'][0]['nodes'].append(len(document['nodes']));document['nodes'].append({'name':item['id'],'mesh':mesh})
            tri_count+=len(indices)//3
            manifest['structures'].append(item)
        document['buffers'][0]['byteLength']=len(binary)
        encoded=json.dumps(document,separators=(',',':')).encode();encoded+=b' '*((-len(encoded))%4)
        binary+=b'\0'*((-len(binary))%4)
        glb=struct.pack('<III',0x46546c67,2,28+len(encoded)+len(binary))+struct.pack('<II',len(encoded),0x4e4f534a)+encoded+struct.pack('<II',len(binary),0x004e4942)+binary
        filename=f'body-{layer}.glb';(ROOT/'models'/filename).write_bytes(glb)
        manifest['layers'][layer]={'url':'./models/'+filename,'bytes':len(glb),'triangles':tri_count,'structures':len(document['nodes']),'sha256':hashlib.sha256(glb).hexdigest()}
    manifest['bounds']=bounds
    (ROOT/'models'/'body-catalog.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(manifest['layers'],indent=2),flush=True)

if __name__=='__main__':
    start, end, count, modified = archive_layout()
    print(f'Archive {ARCHIVE_SIZE} bytes, {count} entries, modified {modified}', flush=True)
    # The cached directory belongs to one publication of the archive: read again when the size changed.
    marker = SOURCE / 'isa-index.size'
    if not (SOURCE/'isa-index.bin').exists() or not marker.exists() or marker.read_text() != str(ARCHIVE_SIZE):
        (SOURCE/'isa-index.bin').write_bytes(request_range(start, end)); marker.write_text(str(ARCHIVE_SIZE))
    selected=catalog()
    (SOURCE/'selection.json').write_text(json.dumps(selected,ensure_ascii=False,indent=2)+'\n')
    download(selected)
    build(selected)
