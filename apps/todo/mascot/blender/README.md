# Pistache dans Blender

Ouvre [Pistache-v3.blend](Pistache-v3.blend) pour retrouver le prototype qui a servi de référence à la mascotte du Todo. Chaque scène contient la géométrie, les matières, la caméra, l’éclairage et quatre boucles de douze images à 12 i/s. Les images 1, 13, 25 et 37 marquent les débuts de la tristesse, de la réflexion, du sourire et de la fête.

| Scène éditable | Script de création | Évolution |
|---|---|---|
| [Pistache.blend](Pistache.blend) | [v1.py](v1.py) | Première boule de poils à deux feuilles |
| [Pistache-v2.blend](Pistache-v2.blend) | [v2.py](v2.py) | Grands yeux et feuilles animées |
| [Pistache-v3.blend](Pistache-v3.blend) | [v3.py](v3.py) | Fourrure plus longue, mèches courbes et variations de couleur |

## Recréer une scène

Depuis ce dossier, avec Blender 5.3.1, lance par exemple la commande suivante. Le script réinitialise la scène dans le processus Blender lancé en arrière-plan. Il écrit dans `build/` et préserve les fichiers versionnés.

```sh
blender -b -noaudio --factory-startup --python-exit-code 1 -P v3.py
blender -b -noaudio build/Pistache-v3.blend -f 1
```

Le rendu se trouve dans `build/frames/`. Pour toute l’animation, remplace `-f 1` par `-a`.

## Ancienne version WebGL à atlas

Cette variante historique utilise douze vues du corps et des éléments séparés. Le script de rendu recrée lui-même le modèle V3. Pour produire les PNG puis assembler le module avec son atlas WebP intégré, utilise Blender et Python avec Pillow.

```sh
blender -b -noaudio --factory-startup --python-exit-code 1 -P bake.py
python3 atlas.py
```

Le fichier `build/mascot.js` réunit [atlas-runtime.js](atlas-runtime.js) et les textures. Le [module actuel](../../kiosk/pistache.js) utilise directement three.js et fonctionne indépendamment de cette étape.
