// Savepoints · homework missions. Plain ES modules, no build. Laptop first, works on a phone or tablet.
// The device key is the one of the parents' app (same origin): pair this computer like a phone.
import { WORLDS, GEAR, sceneSvg } from './worlds.js';

const KEY = 'savepoints.key';
const $app = document.getElementById('app');
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const KINDS = { oral: '🗣️ oral', ecrit: '✍️ écrit', lecon: '📖 leçon', lecture: '📚 lecture', calcul: '🔢 calcul' };
const GENERIC_BAG = ['Cahier du jour, crayon et gomme', "Un verre d'eau", 'Table rangée, écrans et jouets loin'];
const MODES = { model: 'je te montre', together: 'on fait ensemble', solo: 'tu fais seul·e' };

const S = {
  child: '', mascot: { name: 'Pistache', hue: 174 }, profile: null,
  mission: null, world: null, poll: null, view: 'home',
  // while playing
  p: null, timer: null, result: null, miss: null, reveal: null, steps: null, worldName: '',
};

// ------------------------------------------------------------------ helpers

function toast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, 2800);
}

async function api(path, method = 'GET', body) {
  const r = await fetch(path, {
    method,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${localStorage.getItem(KEY) || ''}` },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (r.status === 401) { unpaired(); throw new Error('unpaired'); }
  const data = await r.json().catch(() => null);
  if (!r.ok) { toast(data?.error || `Erreur ${r.status}`); throw new Error(data?.error || r.status); }
  return data;
}

// Claude writes {enfant} where the first name goes: it never sees the name.
const say = (s) => esc(String(s ?? '').replaceAll('{enfant}', S.child || 'toi'));
const norm = (s) => String(s ?? '').normalize('NFC').toLowerCase().replace(/[’']/g, "'")
  .replace(/^[\s.,;:!?«»"-]+|[\s.,;:!?«»"]+$/g, '').replace(/\s+/g, ' ');

function setView(v) {
  S.view = v;
  clearInterval(S.timer); S.timer = null;
  document.querySelectorAll('#bar [data-go]').forEach((b) => b.setAttribute('aria-current', b.dataset.go === v ? 'page' : 'false'));
}

// ------------------------------------------------------------------ Pistache (one live mascot, moved between screens)

const mascot = { host: null, made: null, loading: null };

function pistache(slot, mood = 'neutral') {
  if (!slot) return;
  if (!mascot.host) {
    mascot.host = document.createElement('div');
    mascot.host.className = 'mascot';
    mascot.host.style.cssText = 'width:100%;height:100%';
    mascot.host.innerHTML = '<img class="still" alt="Pistache" src="/missions/pistache.webp">';
    const gl = document.createElement('canvas').getContext('webgl2');
    if (gl && !new URLSearchParams(location.search).has('still')) {
      mascot.loading = import('/missions/pistache.js')
        .then(({ createMascot }) => createMascot(mascot.host, { hue: S.mascot.hue, vendor: '/vendor' }))
        .then((m) => { mascot.made = m; mascot.host.querySelector('img.still')?.remove(); m.setMood(mascot.mood || 'neutral', 0.6); })
        .catch(() => {});
    }
  }
  slot.append(mascot.host);
  dress(S.mission?.world || S.world);
  mood3d(mood);
}

// The universe's gear, laid over Pistache (hat or headband or helmet + something in her paw).
function dress(world) {
  const g = GEAR[world];
  let layer = mascot.host.querySelector('.gear');
  if (!g) { layer?.remove(); return; }
  if (layer?.dataset.world === world) return;
  layer?.remove();
  layer = document.createElement('div');
  layer.className = 'gear'; layer.dataset.world = world;
  layer.innerHTML = `${g.head ? `<div class="${g.head[0]}">${g.head[1]}</div>` : ''}<div class="hand">${g.hand}</div>`;
  mascot.host.append(layer);
}

function mood3d(mood, energy = 0.6) {
  mascot.mood = mood;
  try { mascot.made?.setMood(mood, energy); } catch (_) { /* still image */ }
}
function cheer(big = false) {
  try { mascot.made?.celebrate(big); } catch (_) { /* still image */ }
  // she jumps: the gear cannot follow the 3D body, so it fades out during the jump
  if (!mascot.made || !mascot.host) return;
  mascot.host.classList.add('jumping');
  clearTimeout(cheer.t); cheer.t = setTimeout(() => mascot.host?.classList.remove('jumping'), big ? 2200 : 1300);
}

function scene(world, { chip = '', tokens = null, height = 300 } = {}) {
  const w = WORLDS[world] || WORLDS.autre;
  const tok = tokens ? `<div class="tokens" aria-label="${tokens.on} ${w.tokenLabel} sur ${tokens.total}">${
    Array.from({ length: tokens.total }, (_, i) => `<i class="${i < tokens.on ? 'on' : ''}">${w.token}</i>`).join('')}</div>` : '';
  return `<div class="scene" style="height:${height}px">${sceneSvg(world)}<div class="mascot" data-mascot></div>
    ${chip ? `<span class="chip">${chip}</span>` : ''}${tok}</div>`;
}

// ------------------------------------------------------------------ pairing

function unpaired() {
  setView('unpaired');
  $app.innerHTML = `<section class="card white stack" style="max-width:620px;margin:40px auto">
    <h1>Cet ordinateur n'est pas encore appairé</h1>
    <p>Les missions utilisent la même clé que l'app des parents. Sur un téléphone déjà appairé : <b>Réglages › Ajouter un téléphone</b>,
    puis ouvre le lien du QR code <b>sur cet ordinateur</b> (envoie-le-toi, ou tape-le). Une fois appairé, reviens sur <code>/missions/</code>.</p>
    <a class="btn main" href="/">Ouvrir l'app des parents</a></section>`;
}

// ------------------------------------------------------------------ D1: new mission (homework + world)

async function home() {
  setView('home');
  const drafts = await api('/api/missions/open').catch(() => []);
  const resume = drafts.find((m) => ['building', 'ready', 'active'].includes(m.status));
  const draft = drafts.find((m) => ['reading', 'read'].includes(m.status));
  if (!S.mission && draft) S.mission = draft;
  renderHome(resume);
  if (S.mission?.status === 'reading') pollReading();
}

function renderHome(resume) {
  const m = S.mission;
  const r = m?.reading;
  const canStart = m?.status === 'read' && r?.ok && S.world && (S.world !== 'autre' || S.worldName.trim());
  $app.innerHTML = `<div class="cols two">
    <div class="stack">
      ${resume ? `<div class="card white row"><span style="font-size:26px">${esc(resume.mission?.trials[0]?.emoji || '🧭')}</span>
        <div class="grow"><b>Mission en cours : ${esc(resume.mission?.title || 'en préparation')}</b><div class="small">Elle t'attend, on reprend où tu t'étais arrêté·e.</div></div>
        <button class="btn teal small" data-resume="${resume.id}">Reprendre</button></div>` : ''}
      <div class="row"><div style="width:130px;height:130px;flex:none" data-mascot></div>
        <div class="bubble side">${m ? (m.status === 'reading' ? `Je lis la consigne… 👀` : r?.ok ? `J'ai lu ! Un adulte vérifie, et toi tu choisis notre univers.` : `Oups, je n'ai pas réussi à lire. On réessaie ?`)
          : `Salut ${esc(S.child || 'toi')} ! On transforme quoi en aventure aujourd'hui ?`}</div></div>
      ${!m || m.status === 'failed' || (m.status === 'read' && !r?.ok) ? inputCard(m) : readingCard(m)}
    </div>
    <div class="stack">
      <h2>Où part ${esc(S.mascot.name)} aujourd'hui ?</h2>
      <div class="worlds">${Object.entries(WORLDS).map(([k, w]) => `<button type="button" class="tile ${S.world === k ? 'sel' : ''}" data-world="${k}" style="background:${w.color}"><span class="e">${w.emoji}</span>${esc(w.label)}</button>`).join('')}</div>
      ${S.world === 'autre' ? `<div class="card white"><div class="lbl">✨ Quel univers ?</div>
        <input type="text" data-world-name maxlength="40" value="${esc(S.worldName)}" placeholder="Ex. : les pirates, les chevaliers, la jungle…"></div>` : ''}
      ${S.world ? scene(S.world, { chip: `Aperçu · ${esc(worldLabel(S.world, S.worldName))}`, height: 230 }) : '<div class="card small">Choisis un univers : il change le décor et l\'histoire, pas le travail.</div>'}
      <div class="grow"></div>
      <button class="btn main" data-start ${canStart ? '' : 'disabled'}>${canStart ? "C'est parti →" : startWhy(m, r)}</button>
    </div></div>`;
  pistache($app.querySelector('[data-mascot]'), m?.status === 'reading' ? 'encourage' : 'neutral');
}

const worldLabel = (w, name) => (w === 'autre' ? (name || '').trim() || WORLDS.autre.label : WORLDS[w]?.label || '');
function startWhy(m, r) {
  if (!(m?.status === 'read' && r?.ok)) return 'Il faut d\'abord une consigne lue';
  if (!S.world) return 'Choisis un univers';
  return 'Écris le nom de ton univers';
}

function inputCard(m) {
  return `${m?.status === 'failed' || (m && !m.reading?.ok) ? `<p class="error">${esc(m.error || m.reading?.problem || 'Lecture impossible')}</p>` : ''}
    <label class="drop" data-drop><div style="font-size:42px">📷</div><b>Glisse la photo de la consigne ici, ou clique</b>
      <span class="small">Ou prends-la avec ton téléphone dans l'app des parents (onglet Devoirs) : elle arrive ici toute seule.<br>
      Cadre seulement la consigne. La photo est lue puis effacée.</span>
      <input type="file" accept="image/*" capture="environment" hidden data-file></label>
    <div class="card white stack"><div class="lbl">✏️ Ou écris la consigne</div>
      <textarea data-text placeholder="Ex. : Apprendre la leçon sur les adjectifs. Exercice 4 page 32."></textarea>
      <button class="btn out" data-send-text>Envoyer la consigne</button></div>`;
}

function readingCard(m) {
  if (m.status === 'reading') return `<div class="card white row"><div class="spinner"></div><b>${esc(S.mascot.name)} lit la consigne…</b></div>`;
  const r = m.reading;
  return `<div class="card white"><div class="lbl">✅ J'ai lu · à vérifier par un adulte</div>
    <ul class="tasklist">${r.tasks.map((t) => `<li><span class="kind">${KINDS[t.kind] || t.kind}</span>${esc(t.text)}</li>`).join('')}</ul>
    <div class="small" style="margin-top:6px">${esc(r.subject)} · ${esc(r.notion)} · ~${r.minutes} min${r.notebook ? ` · à écrire : ${esc(r.notebook)}` : ''}</div>
    <div class="row" style="margin-top:8px"><button class="btn soft small" data-fix>✏️ Corriger</button><button class="btn soft small" data-restart>Recommencer</button></div></div>`;
}

function fixCard() {
  const r = S.mission.reading;
  const box = $app.querySelector('[data-fix]').closest('.card');
  box.innerHTML = `<div class="lbl">✏️ Corrige les tâches (une par ligne)</div>
    <textarea data-tasks>${esc(r.tasks.map((t) => t.text).join('\n'))}</textarea>
    <button class="btn out small" data-save-fix style="margin-top:8px">Enregistrer</button>`;
}

async function sendHomework(body) {
  try {
    S.mission = await api('/api/missions', 'POST', body);
    renderHome();
    pollReading();
  } catch (_) { /* toast shown */ }
}

function pollReading() {
  clearInterval(S.poll);
  S.poll = setInterval(async () => {
    const m = await api(`/api/missions/${S.mission.id}`).catch(() => null);
    if (!m || m.status === 'reading') return;
    clearInterval(S.poll);
    S.mission = m;
    if (S.view === 'home') renderHome();
  }, 1500);
}

function downscale(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const k = Math.min(1, 1600 / Math.max(img.width, img.height));
      const c = document.createElement('canvas');
      c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(img.src);
      resolve({ media_type: 'image/jpeg', data: c.toDataURL('image/jpeg', 0.85).split(',')[1] });
    };
    img.onerror = reject;
    img.src = URL.createObjectURL(file);
  });
}

// ------------------------------------------------------------------ D2: base camp

async function camp() {
  setView('camp');
  const m = S.mission;
  const p = m.progress || {};
  if (!p.energy || m.status === 'read') return renderEnergy();
  renderCamp();
  if (m.status === 'building') pollBuild();
}

function renderEnergy() {
  $app.innerHTML = `<div class="cols camp"><div class="stack">${scene(S.mission.world || S.world, { height: 340 })}</div>
    <div class="stack"><div class="bubble">Avant de partir : comment te sens-tu ?</div>
      <div class="card"><div class="lbl">⚡ Ton énergie maintenant</div>
      <div class="grid2" style="grid-template-columns:1fr 1fr 1fr">
        <button class="btn soft" data-energy="tired">😴<br>fatigué·e</button>
        <button class="btn soft" data-energy="ok">🙂<br>ça va</button>
        <button class="btn soft" data-energy="great">🤩<br>en forme</button></div>
      <p class="small">Fatigué·e ? La mission sera plus courte, avec plus d'oral.</p></div></div></div>`;
  pistache($app.querySelector('[data-mascot]'), 'neutral');
}

async function chooseEnergy(energy) {
  try {
    S.mission = await api(`/api/missions/${S.mission.id}/build`, 'POST', { world: S.mission.world || S.world, worldName: S.mission.progress?.worldName || S.worldName, energy });
    S.bag = new Set();
    renderCamp();
    pollBuild();
  } catch (_) { /* toast */ }
}

function pollBuild() {
  clearInterval(S.poll);
  S.poll = setInterval(async () => {
    const m = await api(`/api/missions/${S.mission.id}`).catch(() => null);
    if (!m || m.status === 'building') return;
    clearInterval(S.poll);
    S.mission = m;
    if (S.view === 'camp') renderCamp();
  }, 2000);
}

function renderCamp() {
  const m = S.mission;
  const mi = m.mission;
  S.bag = S.bag || new Set();
  const bag = [...GENERIC_BAG, ...(mi?.material || []).filter((x) => !/crayon|gomme|cahier du jour/i.test(x))];
  const ready = m.status === 'ready' || m.status === 'active';
  $app.innerHTML = `<div class="cols camp">
    <div class="stack">
      <div style="position:relative">${scene(m.world, { height: 340 })}
        <div class="bubble" style="position:absolute;left:16px;top:14px;max-width:340px">${ready ? say(mi.intro) : m.status === 'failed' ? 'Oups, la mission ne s\'est pas préparée.' : `Je prépare notre mission… Pendant ce temps, prépare ton sac !`}</div></div>
      ${ready ? `<div class="card white"><div class="lbl">🗺️ Le plan · ${esc(mi.title)}</div>
        <div class="route">${mi.trials.map((t, i) => `${i ? `<i>${S.profile?.movementBreaks ? '🤸' : '→'}</i>` : ''}<div class="stop ${i ? '' : 'cur'}"><span class="e">${esc(t.emoji)}</span><b>${esc(t.title)}</b><span>${MODES[t.mode]}</span></div>`).join('')}</div>
        <div class="small" style="margin-top:6px">${S.profile?.movementBreaks ? '🤸 = pause mouvement. ' : ''}On peut s'arrêter à tout moment : la mission attend.</div></div>`
        : m.status === 'failed' ? `<div class="card"><p class="error">${esc(m.error)}</p><button class="btn out small" data-retry-build>Réessayer</button></div>`
        : `<div class="card white row"><div class="spinner"></div><b>${esc(S.mascot.name)} découpe le devoir en épreuves…</b></div>`}
    </div>
    <div class="stack">
      <div class="card"><div class="lbl">🎒 Mon sac</div>${bag.map((b, i) => `<div class="check ${S.bag.has(i) ? 'on' : ''}" data-bag="${i}"><span class="box">✓</span>${esc(b)}</div>`).join('')}</div>
      <div class="card"><div class="lbl">🌬️ Allume ton énergie</div><b>Inspire en comptant jusqu'à 4… puis souffle doucement jusqu'à 6.</b></div>
      <div class="grow"></div>
      <button class="btn main" data-go-trial ${ready ? '' : 'disabled'}>${ready ? 'Je suis prêt·e, on y va !' : 'La mission arrive…'}</button>
    </div></div>`;
  pistache($app.querySelector('[data-mascot]'), ready ? 'encourage' : 'neutral');
}

// ------------------------------------------------------------------ D3: trials (a lesson first, then the questions)

function progress() {
  const m = S.mission;
  if (!S.p || S.p.id !== m.id) {
    S.p = Object.assign({ trial: 0, item: 0, items: {}, pauses: 0, tooHard: 0, phase: 'lesson' }, m.progress || {}, { id: m.id });
    S.p.startedAt = S.p.startedAt || new Date().toISOString();
  }
  return S.p;
}
const itemState = (t, i) => (S.p.items[`${t}.${i}`] ||= { hints: 0, tries: 0, done: false });
let saveTimer = null;
function save() {
  clearTimeout(saveTimer);
  const { id, ...rest } = S.p;
  saveTimer = setTimeout(() => api(`/api/missions/${id}/progress`, 'PUT', { progress: rest }).catch(() => {}), 400);
}

// "chant[ons]" -> chant<mark>ons</mark>: the part of the lesson to notice.
const bracket = (s) => say(s).replace(/\[([^\]]+)\]/g, '<mark>$1</mark>');
const hasLesson = (t) => !!(t.lesson && (t.lesson.rule || t.lesson.table.length || t.lesson.steps.length));

function lessonHtml(t, shown = Infinity) {
  const l = t.lesson;
  return `${l.rule ? `<div class="rule">📏 ${bracket(l.rule)}</div>` : ''}
    ${l.table.length ? `<table class="ltable">${l.table.map((r) => `<tr>${r.map((c) => `<td>${bracket(c)}</td>`).join('')}</tr>`).join('')}</table>` : ''}
    ${l.steps.length ? `<div class="lbl" style="margin-top:10px">👀 ${esc(S.mascot.name)} réfléchit à voix haute</div>
      <ol class="steps">${l.steps.slice(0, shown).map((s) => `<li>${bracket(s)}</li>`).join('')}</ol>` : ''}
    ${l.tip && shown >= l.steps.length ? `<div class="tip">💡 <b>Astuce</b> · ${bracket(l.tip)}</div>` : ''}`;
}

function sideHtml(mi, p, finished = false) {
  return `<div class="lbl">${esc(mi.title)}</div>
    ${mi.trials.map((x, i) => {
      const done = i < p.trial || (finished && i === p.trial);
      const cur = finished ? i === p.trial + 1 : i === p.trial;
      return `<div class="sstep ${done ? 'done' : cur ? 'cur' : ''}">${done ? '✓' : esc(x.emoji)}<span><b>${esc(x.title)}</b><small>${done ? 'réussie' : MODES[x.mode]}</small></span></div>`;
    }).join('')}`;
}

// One pill per question: green = first try, amber = with help, red dots = mistakes.
function track(p, t) {
  const pills = t.items.map((_, i) => {
    const st = itemState(p.trial, i);
    const cls = st.done ? (st.tries || st.hints ? 'help' : 'ok') : i === p.item ? 'cur' : '';
    return `<span class="pill ${cls}" title="Question ${i + 1}">${st.done ? '✓' : i + 1}${st.tries ? `<i>${'✗'.repeat(Math.min(st.tries, 3))}</i>` : ''}</span>`;
  }).join('');
  const sts = t.items.map((_, i) => itemState(p.trial, i));
  const ok = sts.filter((s) => s.done).length;
  const errs = sts.reduce((n, s) => n + s.tries, 0);
  return `<div class="track">${pills}<span class="score"><b class="g">✓ ${ok}</b>${errs ? ` <b class="r">✗ ${errs}</b>` : ''}</span></div>`;
}

function trial() {
  setView('trial');
  const p = progress();
  if (p.phase === 'end') return trialEnd();
  if (p.phase === 'break') return breakTime();
  if (p.phase === 'treasure') return treasure();
  const mi = S.mission.mission;
  const t = mi.trials[p.trial];
  if (p.phase === 'lesson') return hasLesson(t) ? lesson() : (p.phase = 'trial', trial());
  const it = t.items[p.item];
  const st = itemState(p.trial, p.item);
  if (st.done && !S.result) return nextItem();
  const doneCount = t.items.filter((_, i) => itemState(p.trial, i).done).length;
  const minutes = S.profile?.shortTrials === false ? 8 : 5;
  S.trialStart = S.trialStart || Date.now();
  const hintsHtml = it.hints.map((h, i) => `<button type="button" class="hint ${i < st.hints ? 'on' : ''}" data-hint="${i}" ${i > st.hints || S.result ? 'disabled' : ''}>${i + 1} · ${i < st.hints ? say(h) : ['Un indice', 'Un exemple', 'On le fait ensemble'][i]}</button>`).join('');
  const miss = S.miss;
  if (miss) miss.shown = (miss.shown || 0) + 1;
  $app.innerHTML = `<div class="cols trial">
    <div class="side">${sideHtml(mi, p)}<div class="grow"></div>
      ${S.profile?.visibleTimer ? `<div class="ring" data-ring><div data-clock>${minutes}:00</div></div><div class="small" style="text-align:center">pas de panique si ça dépasse</div>` : ''}
    </div>
    <div class="stack">
      ${scene(S.mission.world, { chip: `${esc(t.emoji)} ${esc(t.title)}`, tokens: { on: doneCount, total: t.items.length }, height: 230 })}
      ${track(p, t)}
      <div class="card question ${miss && miss.shown === 1 && !miss.soft ? 'shake' : ''}"><div class="qn">Question ${p.item + 1} sur ${t.items.length}</div>${say(it.prompt)}</div>
      ${it.answerMode === 'choose' && S.reveal !== 'together' ? choicesHtml(it, st) : ''}
      ${S.result ? verdictOk(it, st) : miss ? `<div class="verdict ${miss.soft ? 'info' : 'no'}">
        <div class="big">${miss.title || '✗ Pas encore'}</div>
        ${miss.given ? `<div>Tu as répondu : <s>${esc(miss.given)}</s></div>` : ''}<div>${say(miss.text)}</div></div>` : ''}
    </div>
    <div class="stack">
      <div class="bubble">${bubbleFor(t, it, st)}</div>
      <div class="card white stack">${answerArea(it, st, p, t)}</div>
      ${S.result || (S.profile?.hintsFirst === false && !st.hints) ? '' : `<div class="card" style="background:#f1eefc;border-color:#d9d0ff"><div class="lbl" style="color:#5a46c9">💡 Indices</div>${hintsHtml}</div>`}
      <div class="grow"></div>
      ${hasLesson(t) ? '<button class="btn soft small" data-see-lesson>📖 Revoir la leçon</button>' : ''}
      <div class="grid2"><button class="btn soft small" data-too-hard>😣 C'est trop dur</button><button class="btn soft small" data-pause>🤸 Une pause</button></div>
      <button class="btn out small" data-stop>⏸️ Je m'arrête là, la mission m'attend</button>
    </div></div>`;
  pistache($app.querySelector('[data-mascot]'), S.result ? 'joy' : 'encourage');
  if (S.profile?.visibleTimer) {
    const end = S.trialStart + minutes * 60000;
    const tick = () => {
      const left = Math.max(0, end - Date.now());
      const c = $app.querySelector('[data-clock]');
      if (!c) return;
      c.textContent = `${Math.floor(left / 60000)}:${String(Math.floor(left / 1000) % 60).padStart(2, '0')}`;
      $app.querySelector('[data-ring]').style.background = `conic-gradient(var(--teal) 0 ${100 * left / (minutes * 60000)}%, #e8e5ef 0 100%)`;
    };
    tick(); S.timer = setInterval(tick, 1000);
  }
  ($app.querySelector('[data-answer]') || $app.querySelector('[data-next-item]'))?.focus();
}

function lesson() {
  const p = S.p;
  const mi = S.mission.mission;
  const t = mi.trials[p.trial];
  const steps = t.lesson.steps.length;
  // "model": the worked example is revealed one step at a time; afterwards it is shown whole.
  if (S.steps == null) S.steps = t.mode === 'model' ? Math.min(1, steps) : steps;
  const more = S.steps < steps;
  $app.innerHTML = `<div class="cols trial">
    <div class="side">${sideHtml(mi, p)}</div>
    <div class="stack">
      ${scene(S.mission.world, { chip: `📖 ${esc(t.emoji)} ${esc(t.title)}`, height: 200 })}
      <div class="small"><b>${say(t.story)}</b></div>
      <div class="card white lesson"><div class="lbl">📖 La leçon${t.goal ? ` · ${say(t.goal)}` : ''}</div>${lessonHtml(t, S.steps)}</div>
    </div>
    <div class="stack">
      <div class="bubble">${t.mode === 'model' ? 'Avant les questions, je te montre comment je réfléchis.'
        : t.mode === 'together' ? 'Un petit rappel, et on le fait ensemble.' : 'Un dernier coup d\'œil, et c\'est toi l\'expert !'}</div>
      ${t.strategy ? `<div class="card"><div class="lbl">🧠 À retenir</div><b>${say(t.strategy)}</b></div>` : ''}
      <div class="grow"></div>
      ${more ? `<button class="btn teal" data-step>Étape suivante (${S.steps + 1}/${steps}) →</button>` : ''}
      <button class="btn ${more ? 'soft' : 'main'}" data-lesson-done>${more ? 'J\'ai déjà compris' : 'J\'ai compris, à moi ! →'}</button>
      <button class="btn out small" data-stop>⏸️ Je m'arrête là, la mission m'attend</button>
    </div></div>`;
  pistache($app.querySelector('[data-mascot]'), 'content');
}

function seeLesson() {
  const t = S.mission.mission.trials[S.p.trial];
  const o = document.createElement('div');
  o.className = 'overlay';
  o.innerHTML = `<div class="sheet wide"><div class="lbl">📖 La leçon · ${esc(t.title)}</div>${lessonHtml(t)}
    ${t.strategy ? `<div class="small">🧠 À retenir : <b>${say(t.strategy)}</b></div>` : ''}
    <button class="btn main" data-close>Je retourne à la question</button></div>`;
  document.body.append(o);
  o.addEventListener('click', (e) => { if (e.target === o || e.target.closest('[data-close]')) o.remove(); });
}

function choicesHtml(it, st) {
  const wrong = st.wrong || [];
  return `<div class="choices">${it.choices.map((c, i) => {
    const bad = wrong.includes(c);
    const good = S.result && c === it.answer;
    return `<button type="button" class="choice ${bad ? 'bad' : ''} ${good ? 'good' : ''}" data-choice="${i}" ${bad || S.result ? 'disabled' : ''}>${bad ? '✗ ' : good ? '✓ ' : ''}${say(c)}</button>`;
  }).join('')}</div>`;
}

function verdictOk(it, st) {
  const r = S.result;
  return `<div class="verdict ok"><div class="big">✓ ${r.text}</div>
    <div>La réponse : <b>${say(it.answer)}</b>${r.given && norm(r.given) !== norm(it.answer) ? ` (tu as écrit « ${esc(r.given)} »)` : ''}</div>
    ${it.explain ? `<div class="why">🧠 <b>Pourquoi ?</b> ${say(it.explain)}</div>` : ''}</div>`;
}

function bubbleFor(t, it, st) {
  if (S.result) return st.tries || st.hints ? 'Tu t\'es servi·e de ton erreur pour trouver : c\'est exactement comme ça qu\'on apprend !' : 'Bien appliqué ! Lis le « pourquoi » : c\'est lui qui reste dans la tête.';
  if (S.reveal === 'together') return 'On le fait ensemble : lis la réponse, dis-la à voix haute, puis continue.';
  if (it.answerMode === 'say') return S.reveal ? 'Ta réponse ressemblait à ça ?' : 'Dis-le à voix haute, puis appuie sur le bouton.';
  if (it.answerMode === 'notebook') return 'Dis-le d\'abord à voix haute, puis écris-le sur ton cahier.';
  if (st.tries) return 'Une erreur, c\'est un indice : ton cerveau est en train d\'apprendre. Regarde l\'aide.';
  if (it.answerMode === 'choose') return 'Choisis la bonne réponse. Attention aux pièges !';
  return t.mode === 'solo' ? 'À toi ! Tu peux le faire.' : t.mode === 'together' ? 'On le fait ensemble, je suis là.' : 'Essaie comme je t\'ai montré.';
}

function answerArea(it, st, p, t) {
  if (S.result) {
    const last = p.item + 1 >= t.items.length;
    return `<button class="btn main" data-next-item>${last ? 'Voir le bilan de l\'épreuve →' : 'Question suivante →'}</button>`;
  }
  if (S.reveal === 'together') {
    return `<div class="reveal">${say(it.answer)}</div>${it.explain ? `<div class="small">🧠 ${say(it.explain)}</div>` : ''}<button class="btn teal" data-next>J'ai compris, je continue</button>`;
  }
  if (it.answerMode === 'choose') return '<div class="small">Clique sur ta réponse, à gauche.</div>';
  if (it.answerMode === 'say') {
    if (S.reveal) {
      return `<div class="reveal">Par exemple : ${say(it.answer)}</div>
        <div class="grid2"><button class="btn teal" data-said-ok>👍 Oui</button><button class="btn out" data-said-no>Pas tout à fait</button></div>`;
    }
    return `<button class="btn teal" data-said>🗣️ Je l'ai dit à voix haute</button><div class="small">Personne n'écoute à part ${esc(S.mascot.name)} : dis-le pour toi, ou à un adulte.</div>`;
  }
  if (it.answerMode === 'notebook') {
    return `<button class="btn teal" data-written>✍️ C'est écrit sur mon cahier</button><div class="small">Écris seulement ce que la maîtresse demande.</div>`;
  }
  return `<form class="answer-form" data-form><input type="text" data-answer autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Ta réponse…">
    <button class="btn main small" type="submit">OK</button></form>
    <button class="btn soft small" data-said>🗣️ Je préfère le dire</button>`;
}

const current = () => S.mission.mission.trials[S.p.trial].items[S.p.item];

function check(value) {
  const it = current();
  const good = [it.answer, ...it.accept].map(norm).filter(Boolean);
  const v = norm(value);
  if (!v) return;
  if (good.includes(v) || good.some((g) => g.endsWith(' ' + v) && v.length > 2)) return success(value);
  miss(value);
}

function choose(i) {
  const it = current();
  const c = it.choices[i];
  if (c === it.answer) return success(c);
  const st = itemState(S.p.trial, S.p.item);
  st.wrong = [...(st.wrong || []), c];
  miss(c);
}

function miss(given, text) {
  const st = itemState(S.p.trial, S.p.item);
  st.tries += 1;
  if (S.profile?.hintsFirst !== false && st.hints < 3) st.hints = Math.min(3, Math.max(st.hints, st.tries));
  if (st.tries >= 4) S.reveal = 'together';
  S.miss = { given, text: text || (st.tries >= 4 ? 'On le fait ensemble : ce n\'est pas grave, c\'est comme ça qu\'on apprend.'
    : st.hints ? `Regarde l'indice ${st.hints} à droite, il va t'aider.` : 'Relis la question doucement, une partie à la fois.') };
  mood3d('encourage', 0.4);
  save();
  trial();
}

function success(given = '', helped = false) {
  const st = itemState(S.p.trial, S.p.item);
  st.done = true; st.helped = helped || st.hints >= 3;
  if (given) st.given = String(given).slice(0, 80);
  S.reveal = null; S.miss = null;
  S.result = { given, text: helped ? 'On l\'a trouvé ensemble !' : st.tries ? 'Tu as corrigé ton erreur, bravo !' : st.hints ? 'Trouvé avec l\'indice !' : 'Bonne réponse, du premier coup !' };
  cheer(!st.tries && !st.hints);
  save();
  trial();
}

function nextItem() {
  const p = S.p;
  const t = S.mission.mission.trials[p.trial];
  S.result = null; S.miss = null; S.reveal = null;
  if (p.item + 1 < t.items.length) { p.item += 1; save(); return trial(); }
  p.phase = 'end'; save();
  trialEnd();
}

// ------------------------------------------------------------------ D7: too hard

function tooHard() {
  S.p.tooHard += 1; save();
  const st = itemState(S.p.trial, S.p.item);
  const o = document.createElement('div');
  o.className = 'overlay';
  o.innerHTML = `<div class="sheet"><div style="width:120px;height:120px;margin:0 auto" data-sheet-mascot></div>
    <div class="bubble">Ton cerveau construit un nouveau chemin, c'est normal que ça frotte ! On rend le rocher plus petit ?</div>
    <button class="btn out" data-h="small">🪨 Un petit indice</button>
    <button class="btn out" data-h="example">👀 Montre-moi un exemple</button>
    <button class="btn out" data-h="adult">🙋 J'appelle un adulte</button>
    <button class="btn out" data-h="pause">🤸 Une pause de 2 minutes</button>
    <button class="btn soft small" data-h="close">Je réessaie tout seul</button></div>`;
  document.body.append(o);
  pistache(o.querySelector('[data-sheet-mascot]'), 'encourage');
  o.addEventListener('click', (e) => {
    const h = e.target.closest('[data-h]')?.dataset.h;
    if (!h) return;
    o.remove();
    if (h === 'small') st.hints = Math.max(st.hints, 1);
    if (h === 'example') st.hints = Math.max(st.hints, 2);
    if (h === 'adult') { st.hints = 3; S.miss = { soft: true, title: '🙋 Avec un adulte', text: 'Appelle un adulte : regardez l\'indice 3 ensemble.' }; }
    save();
    if (h === 'pause') { S.p.resumePhase = 'trial'; S.p.phase = 'break'; return breakTime(); }
    trial();
  });
}

// ------------------------------------------------------------------ D3b: end of a trial (what went well, what was hard, what I learnt)

function howItWent(st) {
  if (!st.tries && !st.hints) return ['ok', 'du premier coup'];
  const parts = [];
  if (st.tries) parts.push(`${st.tries} erreur${st.tries > 1 ? 's' : ''} corrigée${st.tries > 1 ? 's' : ''}`);
  if (st.hints) parts.push(`${st.hints} indice${st.hints > 1 ? 's' : ''}`);
  return ['help', parts.join(' · ')];
}

function trialEnd() {
  setView('trial');
  const p = S.p;
  const mi = S.mission.mission;
  const t = mi.trials[p.trial];
  const last = p.trial + 1 >= mi.trials.length;
  const sts = t.items.map((_, i) => itemState(p.trial, i));
  const first = sts.filter((s) => !s.tries && !s.hints).length;
  const errs = sts.reduce((n, s) => n + s.tries, 0);
  const next = mi.trials[p.trial + 1];
  S.miss = null; S.result = null;
  $app.innerHTML = `<div class="cols trial">
    <div class="side">${sideHtml(mi, p, true)}</div>
    <div class="stack">
      ${scene(S.mission.world, { chip: `${esc(t.emoji)} ${say(t.success || 'Épreuve réussie !')}`, tokens: { on: t.items.length, total: t.items.length }, height: 200 })}
      <div class="scoreboard">
        <div class="sb ok"><b>${t.items.length}/${t.items.length}</b><span>questions réussies</span></div>
        <div class="sb first"><b>${first}</b><span>du premier coup</span></div>
        <div class="sb err"><b>${errs}</b><span>erreur${errs > 1 ? 's' : ''} ${errs ? 'qui t\'ont fait apprendre' : ''}</span></div>
      </div>
      <div class="card white"><div class="lbl">Question par question</div>
        <ul class="recap">${t.items.map((it, i) => { const [cls, how] = howItWent(sts[i]);
          return `<li class="${cls}"><span class="mk">✓</span><span class="q">${say(it.prompt)}<small>${esc(how)}</small></span><b>${say(it.answer)}</b></li>`; }).join('')}</ul></div>
    </div>
    <div class="stack">
      ${t.takeaway || t.strategy ? `<div class="card learnt"><div class="lbl">🧠 Ce que j'ai appris</div><b>${say(t.takeaway || t.strategy)}</b>
        ${t.takeaway && t.strategy ? `<div class="small" style="margin-top:6px">Ma technique : ${say(t.strategy)}</div>` : ''}</div>` : ''}
      <div class="bubble">${errs ? 'Tes erreurs t\'ont aidé·e à comprendre : c\'est comme ça qu\'on apprend !' : 'Tout juste du premier coup : la technique est dans ta tête !'}${last ? '' : ' On continue ?'}</div>
      ${last ? '' : `<div class="card white"><div class="lbl">Ensuite</div>
        ${S.profile?.movementBreaks ? '<div class="stop" style="flex-direction:row;gap:10px;margin-bottom:6px">🤸 <b>Pause mouvement · 2 min</b></div>' : ''}
        <div class="stop cur" style="flex-direction:row;gap:10px">${esc(next.emoji)} <b>${esc(next.title)} · ${MODES[next.mode]}</b></div></div>`}
      <div class="grow"></div>
      ${last ? '<button class="btn sun" data-to-treasure>🎁 Ouvrir le trésor</button>'
        : `${S.profile?.movementBreaks ? '<button class="btn main" data-break-next>🤸 Pause, puis on continue</button>' : ''}
           <button class="btn ${S.profile?.movementBreaks ? 'soft' : 'main'}" data-next-trial>Je continue tout de suite</button>
           <button class="btn out small" data-stop>⏸️ Je m'arrête là, la mission m'attend</button>`}
    </div></div>`;
  pistache($app.querySelector('[data-mascot]'), 'joy');
  cheer(true);
}

function nextTrial() {
  S.p.trial += 1; S.p.item = 0; S.p.phase = 'lesson'; S.trialStart = null; S.miss = null; S.result = null; S.reveal = null; S.steps = null;
  save(); trial();
}

// ------------------------------------------------------------------ D8: movement break

function breakTime() {
  setView('trial');
  S.p.phase = 'break'; save();
  const ideas = S.mission.mission.breaks.length ? S.mission.mission.breaks
    : [{ emoji: '🖐️', text: 'Secoue les mains et fais 5 cercles avec les poignets.' }, { emoji: '🦘', text: 'Saute 10 fois sur place.' }];
  $app.innerHTML = `<div class="cols two" style="max-width:900px;margin:0 auto">
    <div class="stack" style="align-items:center"><h1>🤸 Pause mouvement !</h1>
      <div class="ring big" data-ring><div data-clock>2:00</div></div>
      <div style="width:220px;height:220px" data-mascot></div></div>
    <div class="stack"><div class="card white">${ideas.map((b) => `<div class="check" style="cursor:default">${esc(b.emoji)} ${say(b.text)}</div>`).join('')}</div>
      <div class="grow"></div><button class="btn main" data-break-done>Je suis prêt·e !</button></div></div>`;
  pistache($app.querySelector('[data-mascot]'), 'content');
  const end = Date.now() + 120000;
  const tick = () => {
    const left = Math.max(0, end - Date.now());
    const c = $app.querySelector('[data-clock]');
    if (!c) return;
    c.textContent = `${Math.floor(left / 60000)}:${String(Math.floor(left / 1000) % 60).padStart(2, '0')}`;
    $app.querySelector('[data-ring]').style.background = `conic-gradient(var(--teal) 0 ${100 * left / 120000}%, #e8e5ef 0 100%)`;
    if (!left) { clearInterval(S.timer); toast('La pause est finie, on y retourne quand tu veux !'); }
  };
  tick(); S.timer = setInterval(tick, 1000);
}

function breakDone() {
  S.p.pauses += 1;
  if (S.p.resumePhase === 'trial') { S.p.resumePhase = null; S.p.phase = 'trial'; save(); return trial(); }
  nextTrial();
}

// ------------------------------------------------------------------ D9: treasure

function treasure() {
  setView('trial');
  S.p.phase = 'treasure'; save();
  const r = S.mission.mission.reward;
  S.helped = S.helped || new Set();
  $app.innerHTML = `<div class="cols two">
    <div class="stack"><div style="position:relative">${scene(S.mission.world, { height: 340 })}
      <div style="position:absolute;right:16%;top:18%;font-size:110px;filter:drop-shadow(0 6px 14px rgba(255,220,120,.9))">${esc(r.emoji)}</div></div></div>
    <div class="stack"><h1>Mission réussie : <span style="color:var(--teal2)">${esc(r.name)}</span> !</h1>
      <div class="card white"><div class="lbl">Qu'est-ce qui t'a le plus aidé·e ?</div>
        <div class="row" style="flex-wrap:wrap">${['dire à voix haute', 'les indices', 'les pauses', 'un adulte', 'la technique'].map((h) => `<button type="button" class="chip ${S.helped.has(h) ? 't' : ''}" data-helped="${esc(h)}">${esc(h)}</button>`).join('')}</div></div>
      <div class="grow"></div><button class="btn sun" data-finish>🔒 Ranger dans mon coffre-fort</button></div></div>`;
  pistache($app.querySelector('[data-mascot]'), 'joy');
  cheer(true);
}

async function finish() {
  clearTimeout(saveTimer);
  S.p.endedAt = new Date().toISOString();
  const { id, ...rest } = S.p;
  try {
    await api(`/api/missions/${S.mission.id}/finish`, 'POST', { progress: rest, helped: [...(S.helped || [])] });
    S.mission = null; S.p = null; S.helped = null; S.world = null; S.worldName = '';
    vault(true);
  } catch (_) { /* toast */ }
}

// ------------------------------------------------------------------ D4: vault

async function vault(fresh = false) {
  setView('vault');
  const v = await api('/api/treasures');
  const counts = v.worlds.filter((w) => w.count).map((w) => w.key);
  S.vworld = S.vworld && WORLDS[S.vworld] ? S.vworld : (v.items[0]?.world || counts[0] || 'minecraft');
  const items = v.items.filter((i) => i.world === S.vworld);
  const sel = items[0];
  const w = v.worlds.find((x) => x.key === S.vworld);
  $app.innerHTML = `<div class="vault-page"><div class="cols">
    <div class="stack"><h1>🔒 Le coffre${S.child ? ` de ${esc(S.child)}` : ''}</h1>
      <div class="small" style="color:#d9d4ff">${v.items.length} trésor${v.items.length > 1 ? 's' : ''}</div>
      ${v.worlds.map((x) => `<button type="button" class="vtab ${x.key === S.vworld ? 'on' : ''}" data-vworld="${x.key}">${x.emoji} ${esc(x.label)} <b>${x.count}/${x.of}</b></button>`).join('')}
      <div style="width:150px;height:150px;margin:10px auto 0" data-mascot></div></div>
    <div class="vault">${items.map((i, k) => `<div class="it ${k === 0 && fresh ? 'sel' : ''}" title="${esc(i.reason)}">${esc(i.emoji)}<span class="n">${esc(i.name)}</span></div>`).join('')}
      ${Array.from({ length: Math.max(0, w.of - items.length) }, () => `<div class="it lock">${WORLDS[S.vworld].emoji}<span class="n">???</span></div>`).join('')}</div>
    <div class="stack">${sel ? `<div class="card white" style="text-align:center"><div style="font-size:72px">${esc(sel.emoji)}</div><b>${esc(sel.name)}</b>
        <div class="small">Gagné le ${new Date(sel.earnedAt).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })}</div>
        <div style="margin-top:8px;font-weight:700">« ${say(sel.reason)} »</div></div>` : '<div class="card white">Pas encore de trésor ici : choisis cet univers pour ta prochaine mission !</div>'}
      <div class="small" style="color:#d9d4ff">Les trésors ne se perdent jamais.</div>
      <button class="btn main" data-go="home">Nouvelle mission</button></div></div></div>`;
  pistache($app.querySelector('[data-mascot]'), fresh ? 'joy' : 'content');
  if (fresh) cheer(true);
}

// ------------------------------------------------------------------ events

document.addEventListener('click', async (e) => {
  const el = e.target.closest('button, [data-bag], [data-world]');
  if (!el) return;
  const d = el.dataset;
  if (d.go) { S.mission = d.go === 'home' && S.view !== 'home' ? null : S.mission; S.p = null; return d.go === 'vault' ? vault() : home(); }
  if (d.world) { S.world = d.world; return renderHome(); }
  if (d.sendText !== undefined) {
    const text = $app.querySelector('[data-text]').value.trim();
    if (text) sendHomework({ text });
    return;
  }
  if (d.restart !== undefined) { S.mission = null; return renderHome(); }
  if (d.fix !== undefined) return fixCard();
  if (d.saveFix !== undefined) {
    const lines = $app.querySelector('[data-tasks]').value.split('\n').map((x) => x.trim()).filter(Boolean);
    S.mission = await api(`/api/missions/${S.mission.id}/reading`, 'PATCH', { tasks: lines.map((text) => ({ text, kind: 'ecrit' })) });
    return renderHome();
  }
  if (d.start !== undefined) { S.mission.world = S.world; return camp(); }
  if (d.resume) {
    S.mission = await api(`/api/missions/${d.resume}`); S.world = S.mission.world; S.worldName = S.mission.progress?.worldName || ''; S.p = null; S.steps = null; S.result = null; S.miss = null;
    return S.mission.status === 'active' ? trial() : camp();
  }
  if (d.energy) return chooseEnergy(d.energy);
  if (d.retryBuild !== undefined) { S.mission.progress = {}; return camp(); }
  if (d.bag !== undefined) { const i = +d.bag; S.bag.has(i) ? S.bag.delete(i) : S.bag.add(i); el.classList.toggle('on'); return; }
  if (d.goTrial !== undefined) { S.p = null; S.steps = null; S.result = null; S.miss = null; return trial(); }
  if (d.hint !== undefined) {
    const st = itemState(S.p.trial, S.p.item);
    const n = +d.hint + 1;
    if (n > st.hints) { st.hints = n; save(); trial(); }
    return;
  }
  if (d.said !== undefined) { S.reveal = true; return trial(); }
  if (d.saidOk !== undefined || d.written !== undefined) return success();
  if (d.saidNo !== undefined) { S.reveal = null; return miss(null, 'Pas grave : regarde l\'indice et redis-le.'); }
  if (d.next !== undefined) return success('', true);
  if (d.choice !== undefined) return choose(+d.choice);
  if (d.nextItem !== undefined) return nextItem();
  if (d.step !== undefined) { S.steps += 1; return lesson(); }
  if (d.lessonDone !== undefined) { S.p.phase = 'trial'; S.steps = null; save(); return trial(); }
  if (d.seeLesson !== undefined) return seeLesson();
  if (d.tooHard !== undefined) return tooHard();
  if (d.pause !== undefined) { S.p.resumePhase = 'trial'; return breakTime(); }
  if (d.stop !== undefined) {
    save();
    S.mission = null; S.p = null;
    toast('La mission t\'attend : tu la retrouveras ici.');
    return home();
  }
  if (d.breakNext !== undefined) { S.p.resumePhase = null; return breakTime(); }
  if (d.nextTrial !== undefined) return nextTrial();
  if (d.breakDone !== undefined) return breakDone();
  if (d.toTreasure !== undefined) return treasure();
  if (d.helped) { S.helped.has(d.helped) ? S.helped.delete(d.helped) : S.helped.add(d.helped); el.classList.toggle('t'); return; }
  if (d.finish !== undefined) return finish();
  if (d.vworld) { S.vworld = d.vworld; return vault(); }
});

document.addEventListener('input', (e) => {
  if (!e.target.matches('[data-world-name]')) return;
  S.worldName = e.target.value;
  const b = $app.querySelector('[data-start]');
  const ok = S.mission?.status === 'read' && S.mission.reading?.ok && S.worldName.trim();
  b.disabled = !ok; b.textContent = ok ? "C'est parti →" : startWhy(S.mission, S.mission?.reading);
});

document.addEventListener('submit', (e) => {
  if (!e.target.matches('[data-form]')) return;
  e.preventDefault();
  check(e.target.querySelector('[data-answer]').value);
});

document.addEventListener('change', async (e) => {
  if (!e.target.matches('[data-file]') || !e.target.files[0]) return;
  try { sendHomework({ image: await downscale(e.target.files[0]) }); } catch (_) { toast('Image illisible'); }
});
document.addEventListener('dragover', (e) => { const z = e.target.closest?.('[data-drop]'); if (z) { e.preventDefault(); z.classList.add('over'); } });
document.addEventListener('dragleave', (e) => e.target.closest?.('[data-drop]')?.classList.remove('over'));
document.addEventListener('drop', async (e) => {
  const z = e.target.closest?.('[data-drop]');
  if (!z) return;
  e.preventDefault();
  const f = [...e.dataTransfer.files].find((x) => x.type.startsWith('image/'));
  if (f) sendHomework({ image: await downscale(f) });
});

// ------------------------------------------------------------------ start

async function start() {
  if (!localStorage.getItem(KEY)) return unpaired();
  try {
    const [child, board, profile] = await Promise.all([api('/api/child'), api('/api/board'), api('/api/missions/profile')]);
    S.child = child.name || '';
    S.mascot = { name: board.mascot.name, hue: board.mascot.hue ?? board.mascot.baseHue ?? 174 };
    S.profile = profile;
  } catch (e) { if (e.message === 'unpaired') return; }
  home();
}
start();
