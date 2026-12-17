# Savepoints

Des petits outils faits maison pour aider un enfant au quotidien. Ils ont été construits avec une IA, testés en famille et pensés pour tourner chez soi, sans cloud.

<p align="center">
  <img src="apps/todo/docs/tablette-routine.png" alt="La routine du matin sur la tablette, avec la mascotte" width="70%">
</p>

## Les outils

| Outil | Ce qu'il fait | État |
|---|---|---|
| [**Todo à mascotte**](apps/todo) | Les routines et les tâches de l'enfant sur la tablette du salon. Une mascotte réagit à ce qui est fait, et des bonus remplissent une cagnotte d'étoiles. Les parents gèrent tout depuis une petite app sur leur téléphone. | En service à la maison |
| [**Missions devoirs**](apps/todo/README.md#les-missions-devoirs) | Les devoirs transformés en courtes aventures avec Pistache, sur l'ordinateur : préparation, épreuves avec indices gradués, pauses, et un coffre-fort de trésors. Les parents règlent la classe et les aménagements. | Première version |

D'autres outils viendront s'ajouter dans `apps/`.

## Pistache

Pistache accompagne les routines du [Todo](apps/todo). Ses sept humeurs suivent la progression de l’enfant. Elle réagit au toucher et, entre les routines, s'occupe de son jardin, fait la sieste et reçoit des visiteurs. Ses phrases peuvent être écrites par Claude Sonnet (optionnel, voir [Sa voix](apps/todo/README.md#sa-voix-claude-sonnet)).

<p align="center">
  <img src="apps/todo/mascot/Apercu.png" alt="Pistache au repos, pensive et joyeuse" width="70%">
</p>

Le [kit de Pistache](apps/todo/mascot) regroupe les démos, la planche des expressions et les [scènes Blender](apps/todo/mascot/blender). Pour essayer la mascotte hors ligne, ouvre `apps/todo/mascot/demo.html` dans Chromium. Sur la tablette, [le module three.js](apps/todo/kiosk/pistache.js) dessine et anime Pistache en temps réel.

## Principes

- **Local d'abord** : tout tourne sur le réseau de la maison, sans compte en ligne et sans service tiers.
- **Simple à héberger** : Python et la bibliothèque standard côté serveur, du JavaScript sans build côté écran.
- **Aucune donnée personnelle dans le dépôt** : les prénoms, les horaires et les tâches se saisissent dans les apps et restent dans leur base, sur la tablette.

## Organisation du dépôt

```
apps/
  todo/            le todo à mascotte (serveur, vue tablette, app parents, déploiement)
packages/
  web-vendor/      code navigateur tiers, copié tel quel (pas de CDN à l'exécution)
```

## Pour commencer

- Essayer le todo sur son ordinateur : voir [L'essayer sur son ordinateur](apps/todo/README.md#lessayer-sur-son-ordinateur).
- L'installer sur une tablette : voir [L'installer sur une tablette](apps/todo/README.md#linstaller-sur-une-tablette).
- La suite (faire tourner Savepoints sur une tablette Android ou Linux) : voir [TODO.md](apps/todo/TODO.md).

## Licences tierces

`packages/web-vendor` contient :

- `qrcode.js` : QR Code Generator for JavaScript, de Kazuhiko Arase, sous licence MIT.
- `three/` : three.js r187 (0.187.0), des auteurs de three.js, sous licence MIT (voir `three/LICENSE`).
