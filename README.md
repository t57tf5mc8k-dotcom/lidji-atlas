# Atlas 3D de Lidji

Code et modèles de la page « Atlas 3D » du site de révision Lidji. *Source code and 3D models of the anatomy atlas page used by the Lidji study site; everything below is in French.*

La page fonctionne seule : pas de compte, pas de serveur, pas d'appel à l'extérieur.

## Ouvrir l'atlas

```bash
python3 -m http.server 8000 --bind 127.0.0.1 --directory atlas
```

Puis ouvrir <http://127.0.0.1:8000>.

## Contenu

- `atlas/` : la page (affichage, recherche, style), les modèles 3D et la liste des structures (`models/body-catalog.json`).
- `scripts/` : les programmes qui préparent les modèles et le contrôle des fichiers.

## Licence

Sauf mention contraire, ce dépôt est sous licence **Creative Commons Attribution - Partage dans les mêmes conditions 4.0 (CC BY-SA 4.0)** ; texte complet dans `LICENSE`.

| Élément | Source | Licence |
| --- | --- | --- |
| Nerfs, coccyx, vaisseaux complétés | [Z-Anatomy](https://github.com/LluisV/Z-Anatomy), The libre 3D atlas of anatomy : Gauthier Kervyn et contributeurs, d'après BodyParts3D ; application de Lluís Vinent | CC BY-SA 4.0 |
| Os, muscles, organes, vaisseaux | [BodyParts3D](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html), © The Database Center for Life Science licensed under CC Attribution 4.0 International | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Cœur féminin | [3D Reference Organ for Heart, Female v1.3](https://doi.org/10.48539/HBM449.SHRV.225), Kristen Browne et Heidi Schlehlein, Human Reference Atlas | CC BY 4.0 |
| Liens entre muscles et nerfs | [Foundational Model of Anatomy](https://github.com/uw-sig/FMA), University of Washington | CC BY 4.0 |
| Three.js et ses modules (`vendor/`) | [three.js](https://github.com/mrdoob/three.js) ; fflate, Arjun Barrett | MIT |

Attributions complètes de Z-Anatomy : `atlas/models/z-anatomy-attributions.txt`. Les nerfs crâniens y sont adaptés de *Cranial Nerves and Foramina*, University of Dundee, CAHID (CC BY 4.0).

Le nerf vestibulo-cochléaire (VIII) n'est pas repris : il pourrait venir d'un modèle interdit à l'usage commercial.

Le nom et le logo Lidji ne sont pas couverts par cette licence. Le reste du site Lidji est un logiciel séparé, qui ne fait pas partie de ce dépôt.

## Ce qui a été modifié

- Sélection et regroupement des structures, noms en français, couleurs.
- Z-Anatomy recalé sur le squelette de BodyParts3D, os par os. Aucun nerf ni vaisseau n'est dessiné ou déformé à la main.
- Quand un vaisseau est incomplet dans une source, le passage à l'autre se fait là où les deux tracés se croisent.
- Positions enregistrées sur 16 bits ; pas de simplification des formes.

« Vaisseaux au contact » veut dire : à 3 mm ou moins sur ces modèles. Ce n'est pas une affirmation sur la vascularisation. L'atlas n'a pas été validé par un anatomiste et n'est pas un outil de soin.

## Refaire les modèles

Il faut Node.js 20 ou plus, et Python 3 avec `numpy` et `scipy`. Télécharger dans `scripts/1-modeles/source/z-anatomy/`, depuis la [révision 6c7f901 de Z-Anatomy](https://github.com/LluisV/Z-Anatomy/tree/6c7f9016bd5899ac8edafd31b9900c151df42ed6/Resources/Models/FBX) : `SkeletalSystem100.fbx`, `NervousSystem100.fbx` et `CardioVascular41.fbx`. Leurs empreintes sont dans `source/z-anatomy-files.json`.

**1. Os, muscles, organes et nerfs**, depuis `scripts/1-modeles` :

```bash
python3 prepare-body.py
node --import ./register-three.mjs prepare-nerves.mjs
node compress-models.mjs
```

Les résultats vont dans `scripts/1-modeles/models`. Les noms français ont ensuite été corrigés à la main : la liste à jour est `scripts/2-vaisseaux/base-catalog.json`, point de départ de l'étape 2.

**2. Vaisseaux et liens**, depuis `scripts/1-modeles` :

```bash
mkdir -p ../data
node --import ./register-three.mjs fbx-to-json.mjs source/z-anatomy/SkeletalSystem100.fbx ../data/zbones.json
node --import ./register-three.mjs fbx-to-json.mjs source/z-anatomy/CardioVascular41.fbx ../data/zvessels.json
```

puis depuis `scripts/2-vaisseaux` :

```bash
python3 align_bones.py
python3 vessels_bodyparts3d.py ../data/out/full --all
python3 build_completed.py
python3 vessels_bodyparts3d.py ../data/out
python3 write_completed.py
python3 links_in_catalog.py
cp ../data/out/body-*.* ../../atlas/models/
```

`fma_nerves.py` relit les liens entre muscles et nerfs dans la FMA et réécrit `nerve-links.json`. `check_gaps.py ../data/out` liste les morceaux de vaisseaux isolés. `drop_structures.py` retire une structure d'un modèle ; il a servi pour le nerf VIII.

**3. Contrôle**, depuis la racine :

```bash
node scripts/check-models.mjs
```
