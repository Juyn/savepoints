# Adding the Todo view to maison-kiosk

maison-kiosk (`~/maison-kiosk` on the tablet) is a vanilla JS app: a view is a
`<section class="page" id="…">` in `index.html`, a `<button data-go="…">` in the `#rail`, and
its id in the `PAGES` array of `app.js`. The Todo view follows the same pattern; its code is
served by the Savepoints server (`http://127.0.0.1:8081/kiosk/…`), so updating Savepoints never
requires touching the kiosk again.

Back up first: `cp -a ~/maison-kiosk ~/maison-kiosk.bak-$(date +%F)`.

## 1. `index.html`

Inside `<main>`, next to the other pages:

```html
<section class="page" id="todo"><div id="sp-todo" style="height:100%"></div></section>
```

In `#rail`, a button like the others (same markup and icon style as its neighbours):

```html
<button data-go="todo" aria-label="Todo"><!-- icon --></button>
```

Before `</body>`, after `app.js`:

```html
<script type="module">
  import { mount } from 'http://127.0.0.1:8081/kiosk/todo-view.js';
  window.spTodo = mount(document.getElementById('sp-todo'), {
    api: 'http://127.0.0.1:8081',
    // when a routine slot starts, show the todo
    onSlotStart: () => document.querySelector('[data-go="todo"]')?.click(),
  });
</script>
```

With several children, add one page per child and mount each one with its own number: `child: 2` next to
`api`. Without it, the view shows the first child. `GET /api/children` lists them.

## 2. `app.js`

- Add `'todo'` to `PAGES` (its place sets the swipe order).
- Idle return (after `idleHomeSec`, the app calls `go('home')`): while a slot is running and
  tasks remain, go back to the todo instead:

```js
go(window.spTodo?.homePage() || 'home');
```

The night overlay (`sleep`) stays as it is: the todo has no slot at night. The mascot draws all the
time while it exists, so tell the view when the overlay hides it: call `window.spTodo?.pause(true)`
where the overlay is shown and `window.spTodo?.pause(false)` where it is removed. (On another
page of the kiosk the view notices by itself and stops the mascot.)

Inside a `.page` section the view treats itself as hidden unless that section has the class `active`;
the mascot and the colour animation only run then.

## 3. Check

Reload the kiosk (`systemctl --user restart maison-kiosk` then restart cage, or reboot).
If Savepoints is down the view shows "Connexion perdue avec Savepoints…" and the rest of the
kiosk keeps working.

## Pairing a parent's phone

On the tablet, over SSH: `cd ~/savepoints/apps/todo/server && python3 -m savepoints_todo pair`.
A QR code shows on the Todo view for 10 minutes; scan it with the phone's camera.
