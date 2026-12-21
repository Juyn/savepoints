// Savepoints · Todo view for maison-kiosk.
// Served by the Savepoints server on the tablet (http://127.0.0.1:8081/kiosk/todo-view.js) and mounted
// into a page of the kiosk. No build step; the vendored three.js (mascot) and QR code generator are
// the only dependencies.

const POLL_MS = 5000;
const UNDO_MS = 4000;      // how long a done task waits for the second touch that unchecks it
const SETTLE_MS = 700;    // a touch right after a check is a double tap, not a wish to undo
const STARS = ['', '★', '★★', '★★★'];
const CUE_MS = 4000;      // a reaction asked while the mascot was still loading is played if it is ready by then
const COLOUR_STEP_MS = 50; // ~20 updates/s is plenty for a hue that eases over seconds, and keeps the weak tablet's renderer free

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function loadScript(src) {
  return new Promise((ok, ko) => {
    const s = document.createElement('script');
    s.src = src; s.onload = ok; s.onerror = ko;
    document.head.append(s);
  });
}

export function mount(root, { api = 'http://127.0.0.1:8081', child = 1, onSlotStart = () => {} } = {}) {
  const css = document.createElement('link');
  css.rel = 'stylesheet';
  css.href = `${api}/kiosk/todo-view.css`;
  document.head.append(css);

  root.classList.add('sp-root');
  root.innerHTML = `
    <div class="sp-main">
      <nav class="sp-timeline" aria-label="Les moments de la journée"></nav>
      <section class="sp-slot"></section>
      <section class="sp-day"></section>
      <button class="sp-bonus-btn" type="button"><span>✨</span> Bonus</button>
    </div>
    <div class="sp-stage" data-mood="neutral" data-moment="jour">
      <div class="sp-scene" aria-hidden="true">
        <div class="sp-sky"></div>
        <div class="sp-stars">${'<i></i>'.repeat(14)}</div>
        <div class="sp-sun"></div>
        <div class="sp-moon"></div>
        <div class="sp-cloud sp-c1"></div><div class="sp-cloud sp-c2"></div><div class="sp-cloud sp-c3"></div>
        <div class="sp-hill sp-h1"></div><div class="sp-hill sp-h2"></div>
        <div class="sp-ground"></div>
        <span class="sp-deco sp-tree">🌳</span><span class="sp-deco sp-tree2">🌲</span>
        <div class="sp-glow">${'<i></i>'.repeat(6)}</div>
        <div class="sp-garden"></div>
        <div class="sp-walkzone"></div>
      </div>
      <div class="sp-bubble" aria-live="polite"></div>
      <div class="sp-zzz" aria-hidden="true"><i>z</i><i>z</i><i>Z</i></div>
      <div class="sp-aura" aria-hidden="true"></div>
      <div class="sp-mascot"><img class="sp-still" alt="" src="${api}/kiosk/assets/pistache.webp"></div>
      <div class="sp-visitors" aria-hidden="true"></div>
      <div class="sp-name"></div>
      <div class="sp-jar" aria-label="Cagnotte d'étoiles"><span class="sp-jar-star" aria-hidden="true">⭐</span><b class="sp-jar-n">0</b></div>
      <div class="sp-confetti" aria-hidden="true"></div>
    </div>
    <div class="sp-sheet" hidden></div>
    <div class="sp-pairing" hidden></div>`;

  const $ = (sel) => root.querySelector(sel);
  const stage = $('.sp-stage');
  let state = null;
  let activeSlot = null;
  let sheet = null; // { kind: 'bonus' } | { kind: 'locked' } | { kind: 'night' } | { kind: 'confirm', task } | { kind: 'steps', task, done:Set }
  let nightOpen = false;   // unlocked by the PIN; relocks after NIGHT_IDLE_MS without a touch
  let nightTimer = null;
  let nightPin = '';
  let nightBusy = false;
  let flying = 0;   // stars on their way to the jar: the counter catches up as each one lands

  // ------------------------------------------------------------ data

  async function call(path, method = 'GET') {
    const r = await fetch(`${api}${path}?child=${child}`, { method, cache: 'no-store' });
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
  const colourWanted = () => onScreen && !paused;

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
    strolling = null;
    if (wakePending) {                                   // the screen comes on in the morning: she was asleep
      wakePending = false;
      mascot.setMood('sleep', 0);
      setTimeout(() => { if (mascot && state) { wakeUp(); render(state); } }, WAKE_DELAY_MS);
    } else mascot.setMood(...moodNow());
    syncStroll();
    colourLoop();
    if (cue && Date.now() - cue.at < CUE_MS) react(cue.kind);
    cue = null;
  }

  // Her strolls along the floor band. The module only walks when she is neutral or content (between
  // routines, or once one is done); during a routine she stays by the list. Its walk is scheduled once
  // per setIdle(true), and every spontaneous gesture pushes it back, so it is asked again now and then.
  const STROLL_MS = 45000;
  let strolling = null;
  const strollWanted = () => !!state && ['neutral', 'content'].includes(moodNow()[0]);
  function syncStroll() {
    if (!mascot) return;
    const want = strollWanted();
    if (want === strolling) return;
    strolling = want;
    if (want) stroll();
    else mascot.setIdle(false);
  }
  setInterval(() => { if (mascot && strolling) stroll(); }, STROLL_MS);

  // A stroll is a visit to one of her plants: the walk zone runs from her spot to that plant, so the
  // module (which walks to the side with room) takes her there, looks around, and brings her back.
  function stroll() {
    const plants = [...root.querySelectorAll('.sp-plant')];
    const zone = $('.sp-walkzone');
    if (!plants.length) { mascot.setIdle(true, stage); return; }
    const x = parseFloat(plants[Math.floor(Math.random() * plants.length)].style.left);
    zone.style.left = `${Math.min(x, 50) - (x < 50 ? 4 : 0)}%`;
    zone.style.right = `${100 - Math.max(x, 50) - (x > 50 ? 4 : 0)}%`;
    mascot.setIdle(true, zone);
  }

  // Her day. She sleeps at night (from 20 min after the last routine of the day until 20 min before
  // the first one) and naps after lunch when no routine is running and nothing is on her mind. A touch
  // wakes her for a little while; so does a checked task. In the morning she wakes up stretching, and if
  // the screen was off then, she does it when it comes back on.
  const NAP = [13.5, 15];
  const WOKEN_MS = 30000;
  const WAKE_DELAY_MS = 2500;
  const LINES = {
    asleep: ['Zzz… 💤', 'Zzz… je rêve de nuages en guimauve…', 'Chut… je fais dodo. Zzz…'],
    woken: ['Hein ? Oh, coucou toi !', 'Je faisais un petit somme… Coucou !'],
    wakeup: ['Ouaaah… Bonjour ! Bien dormi ?', "Bonjour ! Je m'étire… et c'est parti !"],
  };
  let wokenUntil = 0;
  let wokenTimer = null;
  let lastRest;             // undefined until the first board
  let wakePending = false;
  let asleepLine = '';
  const minutes = (hhmm) => { const [h, m] = hhmm.split(':').map(Number); return h * 60 + m; };

  function rest(b) {
    if (b.slots.some((s) => s.status === 'active')) return null;
    const d = new Date(b.now);
    const now = d.getHours() * 60 + d.getMinutes();
    const first = b.slots.length ? Math.min(...b.slots.map((s) => minutes(s.start))) : 390;
    const last = b.slots.length ? Math.max(...b.slots.map((s) => minutes(s.end))) : 1230;
    if (now >= last + 20 || now < first - 20) return 'nuit';
    if (now >= NAP[0] * 60 && now < NAP[1] * 60 && ['neutral', 'content'].includes(b.mood.mood)) return 'sieste';
    return null;
  }
  const asleep = () => !!state && !!rest(state) && Date.now() > wokenUntil;
  const moodNow = () => (asleep() ? ['sleep', 0] : [state.mood.mood, state.mood.energy]);
  const pick = (key) => {
    const lines = (state && state.cheers && state.cheers[key] && state.cheers[key].length && state.cheers[key]) || LINES[key] || [];
    return lines[Math.floor(Math.random() * lines.length)] || '';
  };
  function bubbleText() {
    if (!asleep()) return state.mood.line || state.mood.reason;
    if (!asleepLine) asleepLine = pick('asleep');
    return asleepLine;
  }
  function wake() {                                      // a touch, or a checked task, while she sleeps
    if (!asleep()) return;
    wokenUntil = Date.now() + WOKEN_MS;
    clearTimeout(wokenTimer);
    wokenTimer = setTimeout(() => { asleepLine = ''; if (state) render(state); }, WOKEN_MS + 50);
    render(state);
    say(pick('woken'));
  }
  function wakeUp() { say(pick('wakeup')); }
  stage.addEventListener('pointerdown', wake);

  // Visitors: now and then, between routines, a little animal crosses her world, slowly, one at a
  // time: a butterfly or a bird by day, a snail in the grass, an owl on the tree or a hedgehog at
  // night. Touching one makes it hop and Pistache greets it. Nothing comes during a routine.
  const VISIT_EVERY = [80000, 160000];
  const VISITORS = {
    papillon: { icon: '🦋', when: ['aube', 'jour', 'goûter'], ms: 24000, say: 'Oh, un papillon ! Bonjour toi !' },
    oiseau: { icon: '🐦', when: ['aube', 'jour', 'goûter', 'crépuscule'], ms: 15000, say: 'Cui-cui ! Il chante mieux que moi !' },
    escargot: { icon: '🐌', when: ['jour', 'goûter'], ms: 45000, say: "Prends ton temps, monsieur l'escargot !" },
    coccinelle: { icon: '🐞', when: ['jour', 'goûter'], ms: 26000, say: 'Une coccinelle ! Ça porte bonheur !' },
    hibou: { icon: '🦉', when: ['crépuscule', 'nuit'], ms: 30000, say: 'Hou-hou ! Bonsoir, le hibou !' },
    herisson: { icon: '🦔', when: ['crépuscule', 'nuit'], ms: 36000, say: 'Un hérisson ! Tout piquant mais tout mignon !' },
  };
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  let visitTimer = null;
  function planVisit() {
    clearTimeout(visitTimer);
    visitTimer = setTimeout(visit, VISIT_EVERY[0] + Math.random() * (VISIT_EVERY[1] - VISIT_EVERY[0]));
  }
  function visit(name) {
    planVisit();
    const layer = $('.sp-visitors');
    const busy = !state || state.slots.some((s) => s.status === 'active') || !onScreen || paused;
    if (!name && (busy || calm.matches || layer.childElementCount)) return;
    const moment = stage.dataset.moment;
    const names = Object.keys(VISITORS).filter((n) => VISITORS[n].when.includes(moment));
    name = name || names[Math.floor(Math.random() * names.length)];
    const v = VISITORS[name];
    if (!v) return;
    const el = document.createElement('span');
    el.className = `sp-visitor sp-v-${name}`;
    el.innerHTML = `<i>${v.icon}</i>`;
    layer.append(el);
    const ltr = Math.random() < 0.5;
    const from = ltr ? -8 : 108, to = ltr ? 108 : -8;
    const x = (f) => `${from + (to - from) * f}%`;
    let frames;
    if (name === 'papillon') {                            // wavy flight across the middle
      frames = [0, .2, .4, .6, .8, 1].map((f, i) => ({ left: x(f), bottom: `${40 + (i % 2 ? 12 : 0) + 6 * Math.sin(f * 7)}%` }));
    } else if (name === 'oiseau') {                       // straight across the sky
      frames = [{ left: x(0), bottom: '78%' }, { left: x(.5), bottom: '84%' }, { left: x(1), bottom: '76%' }];
    } else if (name === 'hibou') {                        // lands on the tree, stays a while, leaves
      frames = [{ left: '7.5%', bottom: '35%', opacity: 0 }, { left: '7.5%', bottom: '35%', opacity: 1, offset: .1 },
        { left: '7.5%', bottom: '35%', opacity: 1, offset: .9 }, { left: '7.5%', bottom: '35%', opacity: 0 }];
    } else {                                              // crawls through part of the grass and back out
      const a = ltr ? -6 : 106, b = ltr ? 34 + Math.random() * 20 : 66 - Math.random() * 20;
      frames = [{ left: `${a}%`, bottom: '13%' }, { left: `${b}%`, bottom: '13%', offset: .45 },
        { left: `${b}%`, bottom: '13%', offset: .55 }, { left: `${a}%`, bottom: '13%' }];
      el.classList.add(ltr ? 'sp-ltr' : 'sp-rtl');
      el.animate([{ transform: `scaleX(${ltr ? -1 : 1})` }, { transform: `scaleX(${ltr ? -1 : 1})`, offset: .5 },
        { transform: `scaleX(${ltr ? 1 : -1})`, offset: .5001 }, { transform: `scaleX(${ltr ? 1 : -1})` }], { duration: v.ms });
    }
    if (name === 'papillon' || name === 'oiseau') el.style.transform = `scaleX(${ltr ? -1 : 1})`;
    const run = el.animate(frames, { duration: v.ms, easing: 'linear', fill: 'forwards' });
    run.onfinish = () => el.remove();
    el.addEventListener('pointerdown', (e) => {
      e.stopPropagation();
      const i = el.firstElementChild;
      i.animate([{ transform: 'translateY(0)' }, { transform: 'translateY(-28px)' }, { transform: 'translateY(0)' }],
        { duration: 500, easing: 'cubic-bezier(.3,1.6,.5,1)' });
      wake();
      say(v.say);
    });
  }
  planVisit();

  // Her colour. Her base colour is the parents' choice, or a surprise colour that changes every hour
  // (the server picks it, so every screen agrees). When she is happy she turns rainbow: her colour
  // sweeps through the whole wheel and a rainbow aura turns behind her. The happier, the wider, faster
  // and brighter: a little shimmer when encouraged and nearly done, more when content, full rainbow
  // in joy. A checked task, a bonus or a finished routine adds a burst that fades in a few seconds.
  // Changes ease in and out over about two seconds, so nothing jumps. The loop only runs while the view
  // is visible and not paused (night overlay), and draws at most every COLOUR_STEP_MS.
  let joyLevel = 0;         // eased, 0..1
  let burst = 0;            // decays to 0
  let sweep = 0;            // phase of the colour sweep, radians
  let colourFrame = 0;
  let colourAt = 0;
  function joyTarget() {
    if (!state) return 0;
    const [m, e] = moodNow();
    if (m === 'joy') return 0.6 + 0.4 * e;
    if (m === 'content') return 0.25 + 0.25 * e;
    if (m === 'encourage' && e >= 0.6) return 0.25 * (e - 0.6) / 0.4;
    return 0;
  }
  function applyHue(h) {
    h = ((Math.round(h) % 360) + 360) % 360;
    if (mascot) mascot.setHue(h);
    stage.style.setProperty('--hue-shift', `${h - 174}deg`);   // her picture is drawn at hue 174
  }
  function colourLoop() {
    if (colourFrame || !colourWanted()) return;
    colourAt = performance.now();
    colourFrame = requestAnimationFrame(colourTick);
  }
  function colourTick(t) {
    if (!colourWanted()) {                             // hidden or paused: stop drawing, resume where she was
      colourFrame = 0;
      stage.classList.remove('sp-rainbow');
      return;
    }
    if (t - colourAt < COLOUR_STEP_MS) { colourFrame = requestAnimationFrame(colourTick); return; }
    const dt = Math.min(0.1, (t - colourAt) / 1000);
    colourAt = t;
    burst = Math.max(0, burst - dt / 4);
    const target = Math.min(1, joyTarget() + burst);
    joyLevel += (target - joyLevel) * Math.min(1, dt * 1.5);
    const base = state ? state.mascot.hue : 174;
    if (calm.matches) { joyLevel = 0; }
    sweep += dt * (0.4 + 1.6 * joyLevel);
    applyHue(base + 180 * joyLevel * (1 - Math.cos(sweep)));
    stage.style.setProperty('--joy', joyLevel.toFixed(3));
    stage.classList.toggle('sp-rainbow', joyLevel > 0.005);
    if (target < 0.005 && joyLevel < 0.005) {          // back at rest: stop drawing, keep the base colour
      joyLevel = 0; sweep = 0; applyHue(base); stage.style.setProperty('--joy', '0'); stage.classList.remove('sp-rainbow');
      colourFrame = 0;
      return;
    }
    colourFrame = requestAnimationFrame(colourTick);
  }

  // Her garden: one plant per routine of the day, left to right in time order. It grows with each
  // task of its routine and blooms when the routine is complete. A forgotten task never wilts it.
  const PLANT_X = { 1: [20], 2: [18, 80], 3: [16, 29, 80], 4: [15, 28, 72, 85], 5: [14, 26, 74, 86, 38] };
  const FLOWERS = ['🌻', '🌷', '🌸', '🌼', '🪷'];
  let grown = {};
  function renderGarden(slots) {
    const xs = PLANT_X[Math.min(slots.length, 5)] || [];
    const html = slots.slice(0, 5).map((s, i) => {
      const ratio = s.total ? s.done / s.total : 0;
      const stage_ = ratio >= 1 ? 3 : ratio >= 0.5 ? 2 : ratio > 0 ? 1 : 0;
      const icon = stage_ === 3 ? FLOWERS[i % FLOWERS.length] : stage_ === 2 ? '🌿' : stage_ === 1 ? '🌱' : '';
      const pop = grown[s.key] !== undefined && grown[s.key] < stage_ ? ' sp-grow' : '';
      grown[s.key] = stage_;
      return `<div class="sp-plant sp-g${stage_}${pop}" style="left:${xs[i]}%">
        <span class="sp-plant-icon">${icon}</span><span class="sp-mound"></span><span class="sp-tag">${esc(s.label)}</span></div>`;
    }).join('');
    $('.sp-garden').innerHTML = html;
  }

  // What she says about an event, for a few seconds: one of the lines her voice wrote for it, if any.
  const CHEER_MS = 5000;
  let cheerUntil = 0;
  let cheerTimer = null;
  function cheer(kind) {
    const key = { 'all-done': 'party', 'slot-start': 'slot_start' }[kind] || kind;
    const lines = (state && state.cheers && state.cheers[key]) || [];
    if (lines.length) say(lines[Math.floor(Math.random() * lines.length)]);
  }
  function say(text) {
    if (!text) return;
    $('.sp-bubble').textContent = text;
    cheerUntil = Date.now() + CHEER_MS;
    clearTimeout(cheerTimer);
    cheerTimer = setTimeout(() => { cheerUntil = 0; if (state) $('.sp-bubble').textContent = bubbleText(); }, CHEER_MS);
  }

  // Her surroundings follow the time of day (the server's clock): dawn, day, afternoon, dusk, night.
  // The sun crosses the sky from 6:00 to 20:00. Slow drifting clouds are the only motion.
  function setScene(iso) {
    const d = new Date(iso);
    const h = d.getHours() + d.getMinutes() / 60;
    const moment = h < 6 || h >= 20 ? 'nuit' : h < 8.5 ? 'aube' : h < 16.5 ? 'jour' : h < 18.5 ? 'goûter' : 'crépuscule';
    stage.dataset.moment = moment;
    const p = Math.min(1, Math.max(0, (h - 6) / 14));
    stage.style.setProperty('--sun-x', `${8 + 84 * p}%`);
    stage.style.setProperty('--sun-y', `${60 - 40 * Math.sin(Math.PI * p)}%`);
  }

  // What the mascot does about an event. The mood is always set first (render), then the reaction.
  function react(kind) {
    if (!mascot) { cue = { kind, at: Date.now() }; return; }
    if (kind === 'check') mascot.celebrate(false);
    else if (kind === 'all-done') mascot.celebrate(true);
    else mascot.react(kind);                             // 'bonus' | 'undo' | 'slot-start'
  }

  // The kiosk hides pages with opacity, not by moving them out of the viewport, so intersection
  // alone says "visible" on every page: inside a kiosk `.page`, the page must also be `active`.
  const page = root.closest('.page');
  let intersecting = true;
  let applied;                                           // last onScreen acted on (undefined = never)
  const updateOnScreen = () => {
    onScreen = intersecting && (!page || page.classList.contains('active'));
    if (onScreen === applied) return;
    applied = onScreen;
    syncMascot();
    colourLoop();
    root.classList.toggle('sp-hidden', !colourWanted());
  };
  const seen = new IntersectionObserver(([entry]) => {
    intersecting = entry.isIntersecting;
    updateOnScreen();
  });
  seen.observe(stage);
  const pageWatch = page ? new MutationObserver(updateOnScreen) : null;
  pageWatch?.observe(page, { attributes: true, attributeFilter: ['class'] });

  // A routine is complete when all its mandatory tasks are done, whether its time has come or not.
  const routineOf = (id) => state.slots.find((s) => s.tasks.some((t) => t.id === id));
  const complete = (slot) => !!slot && slot.total > 0 && slot.done === slot.total;

  async function check(id) {
    wake();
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
    cheer('undo');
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
    const r = rest(b);
    if (lastRest === 'nuit' && !r) {                      // morning: time to get up
      wokenUntil = 0;
      if (mascot) setTimeout(wakeUp, 300); else wakePending = new Date(b.now).getHours() < 12;
    }
    if (!r) asleepLine = '';
    lastRest = r;
    const [shownMood, shownEnergy] = moodNow();
    stage.dataset.mood = shownMood;
    stage.style.setProperty('--energy', shownEnergy);
    $('.sp-name').textContent = b.mascot.name;
    $('.sp-jar-n').textContent = Math.max(0, (b.stars || 0) - flying);
    if (mascot) {
      mascot.setMood(shownMood, shownEnergy);
      syncStroll();
    } else syncMascot();
    colourLoop();
    if (Date.now() > cheerUntil) $('.sp-bubble').textContent = bubbleText();
    setScene(b.now);
    renderGarden(b.slots);

    const active = b.slots.find((s) => s.status === 'active');
    if (active && active.key !== activeSlot) {
      onSlotStart(active.key);
      if (!first) { react('slot-start'); cheer('slot-start'); }                         // a routine begins while the tablet is on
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
    const lockBtn = $('.sp-bonus-btn');
    lockBtn.classList.toggle('sp-locked', !!b.bonusLock);
    lockBtn.innerHTML = `<span>${b.bonusLock ? '🔒' : '✨'}</span> Bonus`;
    syncSheet();
  }

  // A bonus sheet (catalog or confirmation of a catalog task) turns into the lock notice when the lock
  // appears, and the notice turns back into the catalog when it falls. Routine-task sheets are left alone.
  function syncSheet() {
    if (!state.nightLock) {
      nightOpen = false;
      clearTimeout(nightTimer);
      if (sheet?.kind === 'night') closeSheet();
    } else if (!nightOpen && sheet && sheet.kind !== 'night') {
      openSheet({ kind: 'night' });
    }
    if (!sheet) return;
    if (sheet.kind === 'night') return;                  // keep the digits typed so far
    const isBonusSheet = sheet.kind === 'bonus'
      || (sheet.kind === 'confirm' && state.bonusCatalog.some((t) => t.id === sheet.task?.id));
    if (state.bonusLock && isBonusSheet) openSheet({ kind: 'locked' });
    else if (!state.bonusLock && sheet.kind === 'locked') openSheet({ kind: 'bonus' });
    else if (sheet.kind === 'bonus') renderBonus();
    else if (sheet.kind === 'locked') renderLocked();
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
    else if (s.kind === 'locked') renderLocked();
    else if (s.kind === 'night') renderNight();
    else if (s.kind === 'confirm') renderConfirm();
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
        <p class="sp-hint">Choisis une mission, fais-la, puis reviens la valider pour gagner ses étoiles.
          Ta cagnotte : <b>${state.stars || 0} ⭐</b></p>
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

  function renderLocked() {
    const { label, remaining } = state.bonusLock;
    $('.sp-sheet').innerHTML = `
      <div class="sp-sheet-box">
        <header class="sp-head"><h2 class="sp-title">🔒 Les bonus attendent</h2>
          <button type="button" class="sp-close" aria-label="Fermer">✕</button></header>
        <p class="sp-hint">Les bonus s'ouvrent quand ta routine « ${esc(label)} » est finie.
          Encore <b>${remaining} tâche${remaining > 1 ? 's' : ''}</b> !</p>
      </div>`;
  }

  // ------------------------------------------------------------ night lock

  const NIGHT_IDLE_MS = 300000;

  function armNightTimer() {
    clearTimeout(nightTimer);
    nightTimer = setTimeout(() => { nightOpen = false; }, NIGHT_IDLE_MS);
  }

  function renderNight() {
    nightPin = '';
    nightBusy = false;
    const keys = ['1', '2', '3', '4', '5', '6', '7', '8', '9', 'clear', '0', 'back'];
    const label = { clear: '✕', back: '⌫' };
    const aria = { clear: 'effacer', back: 'effacer le dernier chiffre' };
    $('.sp-sheet').innerHTML = `
      <div class="sp-sheet-box sp-night">
        <header class="sp-head"><h2 class="sp-title">😴 Pistache est en train de faire dodo…</h2>
          <button type="button" class="sp-close" aria-label="Fermer">✕</button></header>
        <p class="sp-hint">laissons-la dormir !</p>
        <div class="sp-pin-dots" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
        <p class="sp-night-msg" role="status"></p>
        <div class="sp-keypad">${keys.map((k) => `
          <button type="button" class="sp-key" data-key="${k}"${aria[k] ? ` aria-label="${aria[k]}"` : ''}>${label[k] || k}</button>`).join('')}
        </div>
      </div>`;
  }

  function paintPin() {
    $('.sp-pin-dots').querySelectorAll('i').forEach((d, i) => d.classList.toggle('sp-on', i < nightPin.length));
  }

  async function nightKey(k) {
    if (nightBusy || sheet?.kind !== 'night') return;
    const msg = $('.sp-night-msg');
    msg.textContent = '';
    if (k === 'clear') nightPin = '';
    else if (k === 'back') nightPin = nightPin.slice(0, -1);
    else if (nightPin.length < 4) nightPin += k;
    paintPin();
    if (nightPin.length < 4) return;

    nightBusy = true;
    let status = 0;
    try {
      const r = await fetch(`${api}/api/night-unlock`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pin: nightPin }),
      });
      status = r.status;
    } catch (e) { /* network down: treated as a refusal */ }
    finally { nightBusy = false; }
    if (sheet?.kind !== 'night') return;                 // the lock fell meanwhile and closed the sheet
    if (status === 200) {
      nightOpen = true;
      armNightTimer();
      return closeSheet();
    }
    nightPin = '';
    paintPin();
    if (status === 429) msg.textContent = 'Réessaie dans une minute';
    const dots = $('.sp-pin-dots');
    dots.classList.remove('sp-shake'); void dots.offsetWidth; dots.classList.add('sp-shake');
  }

  // While the night lock is on and not unlocked, a touch anywhere only opens the PIN sheet: it never
  // reaches Pistache (no wake) nor the tasks. Once unlocked, any touch keeps the view open.
  function nightGuard(e) {
    if (!state?.nightLock) return;
    if (e.type === 'pointerdown' && !root.contains(e.target)) return;   // the re-dispatched copy, or another page
    if (nightOpen) { if (e.type === 'pointerdown') armNightTimer(); return; }
    if (sheet?.kind === 'night' && e.target.closest('.sp-sheet')) return;
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'pointerdown') {
      // Runs in capture on window, before pistache.js's own listener (registered later): she never sees it.
      e.stopImmediatePropagation();
      // The host kiosk starts its page swipe on a pointerdown on an ancestor: let it see the touch.
      root.parentElement?.dispatchEvent(new PointerEvent('pointerdown', {
        clientX: e.clientX, clientY: e.clientY, pointerId: e.pointerId, pointerType: e.pointerType,
        isPrimary: e.isPrimary, button: e.button, buttons: e.buttons, bubbles: true, cancelable: true,
      }));
    }
    if (e.type === 'click') openSheet({ kind: 'night' });
  }
  window.addEventListener('pointerdown', nightGuard, { capture: true });
  root.addEventListener('click', nightGuard, { capture: true });

  // Every bonus asks the same question before it counts: the child always knows what a touch does.
  function renderConfirm() {
    const t = sheet.task;
    $('.sp-sheet').innerHTML = `
      <div class="sp-sheet-box sp-confirm">
        <div class="sp-confirm-icon">${esc(t.icon)}</div>
        <h2 class="sp-title">As-tu bien fait :<br>${esc(t.title)} ?</h2>
        ${t.steps ? `<ul class="sp-confirm-steps">${t.steps.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>` : ''}
        <p class="sp-confirm-gain">${'⭐'.repeat(t.effort)} à gagner</p>
        <div class="sp-confirm-actions">
          <button type="button" class="sp-no">Pas encore</button>
          <button type="button" class="sp-yes">Oui, c'est fait !</button>
        </div>
      </div>`;
  }

  // The stars of a bonus fly one by one from the screen centre into the jar.
  function flyStars(n) {
    const jar = $('.sp-jar');
    const to = jar.getBoundingClientRect();
    const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
    for (let i = 0; i < n; i++) {
      flying++;
      const star = document.createElement('span');
      star.className = 'sp-flying-star';
      star.textContent = '⭐';
      root.append(star);
      const x0 = innerWidth / 2, y0 = innerHeight / 2;
      const x1 = to.left + 24, y1 = to.top + to.height / 2;
      const anim = star.animate([
        { transform: `translate(${x0}px, ${y0}px) scale(.4)`, opacity: 0 },
        { transform: `translate(${x0 + (i - (n - 1) / 2) * 90}px, ${y0 - 140}px) scale(1.6)`, opacity: 1, offset: 0.35 },
        { transform: `translate(${x1}px, ${y1}px) scale(.7)`, opacity: 1 },
      ], { duration: reduce ? 1 : 1100, delay: reduce ? 0 : 250 + i * 260, easing: 'cubic-bezier(.5,0,.4,1)', fill: 'both' });
      anim.onfinish = () => {
        star.remove();
        flying--;
        $('.sp-jar-n').textContent = Math.max(0, (state.stars || 0) - flying);
        jar.classList.remove('sp-jar-pop'); void jar.offsetWidth; jar.classList.add('sp-jar-pop');
      };
    }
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
    const key = e.target.closest('[data-key]');
    if (key) return nightKey(key.dataset.key);
    if (e.target.closest('.sp-qr-close') || e.target.classList.contains('sp-pairing')) {
      const el = $('.sp-pairing');
      qrDismissed = el.dataset.url;
      el.hidden = true;
      el.dataset.url = '';
      return;
    }
    const close = e.target.closest('.sp-close');
    if (close || e.target.classList.contains('sp-sheet')) return closeSheet();
    if (e.target.closest('.sp-bonus-btn')) return openSheet({ kind: state.bonusLock ? 'locked' : 'bonus' });

    const bonus = e.target.closest('[data-bonus]');
    if (bonus) return openSheet({ kind: 'confirm', task: findTask(Number(bonus.dataset.bonus)) });
    if (e.target.closest('.sp-no')) return openSheet({ kind: state.bonusLock ? 'locked' : 'bonus' });
    if (e.target.closest('.sp-yes')) {
      const t = sheet.task;
      closeSheet();
      flying += t.effort;                 // keep the counter still until the stars land
      return check(t.id).then(() => { flying -= t.effort; flyStars(t.effort); }, async () => {
        flying -= t.effort;
        // rejected: the lock may have appeared after the last poll; show why
        await refresh();
        if (state.bonusLock) openSheet({ kind: 'locked' });
      });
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
    cheer(kind);
    burst = Math.max(burst, kind === 'all-done' ? 1 : kind === 'bonus' ? 0.7 : 0.45);
    colourLoop();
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
    pause: (on) => {
      paused = !!on;
      syncMascot();
      colourLoop();
      root.classList.toggle('sp-hidden', !colourWanted());
    },
    visit,                                               // visit('papillon'): calls a visitor now (tests)
    destroy: () => {
      clearInterval(timer); clearTimeout(nightTimer);
      window.removeEventListener('pointerdown', nightGuard, { capture: true });
      root.removeEventListener('click', nightGuard, { capture: true }); disarm(); seen.disconnect(); pageWatch?.disconnect(); mascot?.dispose(); mascot = null; },
  };
}
