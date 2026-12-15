# Pistache · kit de design

Pistache a été conçue dans un atelier de design à part, puis livrée sous forme de module three.js.
Ce dossier garde tout ce qui a été livré avec elle, tel quel.

| Fichier | Contenu |
|---|---|
| `Apercu.png` | Pistache de face, pour voir le rendu d'un coup d'œil |
| `Planche.png` | La planche de référence : ses 7 humeurs et 9 réactions |
| `Animations.md` | Le guide d'intégration : API, humeurs, réactions, réglages |
| `demo.html` | Le studio : toutes les humeurs et réactions, à ouvrir directement dans Chromium (three.js inclus, sans connexion) |
| `Balade.html` | Démo de la balade au repos (`setIdle`) |

Le module lui-même est [`../kiosk/pistache.js`](../kiosk/pistache.js), identique au `mascot.js` livré.

## Modifier Pistache

La version Kawaii aux yeux 3D est générée en temps réel par [pistache.js](../kiosk/pistache.js). Ce fichier définit les volumes, les 23 700 brins du pelage, les yeux et les mouvements. Les [sources Blender](blender) conservent les trois prototypes et la fabrication de l’ancien atlas. La V3 a servi de référence visuelle au modèle actuel. Modifier le fichier Blender ne change donc pas directement le rendu de la tablette.

Pour tester le module du dépôt avec les pages sources de [studio](studio), lance cette commande à la racine du dépôt.

```sh
python3 -m http.server 8080 --bind 127.0.0.1
```

Ouvre ensuite [le studio](http://127.0.0.1:8080/apps/todo/mascot/studio/demo.html) ou [la promenade](http://127.0.0.1:8080/apps/todo/mascot/studio/balade.html). Les deux pages importent le module du Todo et la copie locale de three.js dans `packages/web-vendor`.

Les deux fichiers HTML autonomes à la racine de ce kit conservent le rendu livré. Lors d’une nouvelle livraison, actualise aussi ces démos, les aperçus et l’image de repli [pistache.webp](../kiosk/assets/pistache.webp).
