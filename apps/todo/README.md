# Savepoints · la todo avec une mascotte

Une liste de tâches pour la tablette du salon, pensée pour un enfant : les routines de la journée
par créneau (matin, retour d'école, soir…), les tâches ponctuelles ajoutées par les parents, des
tâches bonus pour aider à la maison, et **Pistache**, une mascotte en 3D dont l'humeur suit ce qui
est fait. Les parents ont une petite app sur leur téléphone pour tout régler et suivre la journée.

| Sur la tablette | Un bonus à valider |
|---|---|
| ![Routine du soir faite en avance, Pistache contente](docs/tablette-routine.png) | ![« As-tu bien fait : Ranger sa chambre ? »](docs/tablette-bonus.png) |

| App parents : catalogue de bonus | App parents : cagnotte |
|---|---|
| ![Vignettes des tâches bonus](docs/parents-bonus.png) | ![Cagnotte d'étoiles et historique](docs/parents-cagnotte.png) |

## Ce que ça fait

**Pour l'enfant, sur la tablette**
- La routine du moment s'affiche toute seule à l'heure du créneau. Un appui coche une tâche, deux
  appuis la décochent (« Annuler ? »). La routine suivante peut être faite en avance.
- Pistache encourage pendant un créneau, saute de joie quand tout est fait, devient pensive ou
  triste si des tâches ont été oubliées, puis revient au calme.
- Bouton **Bonus** : un catalogue de petites missions à la maison (mettre la table, arroser les
  plantes…). Chaque bonus demande « As-tu bien fait … ? » avant de compter, et rapporte 1 à 3
  étoiles qui s'envolent dans la **cagnotte**, à échanger contre une récompense avec les parents.
  Les bonus s'ouvrent une fois la routine en cours (ou la dernière terminée) faite ; sinon le
  bouton affiche 🔒 et explique quelle routine il reste à finir et combien de tâches restent.
- La nuit, un toucher sur la vue ouvre « Pistache est en train de faire dodo… » avec un code à
  4 chiffres. Elle se reverrouille après 5 min sans toucher l'écran ; 5 codes faux → 1 min d'attente.
- Pendant les vacances, les routines n'affichent plus les tâches de l'école.

**Pour les parents, sur le téléphone** (app web installable, sans compte ni mot de passe)
- La journée en direct : ce qui est fait, ce qui reste, l'humeur de la mascotte ; cocher ou
  annuler une tâche à distance.
- Ajouter une tâche ponctuelle (aujourd'hui, demain, une date, avec répétition hebdomadaire),
  rendre un bonus obligatoire pour la journée.
- Modifier les routines et le catalogue de bonus, et leur ordre.
- Retirer des étoiles de la cagnotte ou la vider.
- Notifications au choix : créneau raté, créneau réussi, bonus fait, rappel avant la fin d'un
  créneau.
- Interrupteur « Bonus seulement une fois la routine finie » : activé par défaut (y compris après
  une mise à jour) ; le désactiver donne un accès libre aux bonus.
- Carte « Nuit de Pistache » : les horaires de chaque jour (ou pas de verrou), par défaut
  22:00 → 07:30 ; actif seulement une fois un code choisi.
- Case « Associée à l'école » sur les routines et les tâches ponctuelles, et carte « Vacances » :
  des périodes du… au… (les deux jours inclus), plusieurs à l'avance. Pendant les vacances, les
  tâches de l'école quittent la journée (tableau, rappels, verrou des bonus) et une routine laissée
  vide est cachée ; les jours passés ne sont pas réécrits.
- Nom et couleur de la mascotte.

**Plusieurs enfants**
- On ajoute un enfant dans l'app des parents : Réglages › « Ajouter un enfant ». Un bouton par
  prénom apparaît alors en haut de l'écran et de l'app.
- Chaque enfant a ses routines, ses bonus, ses étoiles et sa mascotte. Les vacances, la nuit et son
  code, et les téléphones appairés sont communs.
- Les données du premier enfant et de la famille sont dans `todo.sqlite3`, celles des suivants dans
  `child-2.sqlite3`, `child-3.sqlite3`… : une sauvegarde doit prendre tous ces fichiers.

## Comment c'est fait

```
apps/todo/
  server/   Python 3, bibliothèque standard + python3-cryptography : SQLite, humeur, API, Web Push
  kiosk/    la vue tablette (JavaScript sans build) et la mascotte (three.js)
  mascot/   le kit de design de Pistache : planche, aperçu, animations, démos
  pwa/      l'app des parents
  deploy/   service systemd, certificat Let's Encrypt, installation, chien de garde Wi-Fi
```

- **Tout reste à la maison.** Le serveur tourne sur la tablette, les données sont dans un fichier
  SQLite sur la tablette. Rien ne passe par un service en ligne, sauf l'envoi des notifications
  (le service push du navigateur) et le certificat.
- **Deux portes.** `http://127.0.0.1:8081` pour la vue de la tablette elle-même ; HTTPS sur le
  réseau local pour les téléphones, avec un vrai certificat : un nom de domaine public pointe vers
  l'adresse locale de la tablette, et le certificat est obtenu par challenge DNS (Cloudflare).
- **Appairage par QR code.** Un téléphone reçoit sa clé en scannant un QR code à usage unique
  (10 minutes), affiché sur la tablette ou par un téléphone déjà appairé. Chaque téléphone peut
  être retiré.
- **Web Push** est écrit à la main dans `webpush.py` (RFC 8291 et 8292), car `pywebpush` n'existe
  pas dans Debian 13 ; il est vérifié avec le vecteur de test de la RFC.

### Les règles d'humeur

Pendant un créneau, la mascotte encourage et s'illumine à chaque tâche ; tout fait = joie. Un
créneau fini avec quelques oublis = pensive, avec la plupart oubliés = triste ; cela s'estompe en
90 minutes. Une routine commencée en avance compte tout de suite, même juste après un créneau
raté : ce qui se fait compte plus que ce qui a été oublié. Les bonus remontent l'humeur.

### La mascotte

`kiosk/pistache.js` contient tout son corps et son comportement, dessinés avec three.js (fourni
dans `packages/web-vendor`). API : `createMascot(container, { hue, vendor })`, puis `setMood`,
`celebrate`, `react`, `setHue`, `dispose`. Le fichier vient tel quel de son propre atelier de
design : pour la changer, on remplace le fichier sans le modifier, et on refait son image fixe
(`kiosk/assets/pistache.webp`, utilisée sans WebGL 2 ou avec `?mascot=still`). Son kit de
design est dans [`mascot/`](mascot).

Elle vit dans un petit décor qui suit l'heure : aube, journée, goûter, crépuscule et nuit (soleil qui
traverse le ciel, nuages lents, étoiles et lucioles le soir). Tout est en CSS dans `kiosk/todo-view.css`.

Sa couleur change toutes les heures, au hasard (le serveur la choisit, au moins 77° de la
précédente). On peut garder une couleur fixe dans l'app des parents, avec l'interrupteur « Couleur
surprise ». Quand elle est contente, elle devient arc-en-ciel : sa couleur parcourt la roue et une
aura arc-en-ciel tourne derrière elle. C'est d'autant plus intense qu'elle est joyeuse, avec un
éclat de plus à chaque tâche cochée.

Entre les routines, elle a de quoi s'occuper (rien de tout cela pendant une routine, pour ne pas
distraire) :

- **Son jardin** : une plante par routine du jour, qui sort de terre à la première tâche, prend des
  feuilles à la moitié et fleurit quand la routine est complète. Elle va les voir en se promenant.
- **Son rythme** : elle dort la nuit (de 20 min après la dernière routine à 20 min avant la
  première) et fait la sieste de 13 h 30 à 15 h. Un toucher ou une tâche cochée la réveille 30 s ;
  le matin, elle s'étire et dit bonjour.
- **Ses visiteurs** : toutes les 1 à 3 minutes, un petit animal traverse le décor (papillon, oiseau,
  escargot, coccinelle le jour ; hibou, hérisson le soir). Touché, il sautille et elle le salue.
  Aucun avec « réduire les animations ». `spTodo.visit('papillon')` en appelle un tout de suite.

### Sa voix (Claude Sonnet)

Ses petites phrases peuvent être écrites par Claude (`server/savepoints_todo/voice.py`) : à chaque
moment de la journée (matin, journée, après-midi, soir), le serveur demande 6 répliques courtes,
positives et un peu drôles pour chaque situation (routine en cours, tout fait, oublis, promenade…)
et chaque événement (tâche cochée, bonus, début de routine, dodo, réveil…), avec le prénom et les
surnoms de l'enfant. Elles sont gardées dans la base : la tablette n'attend jamais le réseau.

C'est optionnel : sans le paquet `anthropic`, sans clé, sans crédit ou en cas d'erreur, elle garde
ses phrases habituelles, et le serveur réessaie plus tard tout seul.

#### La configurer

1. **Une clé d'API** : la créer dans la [console Claude](https://platform.claude.com/), avec un
   peu de crédit. Le coût est faible : environ 4 demandes par jour (une par moment).
2. **La poser sur la tablette**, jamais dans le dépôt :
   ```sh
   sudo nano /etc/savepoints/todo.env     # ajouter la ligne ANTHROPIC_API_KEY=sk-ant-…
   sudo sh ~/savepoints/apps/todo/deploy/install.sh
   ```
   `install.sh` crée `/opt/savepoints/venv` (Debian 13 n'a pas de paquet `python3-anthropic`), y
   installe le SDK officiel `anthropic`, rend `todo.env` lisible par root seul (`chmod 600`) et
   relance le service, qui tourne avec le Python de ce venv. Il faut un accès à internet
   pendant `install.sh` pour télécharger le SDK.
3. **Le prénom et les surnoms** : app des parents › Réglages › carte « L'enfant ». La même carte
   dit si la voix marche (« Ses phrases sont écrites par Claude… ») ou pourquoi elle est en pause.
4. **Vérifier** : `sudo journalctl -q -u savepoints-todo | grep -i voice` doit montrer `voice: N lines for …`.

| Réglage | Valeur | Où |
|---|---|---|
| Modèle | `claude-sonnet-5-5` | `MODEL` dans `voice.py` |
| Effort | `medium`, réponse en JSON structuré (schéma imposé) | `output_config` |
| Repli en cas de refus | `fallbacks="default"` (bêta `server-side-fallback-2026-07-01`) | `refresh()` |
| Pauses après erreur | clé refusée ou crédit épuisé : 6 h ; refus : 3 h ; requête refusée, trop de demandes, erreur du service : 30 min ; pas de réseau : 15 min | `_fail()` |

Confidentialité : le prénom et les surnoms restent sur la tablette ; ils ne partent vers l'API
d'Anthropic qu'au moment où les phrases sont écrites. Rien d'autre sur l'enfant n'est envoyé (ni
tâches cochées, ni historique) : seulement le moment, le jour et le nom des routines.

## L'essayer sur son ordinateur

```sh
apps/todo/dev.sh                    # heure réelle
apps/todo/dev.sh 2026-12-14T07:20   # heure simulée : un lundi, pendant le créneau du matin
```

- Écran : http://127.0.0.1:8181/kiosk/index.html
- App parents : http://localhost:8190 (le script affiche un lien d'appairage)
- Terrain de jeu de la mascotte : http://127.0.0.1:8180/mascot.html?api=http://127.0.0.1:8181
- Données dans `/tmp/savepoints-dev` : supprimer le dossier pour repartir de zéro.
- Tests : `cd apps/todo/server && python3 -m unittest discover -s tests -t .`

Il faut Python 3 et le paquet `python3-cryptography`. Rien d'autre à installer.

## L'installer sur une tablette

Aujourd'hui, l'installation vise une tablette sous Debian qui affiche déjà un tableau de bord en
mode kiosque ; la vue s'y ajoute comme une page de plus. Pour une autre tablette (Android ou
Linux sans ce kiosque), voir **[TODO.md](TODO.md)** : c'est le prochain chantier.

Plusieurs valeurs sont propres à notre maison et sont à adapter : le nom de domaine
(`deploy/todo.env.example`, `deploy/install.sh`), l'utilisateur et l'hôte SSH de la tablette
(`deploy/push.sh`, `deploy/savepoints-todo.service`).

1. Depuis un ordinateur de la maison, `sh apps/todo/deploy/push.sh utilisateur@tablette` copie
   les fichiers du dépôt sur la tablette (pas besoin de git dessus) et garde la copie précédente.
2. Sur la tablette, `sudo sh ~/savepoints/apps/todo/deploy/install.sh` installe les paquets, le
   service, le chien de garde Wi-Fi et, si le jeton Cloudflare est présent, le certificat. À
   relancer après chaque mise à jour. Sans certificat, la vue tablette marche déjà ; l'app des
   parents arrive avec le certificat. Le jeton Cloudflare (Zone › DNS › Edit) ne vit que sur la
   tablette, dans `/etc/savepoints/cloudflare.ini` ; `deploy/handoff.py` permet de l'y amener
   chiffré. Pour la voix de la mascotte, voir [La configurer](#la-configurer).
3. Ajouter la vue au kiosque : [kiosk/INTEGRATION.md](kiosk/INTEGRATION.md).
4. Appairer les téléphones : `python3 -m savepoints_todo pair` (dans `server/`) affiche un QR code
   sur la tablette.

## L'installer sur un Raspberry Pi

Testé sur un Raspberry Pi 5 sous Debian 13 sans bureau, avec un écran tactile HDMI de 1024×600.

1. Depuis un ordinateur de la maison : `sh apps/todo/deploy/push.sh utilisateur@raspberry`.
2. Sur le Pi, le serveur puis l'écran :
   ```sh
   sudo SAVEPOINTS_HOST=raspberry.local sh ~/savepoints/apps/todo/deploy/install.sh
   sudo KIOSK_SCALE=0.6 sh ~/savepoints/apps/todo/deploy/install-kiosk.sh
   ```
   `KIOSK_SCALE` réduit la vue, dessinée pour environ 1000 px de haut : 0.6 pour un écran de 600 px.
   Il se change ensuite dans `/etc/savepoints/kiosk.env`.
3. L'app des parents, au choix :
   - **avec un nom de domaine** géré par Cloudflare, comme sur la tablette : HTTPS et notifications ;
   - **sans nom de domaine, avec une autorité locale** : HTTPS et notifications aussi, voir
     [ci-dessous](#https-sans-nom-de-domaine) ;
   - **sans rien installer sur les téléphones** : dans `/etc/savepoints/todo.env`, mettre
     `SAVEPOINTS_PUBLIC_PORT=80` et `SAVEPOINTS_PLAIN_HTTP=1`, puis
     `sudo systemctl restart savepoints-todo`. L'app s'ouvre sur `http://raspberry.local`, sans
     notifications, et la clé du téléphone circule en clair sur le réseau de la maison.
4. Appairer un téléphone : `cd ~/savepoints/apps/todo/server && python3 -m savepoints_todo pair`
   affiche un QR code sur l'écran.

L'écran s'éteint après 10 minutes sans toucher (`KIOSK_IDLE`, en secondes). Il se rallume quand une
routine commence, et reste allumé tant qu'elle a des tâches à faire.

### HTTPS sans nom de domaine

`sudo sh ~/savepoints/apps/todo/deploy/local-ca.sh` crée une autorité de certification, signe le
certificat de `SAVEPOINTS_HOST` pour dix ans, puis détruit la clé de l'autorité : elle ne peut plus
rien signer d'autre. Un certificat auto-signé seul ne suffirait pas : Chrome y refuse les notifications.

Sur chaque téléphone Android :
1. Dans l'heure qui suit, ouvrir `http://raspberry.local:8000/savepoints-ca.crt` pour télécharger
   l'autorité. Pour un autre téléphone plus tard, relancer le script : il la repartage une heure.
2. Dans les réglages d'Android, chercher « certificat CA », choisir d'installer un certificat CA, puis
   le fichier téléchargé.
3. Appairer le téléphone avec un nouveau QR code.

Si `SAVEPOINTS_HOST` change : `sudo rm -r /etc/savepoints/ca`, relancer le script, et réinstaller
l'autorité sur les téléphones.

## Quand un téléphone n'arrive pas à joindre la tablette

- `ERR_ADDRESS_UNREACHABLE` alors que l'écran de la tablette marche : l'écran est servi par la
  tablette elle-même, il ne dit rien de son Wi-Fi. Vu sur une Surface Go : sa puce Wi-Fi (pilote
  ath10k) se fige tout en restant « connectée » pour le routeur. `deploy/wifi-watchdog.sh` relance
  le pilote. Il le relance aussi quand la tablette n'entend plus les broadcasts du réseau pendant
  3 minutes de suite (symptôme : injoignable depuis les autres appareils alors qu'elle joint
  encore la box) ; à vérifier avec `journalctl -u wifi-watchdog`. Vérifier depuis un autre appareil avec un `ping` de l'adresse de la tablette.
- L'écran de la tablette ne réagit plus au toucher alors que Chromium tourne : la puce tactile
  (ELAN9038, sur le bus i2c) arrête de répondre, l'écran paraît figé. Une règle udev
  (`deploy/91-touch-i2c-awake.rules`) empêche le contrôleur I2C de se mettre en veille, et
  `deploy/touch-watchdog.py` interroge la puce toutes les 30 s puis relance le pilote quand elle
  ne répond pas. Vérifier avec `journalctl -u touch-watchdog` : une ligne au démarrage, puis
  seulement les pannes et les relances.
- La même erreur dans Brave seulement, alors que Chrome passe : Brave bloque un nom public qui
  pointe vers une adresse locale. Utiliser Chrome pour l'app des parents.
- Le bouton d'appairage ne fait rien : la page vient peut-être de la copie hors ligne du
  téléphone pendant que la tablette est injoignable. Réessayer en navigation privée.

## La suite

Voir **[TODO.md](TODO.md)** : faire tourner Savepoints sur n'importe quelle tablette, Android ou
Linux.
