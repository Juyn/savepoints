// Savepoints · Todo view for maison-kiosk.
// Served by the Savepoints server on the tablet (http://127.0.0.1:8081/kiosk/todo-view.js) and mounted
// into a page of the kiosk. No build step; the vendored three.js (mascot) and QR code generator are
// the only dependencies.

const POLL_MS = 5000;
const UNDO_MS = 4000;      // how long a done task waits for the second touch that unchecks it
const SETTLE_MS = 700;    // a touch right after a check is a double tap, not a wish to undo
const STARS = ['', '★', '★★', '★★★'];
const CUE_MS = 4000;      // a reaction asked while the mascot was still loading is played if it is ready by then

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function loadScript(src) {
  return new Promise((ok, ko) => {
    const s = document.createElement('script');
    s.src = src; s.onload = ok; s.onerror = ko;
    document.head.append(s);
  });
}

export function mount(root, { api = 'http://127.0.0.1:8081', onSlotStart = () => {} } = {}) {
  const css = document.createElement('link');
  css.rel = 'stylesheet';
  css.href = `${api}/kiosk/todo-view.css`;
  document.head.append(css);

  root.classList.add('sp-root');
  root.innerHTML = `
    <div class="sp-stage" data-mood="neutral">
      <div class="sp-bubble" aria-live="polite"></div>
      <div class="sp-mascot"><img class="sp-still" alt="" src="${api}/kiosk/assets/pistache.webp"></div>
      <div class="sp-name"></div>
      <div class="sp-confetti" aria-hidden="true"></div>
    </div>
    <div class="sp-main">
      <nav class="sp-timeline" aria-label="Les moments de la journée"></nav>
      <section class="sp-slot"></section>
      <section class="sp-day"></section>
      <button class="sp-bonus-btn" type="button"><span>✨</span> Bonus</button>
    </div>
    <div class="sp-sheet" hidden></div>
    <div class="sp-pairing" hidden></div>`;

  const $ = (sel) => root.querySelector(sel);
  const stage = $('.sp-stage');
  let state = null;
  let activeSlot = null;
  let sheet = null; // { kind: 'bonus' } | { kind: 'steps', task, done:Set }

  // ------------------------------------------------------------ data

  async function call(path, method = 'GET') {
    const r = await fetch(api + path, { method, cache: 'no-store' });
    if (!r.ok) throw new Error(`${r.status} ${path}`);
    return r.json();
  }

  async function refresh() {
    try {
      render(await call('/api/board'));
      root.classList.remove('sp-offline');
    } catch (e) {
      root.classList.add('sp-offline');
    }
    pairing();
  }

  // ------------------------------------------------------------ mascot
  // Pistache (pistache.js) is the mascot the child chose. The module comes as is from its design
  // track: to update it, replace the file, do not edit it. It draws all the time once created, so
  // it only exists while someone can see it: not when the kiosk shows another page, not under the
  // night overlay (pause). Its picture stands in meanwhile, and for good where WebGL 2 is missing
  // (or with ?mascot=still).
  const box = $('.sp-mascot');
  let mascot = null;
  let mascotHue = null;
  let mascotLoading = false;
  let mascotBroken = new URLSearchParams(location.search).get('mascot') === 'still';
  let onScreen = true;
  let paused = false;
  let cue = null;           // { kind, at }

  const mascotWanted = () => onScreen && !paused && !mascotBroken && !!state;

  async function syncMascot() {
    if (!mascotWanted()) {
      if (mascot) { mascot.dispose(); mascot = null; box.classList.remove('sp-3d'); }
      return;
    }
    if (mascot || mascotLoading) return;
    mascotLoading = true;
    let made = null;
    try {
      const { createMascot } = await import('./pistache.js');
      mascotHue = state.mascot.hue;
      made = await createMascot(box, { hue: mascotHue, vendor: `${api}/vendor` });
    } catch (e) {
      console.warn('mascotte 3D indisponible, image fixe', e);
      mascotBroken = true;
    }
    mascotLoading = false;
    if (!made) return;
    if (!mascotWanted()) { made.dispose(); return; }     // hidden or paused while it was loading
    mascot = made;
    box.classList.add('sp-3d');
    mascot.setMood(state.mood.mood, state.mood.energy);
    if (cue && Date.now() - cue.at < CUE_MS) react(cue.kind);
    cue = null;
  }

  // What the mascot does about an event. The mood is always set first (render), then the reaction.
  function react(kind) {
    if (!mascot) { cue = { kind, at: Date.now() }; return; }
    if (kind === 'check') mascot.celebrate(false);
    else if (kind === 'all-done') mascot.celebrate(true);
    else mascot.react(kind);                             // 'bonus' | 'undo' | 'slot-start'
  }

  const seen = new IntersectionObserver(([entry]) => { onScreen = entry.isIntersecting; syncMascot(); });
  seen.observe(stage);

  // A routine is complete when all its mandatory tasks are done, whether its time has come or not.
  const routineOf = (id) => state.slots.find((s) => s.tasks.some((t) => t.id === id));
  const complete = (slot) => !!slot && slot.total > 0 && slot.done === slot.total;

  async function check(id) {
    const wasComplete = complete(routineOf(id));
    const bonus = state.bonusCatalog.some((t) => t.id === id);
    checkedAt = Date.now();
    render(await call(`/api/tasks/${id}/check`, 'POST'));
    checkedAt = Date.now();
    // a bonus makes her proud; the task that completes the routine gets the big party
    celebrate(bonus ? 'bonus' : complete(routineOf(id)) && !wasComplete ? 'all-done' : 'check');
  }

  async function uncheck(id) {
    disarm();
    render(await call(`/api/tasks/${id}/uncheck`, 'POST'));
    react('undo');
  }

  // Unchecking takes two touches: the first one turns the done task into a question ("Annuler ?"),
  // the second one, within a few seconds, unchecks it. Left alone, the task goes back to done.
  let armed = null;         // id of the done task that is asking
  let armTimer = null;
  let checkedAt = 0;

  function arm(id) {
    clearTimeout(armTimer);
    armed = id;
    armTimer = setTimeout(() => { armed = null; render(state); }, UNDO_MS);
    render(state);
  }

  function disarm() {
    clearTimeout(armTimer);
    armed = null;
  }

  // ------------------------------------------------------------ rendering

  let first = true;         // the first board after loading: a slot already running is not "starting"
  function render(b) {
    state = b;
    const mood = b.mood;
    stage.dataset.mood = mood.mood;
    stage.style.setProperty('--energy', mood.energy);
    $('.sp-name').textContent = b.mascot.name;
    if (mascot) {
      mascot.setMood(mood.mood, mood.energy);
      if (mascotHue !== b.mascot.hue) { mascotHue = b.mascot.hue; mascot.setHue(mascotHue); }
    } else syncMascot();
    $('.sp-bubble').textContent = mood.reason;

    const active = b.slots.find((s) => s.status === 'active');
    if (active && active.key !== activeSlot) {
      onSlotStart(active.key);
      if (!first) react('slot-start');                         // a routine begins while the tablet is on
    }
    first = false;
    activeSlot = active ? active.key : null;

    $('.sp-timeline').innerHTML = b.slots.map((s) => `
      <span class="sp-chip sp-${s.status}${s.total && s.done === s.total ? ' sp-complete' : ''}">
        ${esc(s.label)} <small>${s.start}</small>
        ${s.total && (s.status !== 'upcoming' || s.done) ? `<b>${s.done}/${s.total}</b>` : ''}
      </span>`).join('');

    const shown = active
      || b.slots.find((s) => s.status === 'upcoming')
      || null;
    const slotEl = $('.sp-slot');
    if (!shown) {
      slotEl.innerHTML = `<h2 class="sp-title">C'est fini pour aujourd'hui 🌙</h2>`;
    } else {
      const pct = shown.total ? Math.round((100 * shown.done) / shown.total) : 100;
      slotEl.innerHTML = `
        <header class="sp-head">
          <h2 class="sp-title">${shown.status === 'active' ? '' : '<span class="sp-next">Bientôt · </span>'}${esc(shown.label)}</h2>
          <span class="sp-hours">${shown.start} – ${shown.end}</span>
        </header>
        <div class="sp-progress" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100"><span style="width:${pct}%"></span></div>
        <ul class="sp-tasks">${shown.tasks.map(taskItem).join('')}</ul>`;
    }

    $('.sp-day').innerHTML = b.dayTasks.length
      ? `<h3 class="sp-subtitle">Dans la journée</h3><ul class="sp-tasks sp-small">${b.dayTasks.map(taskItem).join('')}</ul>`
      : '';
    if (sheet?.kind === 'bonus') renderBonus();
  }

  // The next routine can be done ahead of its time: its tasks are never locked.
  function taskItem(t) {
    const asking = t.done && t.id === armed;
    const note = asking ? 'Touche encore pour décocher' : t.steps ? `${t.steps.length} étapes` : '';
    return `<li>
      <button type="button" class="sp-task${t.done ? ' sp-done' : ''}${asking ? ' sp-undo' : ''}${t.mandatory ? '' : ' sp-optional'}"
        data-task="${t.id}" aria-pressed="${t.done}">
        <span class="sp-icon">${esc(t.icon)}</span>
        <span class="sp-label">${esc(t.title)}${note ? `<small>${note}</small>` : ''}</span>
        ${asking ? '<span class="sp-ask">Annuler ?</span>' : '<span class="sp-check" aria-hidden="true"></span>'}
      </button></li>`;
  }

  function findTask(id) {
    const all = [...state.slots.flatMap((s) => s.tasks), ...state.dayTasks];
    return all.find((t) => t.id === id) || state.bonusCatalog.find((t) => t.id === id);
  }

  // ------------------------------------------------------------ sheets: bonus catalog and steps

  function openSheet(s) {
    sheet = s;
    const el = $('.sp-sheet');
    el.hidden = false;
    if (s.kind === 'bonus') renderBonus();
    else renderSteps();
  }

  function closeSheet() {
    sheet = null;
    $('.sp-sheet').hidden = true;
  }

  function renderBonus() {
    const done = new Map();
    for (const d of state.bonusDone) done.set(d.taskId, (done.get(d.taskId) || 0) + 1);
    $('.sp-sheet').innerHTML = `
      <div class="sp-sheet-box">
        <header class="sp-head"><h2 class="sp-title">✨ Tâches bonus</h2>
          <button type="button" class="sp-close" aria-label="Fermer">✕</button></header>
        <p class="sp-hint">Choisis une mission pour faire plaisir à ${esc(state.mascot.name)} !</p>
        <div class="sp-bonus-grid">${state.bonusCatalog.map((t) => `
          <button type="button" class="sp-bonus" data-bonus="${t.id}">
            <span class="sp-icon">${esc(t.icon)}</span>
            <span class="sp-label">${esc(t.title)}</span>
            <span class="sp-stars" aria-label="effort ${t.effort} sur 3">${STARS[t.effort]}</span>
            ${done.get(t.id) ? `<span class="sp-badge">✓ ${done.get(t.id)}</span>` : ''}
          </button>`).join('')}
        </div>
      </div>`;
  }

  function renderSteps() {
    const t = sheet.task;
    $('.sp-sheet').innerHTML = `
      <div class="sp-sheet-box sp-steps-box">
        <header class="sp-head"><h2 class="sp-title">${esc(t.icon)} ${esc(t.title)}</h2>
          <button type="button" class="sp-close" aria-label="Fermer">✕</button></header>
        <ul class="sp-tasks">${t.steps.map((s, i) => `<li>
          <button type="button" class="sp-task${sheet.done.has(i) ? ' sp-done' : ''}" data-step="${i}">
            <span class="sp-icon">${i + 1}</span><span class="sp-label">${esc(s)}</span><span class="sp-check"></span>
          </button></li>`).join('')}</ul>
      </div>`;
  }

  // ------------------------------------------------------------ interactions

  root.addEventListener('click', (e) => {
    if (e.target.closest('.sp-qr-close') || e.target.classList.contains('sp-pairing')) {
      const el = $('.sp-pairing');
      qrDismissed = el.dataset.url;
      el.hidden = true;
      el.dataset.url = '';
      return;
    }
    const close = e.target.closest('.sp-close');
    if (close || e.target.classList.contains('sp-sheet')) return closeSheet();
    if (e.target.closest('.sp-bonus-btn')) return openSheet({ kind: 'bonus' });

    const bonus = e.target.closest('[data-bonus]');
    if (bonus) {
      const t = findTask(Number(bonus.dataset.bonus));
      if (t.steps) return openSheet({ kind: 'steps', task: t, done: new Set() });
      closeSheet();
      return check(t.id);
    }
    const step = e.target.closest('[data-step]');
    if (step) {
      sheet.done.add(Number(step.dataset.step));
      if (sheet.done.size === sheet.task.steps.length) {
        const id = sheet.task.id;
        closeSheet();
        return check(id);
      }
      bump();
      return renderSteps();
    }
    const task = e.target.closest('.sp-task[data-task]');
    if (!task) return;
    const t = findTask(Number(task.dataset.task));
    if (t.done) {
      if (armed === t.id) return uncheck(t.id);
      if (Date.now() - checkedAt > SETTLE_MS) arm(t.id);
      return;
    }
    if (t.steps) return openSheet({ kind: 'steps', task: t, done: new Set() });
    return check(t.id);
  });

  // ------------------------------------------------------------ celebration

  function bump() {
    stage.classList.remove('sp-bump');
    void stage.offsetWidth;
    stage.classList.add('sp-bump');
  }

  function celebrate(kind) {
    if (mascot) react(kind); else bump();
    const colors = ['#ffc531', '#ff6b8a', '#5ec8ff', '#7ee081', '#b39dff'];
    $('.sp-confetti').innerHTML = Array.from({ length: 28 }, (_, i) => {
      const x = (Math.random() * 2 - 1) * 260;
      const y = -120 - Math.random() * 260;
      const r = Math.random() * 720 - 360;
      return `<i style="--x:${x}px;--y:${y}px;--r:${r}deg;background:${colors[i % colors.length]};animation-delay:${Math.random() * 120}ms"></i>`;
    }).join('');
    stage.classList.remove('sp-party');
    void stage.offsetWidth;
    stage.classList.add('sp-party');
  }

  // ------------------------------------------------------------ pairing QR (shown after `savepoints_todo pair`)

  let qrReady = null;
  let qrDismissed = null; // url the user closed: not shown again
  async function pairing() {
    let p = null;
    try { p = await call('/api/pairing/kiosk'); } catch (e) { /* ignore */ }
    const el = $('.sp-pairing');
    if (!p || p.url === qrDismissed) { el.hidden = true; el.dataset.url = ''; return; }
    if (el.dataset.url === p.url) return;
    qrReady = qrReady || loadScript(`${api}/vendor/qrcode.js`);
    await qrReady;
    const qr = window.qrcode(0, 'M');
    qr.addData(p.url);
    qr.make();
    el.dataset.url = p.url;
    el.innerHTML = `<div class="sp-sheet-box sp-qr"><header class="sp-head"><h2 class="sp-title">Ajouter un téléphone parent</h2>
      <button type="button" class="sp-close sp-qr-close" aria-label="Fermer">✕</button></header>
      ${qr.createSvgTag({ cellSize: 8, margin: 2, scalable: true })}
      <p class="sp-hint">Scanne avec l'appareil photo du téléphone. Valable 10 minutes, une seule fois.</p></div>`;
    el.hidden = false;
  }

  refresh();
  const timer = setInterval(refresh, POLL_MS);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });

  return {
    refresh,
    // The kiosk's idle timer can ask where to go back: the todo while a slot runs.
    homePage: () => (activeSlot && state?.mood.mood === 'encourage' ? 'todo' : null),
    // The kiosk's night overlay hides everything: pause(true) while it is up, pause(false) after.
    pause: (on) => { paused = !!on; syncMascot(); },
    destroy: () => { clearInterval(timer); disarm(); seen.disconnect(); mascot?.dispose(); mascot = null; },
  };
}
