# Pistache Kawaii · yeux 3D · Intégration et animations

**demo.html** s’ouvre directement dans Chromium sans connexion. Three.js r187 est intégré dans la démo autonome. Pour ton application, utilise **mascot.js** et les deux modules fournis dans vendor/three avec leur licence MIT. Si ton application sert déjà Three.js r187 à cet emplacement, seul mascot.js est à ajouter. Aucun build, média externe ou CDN. Le navigateur importe les modules JS depuis l’origine locale de ton application Python. Pour une ouverture directe en file://, utilise la démo intégrée.

Le module pèse environ 23 ko, ou 2,16 Mo avec les bibliothèques. Le chemin par défaut est /vendor/three/three.module.js. Pour un autre emplacement, passe l’URL absolue du dossier vendor sans la partie /three dans les options.

```html
<div id="pistache" style="width:min(520px,100%)"></div>
<script type="module">
import { createMascot } from './mascot.js'
const host = document.querySelector('#pistache')
try {
  const p = await createMascot(host, { hue: 174 })
  p.setMood('encourage', 0.4)
  // À chaque tâche, actualise d'abord l'humeur puis déclenche la fête.
  // p.setMood('joy', 1)
  // p.celebrate(true)
  // p.react('bonus')
  // p.setHue(270)
  // p.dispose() lors du démontage du composant
} catch (error) {
  console.warn(error)
  host.textContent = 'Bravo pour tes efforts !'
}
</script>
```

Le turquoise Blender correspond à 174°. Sans option, l’API démarre à 270° comme demandé. La teinte est décalée dans les matériaux du pelage, uniquement sur le corps et les pattes. Le fond est transparent. Un carré suit la largeur du conteneur et la densité de pixels, avec un plafond de 1024 pixels. Garde le conteneur sans marge intérieure. Les appuis se situent à environ 89 % de la hauteur.

Le moteur WebGL 2 utilise une scène Three.js orthographique et des volumes paramétriques inspirés de la V3 Blender. La rotation porte sur toute la géométrie. Les yeux utilisent des iris procéduraux avec reflets. Le pelage compte 23 700 brins sur le corps, organisés en un maillage fixe. Les pattes sont lisses comme sur la version atlas. Les shaders orientent les brins selon le mouvement. Les feuilles suivent un ressort amorti. Une seule réaction et un résidu d’interruption sont mémorisés. Appelle dispose() au démontage. Le compteur de la démo suit les rappels requestAnimationFrame du document.

## Humeurs

Chaque ligne de poses est interpolée par setMood et animate dans mascot.js. Les durées donnent les cycles respiratoires. La phase continue pendant le changement d'état.

| Humeur | Période | Déclencheur | Code |
|---|---:|---|---|
| Neutre | 3,8 s | attente | poses.neutral |
| Encouragement | 2,9 à 2,26 s | routine en cours, energy de 0 à 1 | poses.encourage et target |
| Contente | 4,1 s | satisfaction | poses.content |
| Joie | 2,55 s | tout est terminé | poses.joy |
| Pensive | 4,8 s | quelques oublis | poses.pensive |
| Triste | 5,3 s | beaucoup d’oublis | poses.sad |
| Sommeil | 6 s | nuit | poses.sleep |

## Vie continue

| Animation | Durée | Déclencheur | Code |
|---|---:|---|---|
| Respiration | selon humeur | permanente | animate, phase et drop |
| Clignement | 180 ms | toutes les 2 à 6 s, jusqu’à 3,45 s en tristesse, parfois double | animate, blink et second |
| Micro-regard | 0,9 à 2,7 s | spontané | animate, gaze |
| Transfert du poids | environ 1,64 cycle respiratoire | continu | animate, sway |
| Inertie des feuilles | ressort amorti en continu | mouvement du corps | animate, lag |
| Suivi tactile | contact puis 2,5 s | pointerdown, pointermove, pointerup | track et animate, active |
| Transition d’humeur | 620 ms | setMood | animate, mix |
| Interruption de geste | 320 ms | nouvel appel | play et animate, tail |

## Gestes spontanés

Les tables pool et intervals tirent un geste différent du précédent toutes les 2 à 8 s selon l’humeur, hors réaction en cours. Les noms ci-dessous correspondent aux branches de gesture. Les durées sont centralisées dans duration.

| Animation | Durée | Humeurs | Code |
|---|---:|---|---|
| Regarder autour | 1,90 s | neutre, encouragement, contente, joie, pensive | look |
| Pencher la tête | 1,65 s | toutes, amplitude réduite la nuit | tilt |
| Petit saut | 0,88 s | encouragement, joie | hop |
| Se secouer | 0,93 s | contente, joie | shake |
| Coucou | 1,60 s | neutre, encouragement, contente, joie | wave |
| Bâiller | 2,55 s | neutre | yawn |
| Désigner la liste | 1,80 s | encouragement | point |
| Réfléchir | 2,20 s | pensive, triste | think |
| Soupirer | 2,35 s | pensive, triste, sommeil | sigh |
| Renifler | 1,15 s | neutre, contente, pensive, triste | sniff |

## Réactions

| Animation | Durée | Déclencheur | Branche de gesture |
|---|---:|---|---|
| Tâche cochée | 1,65 s | celebrate() | small |
| Grande fête | 2,85 s | celebrate(true) | big |
| Fierté | 1,75 s | react('bonus') | bonus |
| Déception | 1,15 s | react('undo') | undo |
| Chatouilles | 1,22 s | poke() ou toucher le canevas | tickle |
| Début de routine | 1,48 s | react('slot-start') | slot-start |
| Soulagement | 1,60 s | sad ou pensive vers content ou joy | relief |
| Endormissement | 2,20 s | entrée dans sleep | doze |
| Réveil | 2,05 s | sortie de sleep | wake |

Les seuils d’avancement et horaires sont décidés par ton application. Les gestes se superposent à l’humeur courante. Une réaction interrompt le geste précédent et revient vers l’humeur active. Dans la démo, les trois derniers boutons préparent l’état initial si nécessaire pendant 950 ms. Le canevas déclenche déjà les chatouilles à l’appui. Évite de doubler cet appel.

Avec prefers-reduced-motion, les gestes et réactions sont désactivés. Les expressions restent lisibles avec respiration, clignements et regard. La page masquée suspend la boucle via visibilitychange. Si la création du contexte ou le chargement échoue, intercepte la promesse rejetée pour afficher ton repli.

## Vérification sur tablette

Teste la page au format 520 px, puis 1024 px, avec accélération matérielle activée. Contrôle les fêtes, les appuis répétés, la reprise après masquage et le mode réduit. Vérifie la cadence et la mémoire du processus et du GPU sur plusieurs jours. Les captures de Planche.png proviennent du rendu Chromium. Les neuf réactions sont montrées à un instant de leur mouvement.


## Variante kawaii

Les yeux reprennent le volume, les iris violets striés et les reflets de Pistache 3D, à la hauteur du regard de Pistache Kawaii. Les joues et les pattes sont lisses. Le pelage est animé dans le shader. Les performances mesurées sur la version 3D précédente ne sont pas garanties pour cette variante plus dense.

## Promenade pendant l’inactivité

Ouvre **Balade.html** pour voir la promenade automatique. Le décor appartient uniquement à cette démo. Le module reste transparent.

```js
// L'application déclenche ces appels selon son propre délai d'inactivité.
const zone = document.querySelector('#bande-libre')
p.setIdle(true, zone) // autorise les promenades et programme la première
// À la reprise d’une routine
p.setIdle(false)     // retour au point de départ et fin des promenades
```

Positionne le conteneur de Pistache dans une bande plus large que lui. Par exemple, réserve 520 px au conteneur centré dans un parent de 1 800 px. Le conteneur doit laisser déborder le canevas. La zone doit inclure son point de départ. Sans zone, les limites horizontales sont celles de la fenêtre. Le module déplace le canevas avec la propriété CSS translate, sans déplacer la mise en page. Les éléments interactifs de la routine doivent rester hors de la bande.

| Animation | Durée | Déclencheur | Code dans mascot.js |
|---|---:|---|---|
| Départ | 560 ms de rotation | Première sortie après 650 ms, puis 18 à 38 s après le retour | setIdle, startLeg |
| Marche | 315 à 390 ms par pas | Neutre ou contente, assez de place et aucune réaction active | walk, stance, animate |
| Observation | 2,4 à 4,2 s | Arrivée, regard autour ou tête inclinée | walk, gesture |
| Retour | Selon la distance | Fin de pause ou désactivation | pauseWalk, walk |

Le contact interrompt la marche et garde la position pendant le suivi du doigt. Les réactions sont prioritaires. Le mode mouvements réduits recentre Pistache et bloque les promenades. La page masquée suspend aussi le chronomètre. L'application doit appeler setIdle(false) quand elle quitte le mode d’attente.
