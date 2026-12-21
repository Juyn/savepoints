# À faire

## Faire tourner Savepoints sur n'importe quelle tablette (Android ou Linux)

Aujourd'hui, la todo tourne sur deux configurations, qui hébergent elles-mêmes le serveur : une
tablette Linux (Debian) qui affiche la vue à l'intérieur d'une app kiosque existante (`maison-kiosk`,
voir `kiosk/INTEGRATION.md`), et un Raspberry Pi avec un écran tactile, qui affiche la page autonome
`kiosk/index.html` (voir le README). Objectif : une façon documentée de l'installer sur une tablette
Android.

Ce qui bloque aujourd'hui :
- **L'API de la tablette fait confiance à la boucle locale.** La tablette lit et coche les tâches
  sur `http://127.0.0.1:8081` sans clé, ce qui ne marche que si le serveur tourne sur la tablette.
  Une tablette qui n'est pas le serveur a besoin de sa propre clé (appairée comme un téléphone,
  avec un rôle « tablette » : lire la journée, cocher, décocher, rien d'autre) et de HTTPS comme
  l'app des parents.

Pistes à écrire et à tester :
- **Tablette Android, serveur ailleurs.** Le serveur tourne sur une machine toujours allumée de la
  maison (box Linux, Raspberry Pi, NAS avec Docker : il faut un Dockerfile) ; la tablette affiche
  seulement la page, dans Chrome installée comme app, ou dans une app de navigateur kiosque qui
  garde l'écran allumé et relance la page. Nécessite l'appairage de tablette ci-dessus.
- **Tablette Android, serveur sur la tablette (Termux).** Possible en théorie (Python 3 et
  cryptography existent dans Termux), mais Android arrête les apps en arrière-plan : vérifier
  qu'il tient plusieurs jours avant de le recommander.

À trancher aussi : la mascotte (three.js, WebGL 2) est-elle fluide sur des tablettes d'entrée de
gamme, ou faut-il afficher son image fixe (`?mascot=still`) par défaut sous un certain seuil ; et
comment le chien de garde Wi-Fi (`deploy/wifi-watchdog.sh`, propre à la puce de la Surface Go)
s'adapte à d'autres appareils.
