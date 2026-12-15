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

**Pas de fichier Blender ici.** Pistache est entièrement générée par le code : sa forme, son pelage
(23 700 brins) et ses yeux sont calculés en temps réel par three.js. Le guide parle d'une « V3
Blender » dont les volumes ont servi d'inspiration, mais ce fichier n'a pas été livré.

Pour mettre Pistache à jour : remplacer `kiosk/pistache.js` et les fichiers de ce dossier par la
nouvelle livraison, sans les modifier, puis refaire `kiosk/assets/pistache.webp`.
