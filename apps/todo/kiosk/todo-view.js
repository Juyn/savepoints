// Savepoints · Todo view for maison-kiosk.
// Served by the Savepoints server on the tablet (http://127.0.0.1:8081/kiosk/todo-view.js) and mounted
// into a page of the kiosk. No build step, no dependency besides the vendored QR code generator.
import { mascotSVG } from './mascot.js';

const POLL_MS = 5000;
const LONG_PRESS_MS = 800;
const STARS = ['', '★', '★★', '★★★'];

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
      <div class="sp-mascot"></div>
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
  let mascotName = null;
  let mascot3d = null;        // the real-time 3D Pompon, when WebGL is there
  let mascot3dLoading = null;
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

  // The 3D mascot needs WebGL; without it (or with ?mascot=svg) the SVG one stays.
  function webgl() {
    if (new URLSearchParams(location.search).get('mascot') === 'svg') return false;
    try { return !!document.createElement('canvas').getContext('webgl2'); } catch (e) { return false; }
  }
  function load3d(hue) {
    if (mascot3dLoading || !webgl()) return;
    mascot3dLoading = import('./mascot3d.js')
      .then(({ createMascot3D }) => {
        const box = $('.sp-mascot');
        box.innerHTML = '';
        box.classList.add('sp-3d');
        return createMascot3D(box, { hue, vendor: `${api}/vendor` });
      })
      .then((m) => { mascot3d = m; if (state) m.setMood(state.mood.mood, state.mood.energy); })
      .catch((e) => { console.warn('mascotte 3D indisponible, repli SVG', e); mascotName = null; $('.sp-mascot').classList.remove('sp-3d'); if (state) render(state); });
  }

  async function check(id) {
    render(await call(`/api/tasks/${id}/check`, 'POST'));
    celebrate();
  }

  async function uncheck(id) {
    render(await call(`/api/tasks/${id}/uncheck`, 'POST'));
  }

  // ------------------------------------------------------------ rendering

  function render(b) {
    state = b;
    const mood = b.mood;
    stage.dataset.mood = mood.mood;
    stage.style.setProperty('--energy', mood.energy);
    stage.style.setProperty('--hue-shift', `${(b.mascot.hue ?? 270) - 270}deg`);
    if (mascotName !== b.mascot.name) {
      mascotName = b.mascot.name;
      if (!mascot3dLoading) $('.sp-mascot').innerHTML = mascotSVG(esc(mascotName));
      $('.sp-name').textContent = mascotName;
      load3d(b.mascot.hue ?? 270);
    }
    if (mascot3d) {
      mascot3d.setMood(mood.mood, mood.energy);
      if (mascot3d.hue !== b.mascot.hue) { mascot3d.setHue(b.mascot.hue ?? 270); mascot3d.hue = b.mascot.hue; }
    }
    $('.sp-bubble').textContent = mood.reason;

    const active = b.slots.find((s) => s.status === 'active');
    if (active && active.key !== activeSlot) onSlotStart(active.key);
    activeSlot = active ? active.key : null;

    $('.sp-timeline').innerHTML = b.slots.map((s) => `
      <span class="sp-chip sp-${s.status}${s.total && s.done === s.total ? ' sp-complete' : ''}">
        ${esc(s.label)} <small>${s.start}</small>
        ${s.status !== 'upcoming' && s.total ? `<b>${s.done}/${s.total}</b>` : ''}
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
        ${shown.status === 'active' ? `<div class="sp-progress" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100"><span style="width:${pct}%"></span></div>` : ''}
        <ul class="sp-tasks">${shown.tasks.map((t) => taskItem(t, shown.status !== 'active')).join('')}</ul>`;
    }

    $('.sp-day').innerHTML = b.dayTasks.length
      ? `<h3 class="sp-subtitle">Dans la journée</h3><ul class="sp-tasks sp-small">${b.dayTasks.map((t) => taskItem(t, false)).join('')}</ul>`
      : '';
    if (sheet?.kind === 'bonus') renderBonus();
  }

  function taskItem(t, locked) {
    return `<li>
      <button type="button" class="sp-task${t.done ? ' sp-done' : ''}${t.mandatory ? '' : ' sp-optional'}"
        data-task="${t.id}" ${locked ? 'disabled' : ''} aria-pressed="${t.done}">
        <span class="sp-icon">${esc(t.icon)}</span>
        <span class="sp-label">${esc(t.title)}${t.steps ? `<small>${t.steps.length} étapes</small>` : ''}</span>
        <span class="sp-check" aria-hidden="true"></span>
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
        <p class="sp-hint">Choisis une mission pour faire plaisir à ${esc(mascotName)} !</p>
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

  let pressTimer = null;
  let longPressed = false;
  root.addEventListener('pointerdown', (e) => {
    const btn = e.target.closest('.sp-task.sp-done[data-task]');
    longPressed = false;
    if (!btn) return;
    pressTimer = setTimeout(() => { longPressed = true; uncheck(Number(btn.dataset.task)); }, LONG_PRESS_MS);
  });
  ['pointerup', 'pointerleave', 'pointercancel'].forEach((ev) => root.addEventListener(ev, () => clearTimeout(pressTimer)));

  root.addEventListener('click', (e) => {
    if (longPressed) { longPressed = false; return; }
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
    if (task && !task.classList.contains('sp-done')) {
      const t = findTask(Number(task.dataset.task));
      if (t.steps) return openSheet({ kind: 'steps', task: t, done: new Set() });
      return check(t.id);
    }
  });

  // ------------------------------------------------------------ celebration

  function bump() {
    stage.classList.remove('sp-bump');
    void stage.offsetWidth;
    stage.classList.add('sp-bump');
  }

  function celebrate() {
    if (mascot3d) mascot3d.celebrate(); else bump();
    const box = $('.sp-confetti');
    const colors = ['#ffc531', '#ff6b8a', '#5ec8ff', '#7ee081', '#b39dff'];
    box.innerHTML = Array.from({ length: 28 }, (_, i) => {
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
    destroy: () => { clearInterval(timer); mascot3d?.dispose(); },
  };
}
