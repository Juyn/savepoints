# Accès aux tâches bonus — design

Date : 2026-12-16 · Statut : approuvé

## Intention

Les tâches bonus (catalogue ✨ sur la tablette) doivent récompenser l'enfant qui a fait ce qu'il
avait à faire. Par défaut, il ne peut y accéder qu'une fois sa routine finie. Les parents peuvent
rendre l'accès libre (le comportement actuel) depuis leur appli.

## Règle (option C retenue)

- La **routine qui compte** est celle du créneau en cours. Entre deux créneaux, c'est celle du
  dernier créneau terminé.
- Seules ses tâches **obligatoires** comptent. Les tâches « dans la journée » n'entrent pas en jeu.
- Le verrou est **calculé, jamais stocké** : décocher une tâche de la routine reverrouille les
  bonus ; le début du créneau suivant les reverrouille jusqu'à ce que sa routine soit finie.
- Avant le premier créneau du jour, les bonus sont ouverts (choix de Claude : rien n'est encore dû).
- Un créneau sans tâche obligatoire compte comme fini (choix de Claude).

Options écartées : A (toutes les tâches obligatoires du jour : bonus quasi jamais accessibles avant
20 h 30) et B (tous les créneaux déjà commencés : un oubli du matin bloquerait tout l'après-midi).

## Approche

Une seule voie sensée : le serveur calcule le verrou et l'applique. Un verrou calculé seulement sur la
tablette laisserait l'API accepter un bonus coché depuis un écran périmé, et l'appli parents ne verrait
pas le même état.

## Design

- **Réglage** : clé `bonus_access` dans la table `settings` existante, valeurs `after_routine`
  (défaut, aussi quand la clé est absente) et `free`.
- **Serveur** :
  - le tableau du jour (`board`) expose `bonusLock` : `null` quand les bonus sont ouverts, sinon le
    créneau à finir (clé, libellé) et le nombre de tâches obligatoires restantes ;
  - cocher un bonus verrouillé renvoie une erreur 400 au message clair ;
  - le réglage se lit et s'écrit par l'API des réglages existante.
- **Appli parents** : Réglages, carte « L'enfant », interrupteur « Bonus seulement une fois la
  routine finie », coché par défaut.
- **Tablette** : le bouton ✨ Bonus reste visible, grisé avec un 🔒. Un toucher ouvre une petite
  fenêtre (« Les bonus s'ouvrent quand ta routine du matin est finie — encore 2 tâches ») au lieu du
  catalogue.
- **Tests** : calcul du verrou (en cours de créneau, entre deux créneaux, avant le premier créneau,
  tâche décochée, créneau sans obligatoire, mode libre) et refus côté API.

## Non-objectifs

- Pas de verrou par bonus ni de bonus « mérités » par tâche.
- Pas de changement aux étoiles, aux récompenses ni à l'humeur de la mascotte.

## Laissé au constructeur

Nom exact des champs internes, emplacement des fonctions, style de la fenêtre de verrou en suivant
les fenêtres (« sheets ») existantes de la vue kiosk.
