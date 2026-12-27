// Search over the names of the atlas: any word order, start of words, no accents, former French names accepted.
const LINK_WORDS = new Set(['de', 'du', 'des', 'la', 'le', 'les', 'l', 'd', 'et', 'a', 'au']);

export const normalize = value => value.toLowerCase().replaceAll('œ', 'oe').replaceAll('æ', 'ae')
  .normalize('NFD').replace(/[\u0300-\u036f]/g, '');
const words = value => normalize(value).split(/[^a-z0-9]+/).filter(word => word && !LINK_WORDS.has(word))
  .map(word => word === 'droite' ? 'droit' : word);

// Former or usual names, most of them checked in the dictionary of the Académie nationale de médecine (27/12/2026).
// [start of the current name, ...names also accepted]
const ALIASES = [
  ['Patella', 'rotule'], ['Fibula', 'péroné'], ['Ulna', 'cubitus'], ['Scapula', 'omoplate'], ['Os zygomatique', 'malaire'],
  ['Os lacrymal', 'unguis'], ['Os coxal', 'os iliaque', 'bassin'], ['Vertèbre T', 'dorsale'], ['Mandibule', 'maxillaire inférieur'],
  ['Sartorius', 'couturier'], ['Gracile', 'droit interne de la cuisse'], ['Piriforme', 'pyramidal du bassin'],
  ['Tibial antérieur', 'jambier'], ['Tibial postérieur', 'jambier'], ['Long fibulaire', 'long péronier latéral'],
  ['Court fibulaire', 'court péronier latéral'], ['Troisième fibulaire', 'troisième péronier', 'péronier antérieur'],
  ['Infra-épineux', 'sous-épineux'], ['Supra-épineux', 'sus-épineux'], ['Subscapulaire', 'sous-scapulaire'], ['Subclavier', 'sous-clavier'],
  ['Dentelé antérieur', 'grand dentelé'], ['Élévateur de la scapula', "angulaire de l'omoplate", "releveur de l'omoplate"], ['Platysma', 'peaucier du cou'],
  ['Fléchisseur radial du carpe', 'grand palmaire'], ['Long palmaire', 'petit palmaire'], ['Fléchisseur ulnaire du carpe', 'cubital antérieur'],
  ['Extenseur ulnaire du carpe', 'cubital postérieur'], ['Long extenseur radial du carpe', 'premier radial'],
  ['Court extenseur radial du carpe', 'deuxième radial'], ['Brachio-radial', 'long supinateur'], ['Supinateur', 'court supinateur'],
  ['Vaste intermédiaire', 'crural'], ['Vaste médial', 'vaste interne'], ['Vaste latéral', 'vaste externe'],
  ['Droit fémoral', 'droit antérieur de la cuisse'], ['Gastrocnémien', 'jumeaux', 'mollet'], ['Biceps fémoral', 'biceps crural'],
  ['Semi-membraneux', 'demi-membraneux'], ['Semi-tendineux', 'demi-tendineux'], ['Longissimus du thorax', 'long dorsal'],
  ['Longissimus de la tête', 'petit complexus'], ['Semi-épineux de la tête', 'grand complexus'], ['Transverse du thorax', 'triangulaire du sternum'],
  ["Oblique externe de l'abdomen", 'grand oblique'], ["Oblique supérieur de l'œil", 'grand oblique'], ["Oblique inférieur de l'œil", 'petit oblique'],
  ["Droit latéral de l'œil", 'droit externe'], ["Droit médial de l'œil", 'droit interne'], ['Ischio-coccygien', 'coccygien'],
  ['Nerf ischiatique', 'sciatique'], ['Nerf ulnaire', 'cubital'], ['Nerf fémoral', 'crural'], ['Nerf axillaire', 'circonflexe'],
  ['Nerf pudendal', 'honteux'], ['Nerf accessoire', 'spinal'], ['Nerf vague', 'pneumogastrique'], ['Nerf trochléaire', 'pathétique'],
  ['Nerf oculo-moteur', 'moteur oculaire commun'], ['Nerf abducens', 'moteur oculaire externe'],
  ['Nerf fibulaire commun', 'sciatique poplité externe'], ['Nerf tibial', 'sciatique poplité interne'], ['Nerf fibulaire profond', 'tibial antérieur'],
  ['Artère brachiale', 'humérale'], ['Artère fibulaire', 'péronière'], ['Artère profonde de la cuisse', 'fémorale profonde'], ['Artère ulnaire', 'cubitale'], ['Artère subclavière', 'sous-clavière'], ['Veine subclavière', 'sous-clavière'],
  ['Artère carotide commune', 'primitive'], ['Artère iliaque commune', 'primitive'], ['Veine iliaque commune', 'primitive'],
  ['Artère iliaque interne', 'hypogastrique'], ['Grande veine saphène', 'interne'], ['Veine hépatique intermédiaire', 'sus-hépatique moyenne'],
  ['Cercle artériel du cerveau', 'polygone de Willis'], ["Arc de l'aorte", 'crosse'], ['Aorte descendante', 'thoracique'],
  ['Encéphale', 'cerveau', 'cervelet'], ['Gros intestin', 'côlon'],
  ['Atrium', 'oreillette'], ['Valve mitrale', 'atrio-ventriculaire gauche'], ['Valve tricuspide', 'atrio-ventriculaire droite'],
];

/** What a structure answers to: its complete names, and all their words. « glosso-pharyngien » is found with or without its hyphen. */
export function searchWords(label, sourceName = '', layerName = '') {
  const aliases = ALIASES.filter(([start]) => label.startsWith(start)).flatMap(([, ...names]) => names);
  const text = [label, sourceName, layerName, ...aliases].join(' ');
  const joined = normalize(text).match(/[a-z]+(?:-[a-z]+)+/g) ?? [];
  return {
    names: [label.replace(/ · côté .*/, ''), ...aliases].map(words),
    words: [...new Set([...words(text), ...joined.map(word => word.replaceAll('-', ''))])],
  };
}

/** 0: not found; 1: every word starts one of the structure's words; 2: every word is one of them; 3: a complete name is given. */
export function matchRank(query, index) {
  const wanted = words(query);
  if (!wanted.every(word => index.words.some(item => item.startsWith(word)))) return 0;
  if (!wanted.every(word => index.words.includes(word))) return 1;
  return index.names.some(name => name.every(word => wanted.includes(word))) ? 3 : 2;
}
