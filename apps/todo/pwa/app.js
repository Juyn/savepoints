// Savepoints · parents' PWA. Plain ES modules, no build.
const KEY = 'savepoints.key';
const CHILD = 'savepoints.child';
const DAYS = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];
const NOTIFY = {
  slot_missed: 'Un créneau se termine avec des oublis',
  slot_done: 'Un créneau est réussi',
  bonus_done: 'Une tâche bonus est faite',
  mandatory_reminder: 'Rappel 15 min avant la fin si une tâche obligatoire reste à faire',
};
const MOODS = { joy: '🤩 Ravi', content: '😊 Content', encourage: '💪 Motivé', neutral: '🙂 Tranquille', pensive: '🤔 Pensif', sad: '😢 Triste' };
const ICONS = [
  [/dent|brosse/i, '🪥'], [/douche|bain|laver/i, '🚿'], [/habill|vêt|pull/i, '👕'], [/pyjama/i, '🩳'],
  [/cartable|sac/i, '🎒'], [/devoir|lire|lecture|écri/i, '✏️'], [/signer|cahier|carnet|mot/i, '✍️'],
  [/piscine|nag/i, '🏊'], [/sport|foot|judo|danse/i, '⚽'], [/goûter|manger|repas/i, '🍎'],
  [/table/i, '🍽️'], [/chambre|ranger/i, '🧸'], [/linge|machine/i, '🧺'], [/poubelle/i, '🗑️'],
  [/appel|téléphon|mamie|papi/i, '📞'], [/médic|sirop/i, '💊'], [/chien|chat|animal/i, '🐾'],
  [/plante|arros/i, '🪴'], [/coiff|cheveux/i, '💇'], [/musique|piano|guitare/i, '🎵'],
];

const $app = document.getElementById('app');
const $tabs = document.getElementById('tabs');
const $children = document.getElementById('children');
let tab = sessionStorage.getItem('tab') || 'today';
let slotsCache = null;
let children = null;
let child = 1;

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const iconFor = (title) => (ICONS.find(([re]) => re.test(title)) || [null, '⭐'])[1];
const isoDay = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);

function toast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { t.hidden = true; }, 2600);
}

async function api(path, method = 'GET', body) {
  const r = await fetch(`${path}${path.includes('?') ? '&' : '?'}child=${child}`, {
    method,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${localStorage.getItem(KEY) || ''}` },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (r.status === 401) { localStorage.removeItem(KEY); start(); throw new Error('unpaired'); }
  const data = await r.json().catch(() => null);
  if (!r.ok) { toast(data?.error || 'Erreur'); throw new Error(data?.error || r.status); }
  return data;
}

async function slots() {
  slotsCache = slotsCache || await api('/api/slots');
  const seen = new Map();
  for (const s of slotsCache) if (!seen.has(s.key)) seen.set(s.key, s.label);
  return [...seen].map(([key, label]) => ({ key, label }));
}

// ------------------------------------------------------------------ children

async function loadChildren() {
  children = await api('/api/children');
  const saved = Number(localStorage.getItem(CHILD));
  if (children.some((c) => c.id === saved)) child = saved;
  $children.hidden = children.length < 2;
  $children.innerHTML = children.map((c) => `<button type="button" data-child="${c.id}" aria-pressed="${c.id === child}">${esc(c.name)}</button>`).join('');
}

// A reload, so that no screen of one child can be left acting on the other's tasks.
function openChild(id) {
  localStorage.setItem(CHILD, id);
  location.reload();
}

$children.addEventListener('click', (e) => {
  const b = e.target.closest('[data-child]');
  if (b) openChild(b.dataset.child);
});

// ------------------------------------------------------------------ pairing

function pairScreen() {
  $tabs.hidden = true;
  $children.hidden = true;
  children = null;
  const token = new URLSearchParams(location.hash.slice(1)).get('pair');
  if (!token) {
    $app.innerHTML = `<section class="card center">
      <h1>Savepoints</h1>
      <p>Ce téléphone n'est pas encore appairé.</p>
      <p class="muted">Demande à un adulte déjà appairé d'afficher un QR code (Réglages › Ajouter un téléphone), ou lance <code>savepoints pair</code> sur la tablette, puis scanne-le avec l'appareil photo.</p>
    </section>`;
    return;
  }
  $app.innerHTML = `<form class="card" id="pair">
    <h1>Bienvenue 👋</h1>
    <label>Nom de ce téléphone<input name="name" required maxlength="40" placeholder="Ex. : Téléphone de Papa" autocomplete="off"></label>
    <button class="primary" type="submit">Appairer ce téléphone</button>
    <p id="pair-status" class="error" role="alert"></p>
  </form>`;
  document.getElementById('pair').addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = new FormData(e.target).get('name');
    const btn = e.target.querySelector('button');
    const status = document.getElementById('pair-status');
    btn.disabled = true;
    btn.textContent = 'Appairage…';
    status.textContent = '';
    const fail = (msg) => { btn.disabled = false; btn.textContent = 'Appairer ce téléphone'; status.textContent = msg; };
    let r, data;
    try {
      const ctl = new AbortController();
      const timer = setTimeout(() => ctl.abort(), 15000);
      r = await fetch('/api/pair', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token, name }), signal: ctl.signal });
      clearTimeout(timer);
      data = await r.json().catch(() => ({}));
    } catch (err) {
      return fail(`La tablette ne répond pas (${err.name === 'AbortError' ? 'délai dépassé' : err.message}). Vérifie le Wi-Fi et réessaie.`);
    }
    if (!r.ok) return fail(data.error === 'this pairing code is not valid anymore' ? 'Ce QR code a expiré ou a déjà servi : demandes-en un nouveau.' : `Erreur ${r.status} : ${data.error || 'inconnue'}`);
    localStorage.setItem(KEY, data.key);
    history.replaceState(null, '', '/');
    toast('Téléphone appairé ✔');
    start();
  });
}

// ------------------------------------------------------------------ today

async function today() {
  const [b, jar] = await Promise.all([api('/api/board'), api('/api/stars')]);
  const taskLi = (t) => `<li class="task ${t.done ? 'done' : ''}">
      <span class="ico">${esc(t.icon)}</span><span class="title">${esc(t.title)}${t.mandatory ? '' : ' <small>(facultatif)</small>'}</span>
      ${t.done ? `<button type="button" class="link" data-uncheck="${t.id}">Annuler</button>` : `<button type="button" class="link" data-check="${t.id}">Fait</button>`}
    </li>`;
  $app.innerHTML = `
    <section class="card mood mood-${b.mood.mood}">
      <div><strong>${esc(b.mascot.name)}</strong> · ${MOODS[b.mood.mood] || b.mood.mood}${b.holiday ? ' <span class="pill">🏖️ Vacances</span>' : ''}</div>
      <div class="muted">${esc(b.mood.reason)}</div>
    </section>
    ${b.slots.map((s) => `<section class="card">
      <header class="row"><h2>${esc(s.label)}</h2><span class="pill ${s.status}">${s.start}–${s.end} · ${s.done}/${s.total}</span></header>
      <ul class="tasks">${s.tasks.map(taskLi).join('') || '<li class="muted">Rien de prévu</li>'}</ul></section>`).join('')}
    ${b.dayTasks.length ? `<section class="card"><h2>Dans la journée</h2><ul class="tasks">${b.dayTasks.map(taskLi).join('')}</ul></section>` : ''}
    <section class="card"><h2>Bonus du jour</h2>
      ${b.bonusDone.length ? `<ul class="tasks">${b.bonusDone.map((x) => `<li class="task done"><span class="ico">${esc(x.icon)}</span><span class="title">${esc(x.title)}<small>${'⭐'.repeat(x.effort)} · ${x.doneAt.slice(11, 16)}</small></span><button type="button" class="link" data-uncheck="${x.taskId}">Annuler</button></li>`).join('')}</ul>` : '<p class="muted">Pas encore de bonus aujourd\'hui.</p>'}
    </section>
    ${jarCard(jar)}`;
}

// ------------------------------------------------------------------ star jar

function jarCard(jar) {
  return `<section class="card" id="jar">
    <header class="row"><h2>Cagnotte</h2><span class="jar-total">${jar.balance} ⭐</span></header>
    <form class="row inline" id="spend">
      <input name="amount" type="number" inputmode="numeric" min="1" max="${jar.balance}" required placeholder="Étoiles" aria-label="Nombre d'étoiles" ${jar.balance ? '' : 'disabled'}>
      <input name="note" maxlength="80" placeholder="Récompense (facultatif)" aria-label="Récompense" ${jar.balance ? '' : 'disabled'}>
      <button type="submit" ${jar.balance ? '' : 'disabled'}>Retirer</button>
    </form>
    <button type="button" class="link danger" id="jar-empty" ${jar.balance ? '' : 'disabled'}>Vider la cagnotte</button>
    ${jar.history?.length ? `<ul class="tasks">${jar.history.map((m) => `<li class="task"><span class="ico">${esc(m.icon)}</span>
      <span class="title">${esc(m.title)}<small>${new Date(m.at).toLocaleString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}${m.by ? ' · ' + esc(m.by) : ''}</small></span>
      <span class="${m.stars > 0 ? 'gain' : 'loss'}">${m.stars > 0 ? '+' : '−'}${Math.abs(m.stars)} ⭐</span></li>`).join('')}</ul>` : ''}
  </section>`;
}

$app.addEventListener('submit', async (e) => {
  if (e.target.id !== 'spend') return;
  e.preventDefault();
  const f = e.target;
  await api('/api/stars/spend', 'POST', { amount: Number(f.amount.value), note: f.note.value });
  toast(`${f.amount.value} ⭐ retirées`);
  show('today');
});

// ------------------------------------------------------------------ add a one-off task

async function add() {
  const ss = await slots();
  const tasks = (await api('/api/tasks?kind=oneoff')).filter((t) => t.repeat.length || t.date >= isoDay(new Date()));
  const tomorrow = new Date(Date.now() + 86400000);
  $app.innerHTML = `
    <form class="card" id="add">
      <h1>Nouvelle tâche</h1>
      <label>Quoi ?<div class="row"><input name="icon" class="icon-input" value="⭐" maxlength="4" aria-label="Icône"><input name="title" required maxlength="120" placeholder="Ex. : Signer le carnet" autocomplete="off"></div></label>
      <fieldset><legend>Quand ?</legend>
        <div class="seg">
          <label><input type="radio" name="when" value="${isoDay(new Date())}" checked>Aujourd'hui</label>
          <label><input type="radio" name="when" value="${isoDay(tomorrow)}">Demain</label>
          <label><input type="radio" name="when" value="date">Date…</label>
        </div>
        <input type="date" name="date" hidden>
        <select name="slot"><option value="">Dans la journée</option>${ss.map((s) => `<option value="${esc(s.key)}">${esc(s.label)}</option>`).join('')}</select>
      </fieldset>
      <fieldset><legend>Répéter</legend>
        <div class="days">${DAYS.map((d, i) => `<label><input type="checkbox" name="repeat" value="${i}"><span>${d}</span></label>`).join('')}</div>
      </fieldset>
      <label class="switch"><input type="checkbox" name="mandatory" checked> Obligatoire</label>
      <label class="switch"><input type="checkbox" name="school"> Associée à l'école</label>
      <button class="primary" type="submit">Ajouter</button>
    </form>
    <section class="card"><h2>Tâches prévues</h2>
      <ul class="tasks">${tasks.map((t) => `<li class="task"><span class="ico">${esc(t.icon)}</span>
        <span class="title">${esc(t.title)}<small>${t.repeat.length ? 'Chaque ' + t.repeat.map((d) => DAYS[d]).join(', ') : new Date(t.date + 'T12:00').toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })}${t.slot ? ' · ' + esc((ss.find((s) => s.key === t.slot) || {}).label || t.slot) : ''}${t.school ? ' · école' : ''}</small></span>
        <button type="button" class="link danger" data-delete="${t.id}">Supprimer</button></li>`).join('') || '<li class="muted">Aucune.</li>'}</ul>
    </section>`;
  const f = document.getElementById('add');
  let iconTouched = false;
  f.icon.addEventListener('input', () => { iconTouched = true; });
  f.title.addEventListener('input', () => { if (!iconTouched) f.icon.value = iconFor(f.title.value); });
  f.addEventListener('change', () => { f.date.hidden = f.when.value !== 'date'; f.date.required = !f.date.hidden; });
  f.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(f);
    await api('/api/tasks', 'POST', {
      kind: 'oneoff', title: fd.get('title'), icon: fd.get('icon'),
      date: fd.get('when') === 'date' ? fd.get('date') : fd.get('when'),
      slot: fd.get('slot') || null, repeat: fd.getAll('repeat').map(Number), mandatory: fd.get('mandatory') === 'on',
      school: fd.get('school') === 'on',
    });
    toast('Tâche ajoutée ✔');
    add();
  });
}

// ------------------------------------------------------------------ routines and bonus catalog

async function plan() {
  const [ss, routines, bonus] = await Promise.all([slots(), api('/api/tasks?kind=routine'), api('/api/tasks?kind=bonus')]);
  $app.innerHTML = `
    ${ss.map((s) => `<section class="card"><h2>${esc(s.label)}</h2>
      <ul class="tasks" data-order>${routines.filter((t) => t.slot === s.key).map((t) => `<li class="task" data-id="${t.id}">${moveButtons()}<span class="ico">${esc(t.icon)}</span><span class="title">${esc(t.title)}<label class="switch"><input type="checkbox" data-school="${t.id}" ${t.school ? 'checked' : ''}> Associée à l'école</label></span>
        <button type="button" class="link danger" data-delete="${t.id}">Retirer</button></li>`).join('')}</ul>
      <form class="stack" data-routine="${esc(s.key)}"><div class="row inline"><input name="title" required placeholder="Ajouter une tâche" maxlength="120"><button type="submit">+</button></div>
        <label class="switch"><input type="checkbox" name="school"> Associée à l'école</label></form>
    </section>`).join('')}
    <section class="card"><h2>Tâches bonus</h2>
      <p class="muted">Touche une vignette pour la rendre obligatoire aujourd'hui ou la retirer. ◀ ▶ changent l'ordre, le même que sur la tablette.</p>
      <ul class="bonus-grid" data-order>${bonus.map((t) => `<li data-id="${t.id}">
        <button type="button" class="bonus-tile" data-bonus-open="${t.id}">
          <span class="ico">${esc(t.icon)}</span><span class="name">${esc(t.title)}</span><span class="stars">${'⭐'.repeat(t.effort)}</span>
        </button>
        <span class="move row-move"><button type="button" data-move="-1" aria-label="Avant">◀</button><button type="button" data-move="1" aria-label="Après">▶</button></span>
      </li>`).join('')}</ul>
      <dialog id="bonus-sheet" class="sheet"></dialog>
      <button type="button" class="bonus-new" id="bonus-new">＋ Nouvelle tâche bonus</button>
    </section>`;
  $app.querySelectorAll('form[data-routine]').forEach((f) => f.addEventListener('submit', async (e) => {
    e.preventDefault();
    await api('/api/tasks', 'POST', { kind: 'routine', slot: f.dataset.routine, title: f.title.value, icon: iconFor(f.title.value), school: f.school.checked });
    plan();
  }));
  $app.querySelectorAll('input[data-school]').forEach((i) => i.addEventListener('change', async () => {
    try {
      await api(`/api/tasks/${i.dataset.school}`, 'PATCH', { school: i.checked });
    } catch {
      i.checked = !i.checked;   // api() already toasted the error
      return;
    }
    toast('Enregistré');
  }));
  const sheet = document.getElementById('bonus-sheet');
  $app.querySelectorAll('[data-bonus-open]').forEach((b) => b.addEventListener('click', () => {
    const t = bonus.find((x) => x.id === Number(b.dataset.bonusOpen));
    sheet.innerHTML = `<div class="sheet-icon">${esc(t.icon)}</div>
      <h2>${esc(t.title)}</h2><p class="center">${'⭐'.repeat(t.effort)}</p>
      ${t.steps ? `<ul class="muted">${t.steps.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>` : ''}
      <label>Obligatoire aujourd'hui, sur :<select data-require-slot="${t.id}"><option value="">Dans la journée</option>${ss.map((s) => `<option value="${esc(s.key)}">${esc(s.label)}</option>`).join('')}</select></label>
      <button type="button" class="primary" data-require="${t.id}">Rendre obligatoire aujourd'hui</button>
      <div class="row"><button type="button" class="link danger" data-delete="${t.id}">Retirer du catalogue</button>
        <button type="button" data-close-sheet>Fermer</button></div>`;
    sheet.showModal();
  }));
  sheet.addEventListener('click', (e) => { if (e.target === sheet || e.target.closest('[data-close-sheet]')) sheet.close(); });
  document.getElementById('bonus-new').addEventListener('click', () => {
    sheet.innerHTML = `<form id="bonus-add" class="stack" method="dialog">
      <h2>Nouvelle tâche bonus</h2>
      <label>Quoi ?<div class="row"><input name="icon" class="icon-input" value="⭐" maxlength="4" aria-label="Icône">
        <input name="title" required maxlength="120" placeholder="Ex. : Nourrir le chat" autocomplete="off"></div></label>
      <fieldset><legend>Étoiles gagnées (selon l'effort)</legend>
        <div class="seg">${[1, 2, 3].map((n) => `<label><input type="radio" name="effort" value="${n}" ${n === 1 ? 'checked' : ''}>${'⭐'.repeat(n)}</label>`).join('')}</div>
      </fieldset>
      <label>Étapes (facultatif, une par ligne)<textarea name="steps" rows="3" placeholder="Ex. : Remplir la gamelle&#10;Changer l'eau"></textarea></label>
      <button class="primary" type="submit">Ajouter au catalogue</button>
      <button type="button" data-close-sheet>Annuler</button>
    </form>`;
    const f = document.getElementById('bonus-add');
    let iconTouched = false;
    f.icon.addEventListener('input', () => { iconTouched = true; });
    f.title.addEventListener('input', () => { if (!iconTouched) f.icon.value = iconFor(f.title.value); });
    f.addEventListener('submit', async (e) => {
      e.preventDefault();
      await api('/api/tasks', 'POST', {
        kind: 'bonus', title: f.title.value, icon: f.icon.value || iconFor(f.title.value), effort: Number(f.effort.value),
        steps: f.steps.value.split('\n').map((s) => s.trim()).filter(Boolean),
      });
      sheet.close();
      toast('Tâche bonus ajoutée ✔');
      plan();
    });
    sheet.showModal();
    f.title.focus();
  });
}

// Order of a list: ▲ / ▼ move an item by one place; the new order is saved at once.
const moveButtons = () => `<span class="move"><button type="button" data-move="-1" aria-label="Monter">▲</button><button type="button" data-move="1" aria-label="Descendre">▼</button></span>`;

$app.addEventListener('click', async (e) => {
  const btn = e.target.closest('[data-move]');
  if (!btn) return;
  e.stopImmediatePropagation();
  const li = btn.closest('li[data-id]');
  const list = li.parentElement;
  const other = btn.dataset.move === '-1' ? li.previousElementSibling : li.nextElementSibling;
  if (!other) return;
  if (btn.dataset.move === '-1') list.insertBefore(li, other); else list.insertBefore(other, li);
  btn.focus();
  await api('/api/tasks/order', 'PUT', { ids: [...list.querySelectorAll(':scope > li[data-id]')].map((x) => Number(x.dataset.id)) });
}, true);

// ------------------------------------------------------------------ settings: notifications, devices, mascot

const NIGHT_DAYS = [['mon', 'Lundi'], ['tue', 'Mardi'], ['wed', 'Mercredi'], ['thu', 'Jeudi'], ['fri', 'Vendredi'],
  ['sat', 'Samedi'], ['sun', 'Dimanche']];

// « du 19/12 au 4/1 », with the year only when a bound isn't in the current year.
function localToday() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function periodText(p) {
  const year = new Date().getFullYear();
  const d = (iso) => {
    const [y, m, day] = iso.split('-').map(Number);
    return `${day}/${m}${y === year ? '' : '/' + y}`;
  };
  return `du ${d(p.from)} au ${d(p.to)}`;
}

async function settings() {
  const [me, devices, b, child, voice, night, holidays] = await Promise.all([api('/api/me'), api('/api/devices'), api('/api/board'),
    api('/api/child'), api('/api/voice'), api('/api/night-lock').catch(() => null), api('/api/holidays').catch(() => null)]);
  let nicknames = [...child.nicknames];
  const pushOk = 'serviceWorker' in navigator && 'PushManager' in window;
  $app.innerHTML = `
    <section class="card"><h2>Notifications</h2>
      ${!isSecureContext ? '<p class="muted">Les notifications demandent une adresse en HTTPS (voir le README).</p>' : !pushOk ? '<p class="muted">Ce navigateur ne gère pas les notifications push. Installe l\'appli depuis Chrome (menu › Installer l\'application).</p>' : ''}
      <div class="row"><span>${me.push ? '🔔 Activées sur ce téléphone' : '🔕 Désactivées sur ce téléphone'}</span>
        <button type="button" id="push-toggle" ${pushOk ? '' : 'disabled'}>${me.push ? 'Désactiver' : 'Activer'}</button></div>
      <fieldset ${me.push ? '' : 'disabled'}><legend>Me prévenir quand…</legend>
        ${Object.entries(NOTIFY).map(([k, label]) => `<label class="switch"><input type="checkbox" name="notify" value="${k}" ${me.notify.includes(k) ? 'checked' : ''}> ${label}</label>`).join('')}
      </fieldset>
      ${me.push ? '<button type="button" class="link" id="push-test">Envoyer une notification de test</button>' : ''}
    </section>
    <section class="card"><h2>Téléphones appairés</h2>
      <ul class="tasks">${devices.map((d) => `<li class="task"><span class="ico">📱</span><span class="title">${esc(d.name)}${d.id === me.id ? ' <small>(ce téléphone)</small>' : ''}
        <small>${d.lastSeen ? 'Vu le ' + new Date(d.lastSeen).toLocaleString('fr-FR') : ''}</small></span>
        <button type="button" class="link danger" data-revoke="${d.id}">Retirer</button></li>`).join('')}</ul>
      <button type="button" id="pair-new">Ajouter un téléphone</button>
      <div id="qr"></div>
    </section>
    <section class="card"><h2>L'enfant</h2>
      <form id="child" class="stack">
        <label>Prénom<input name="name" value="${esc(child.name)}" maxlength="30" autocomplete="off"></label>
        <div><span class="label">Surnoms</span>
          <div class="chips" id="nicknames"></div>
          <div class="row"><input name="nick" maxlength="30" placeholder="Ajouter un surnom" autocomplete="off">
            <button type="button" id="nick-add">Ajouter</button></div></div>
        <p class="muted">${esc(b.mascot.name)} les utilise de temps en temps dans ses petites phrases. Ils restent sur la tablette
          et sont envoyés à Claude (Anthropic) quand ses phrases sont écrites.</p>
        <button type="submit">Enregistrer</button>
      </form>
      <label class="switch"><input type="checkbox" id="bonus-access" ${b.bonusAccess !== 'free' ? 'checked' : ''}> Bonus seulement une fois la routine finie</label>
      <p class="muted">Sinon, les tâches bonus restent accessibles à tout moment.</p>
      <p class="muted" id="voice-status">${voiceText(voice)}</p>
    </section>
    <section class="card"><h2>Ajouter un enfant</h2>
      <form id="child-add" class="row inline">
        <input name="name" required maxlength="30" placeholder="Prénom" aria-label="Prénom" autocomplete="off">
        <button type="submit">Ajouter</button>
      </form>
      <p class="muted">Chaque enfant a ses routines, ses étoiles et sa mascotte. Les vacances, la nuit et les téléphones sont communs.</p>
    </section>
    <section class="card"><h2>Nuit de Pistache</h2>
      ${!night ? '<p class="muted">Indisponible pour le moment.</p>' : `<form id="night" class="stack">
        ${NIGHT_DAYS.map(([k, label]) => `<div class="row" data-day="${k}"><label class="switch"><input type="checkbox" name="on-${k}" ${night.days[k] ? 'checked' : ''}> ${label}</label>
          <input type="time" name="start-${k}" value="${esc(night.days[k]?.start ?? '22:00')}" aria-label="${label} : début">
          <input type="time" name="end-${k}" value="${esc(night.days[k]?.end ?? '07:30')}" aria-label="${label} : fin"></div>`).join('')}
        <label>Code<input name="pin" inputmode="numeric" maxlength="4" autocomplete="off"
          placeholder="${night.pinSet ? '••••' : 'Choisir un code'}"></label>
        ${night.pinSet ? '' : '<p class="muted">Le verrou n\'est actif qu\'avec un code.</p>'}
        <button type="submit">Enregistrer</button>
      </form>`}
    </section>
    <section class="card"><h2>Vacances</h2>
      ${!holidays ? '<p class="muted">Indisponible pour le moment.</p>' : `<ul class="tasks" id="holidays">${holidays.periods.map((p, i) => [p, i]).filter(([p]) => p.to >= localToday()).map(([p, i]) => `<li class="task"><span class="title">${esc(periodText(p))}</span>
          <button type="button" class="link danger" data-holiday-del="${i}">Supprimer</button></li>`).join('') || '<li class="muted">Aucune période.</li>'}</ul>
        <form id="holiday-add" class="row inline">
          <input type="date" name="from" required aria-label="Début">
          <input type="date" name="to" required aria-label="Fin">
          <button type="submit">Ajouter</button>
        </form>
        <p class="muted">Pendant les vacances, les tâches « associées à l'école » disparaissent.</p>`}
    </section>
    <section class="card"><h2>La mascotte</h2>
      <form id="mascot" class="stack">
        <label>Nom<input name="name" value="${esc(b.mascot.name)}" maxlength="24"></label>
        <label class="switch"><input type="checkbox" name="autoHue" ${b.mascot.autoHue ? 'checked' : ''}>
          Couleur surprise toutes les heures</label>
        <label>Couleur choisie<input type="range" name="hue" min="0" max="359" value="${b.mascot.baseHue ?? b.mascot.hue}"></label>
        <div class="swatch" style="--h:${b.mascot.baseHue ?? b.mascot.hue}"></div>
        <p class="muted">Quand ${esc(b.mascot.name)} est contente, elle devient arc-en-ciel, d'autant plus qu'elle est joyeuse.</p>
        <button type="submit">Enregistrer</button>
      </form>
    </section>`;

  document.getElementById('push-toggle')?.addEventListener('click', async () => {
    if (me.push) { await api('/api/me/push', 'PUT', { subscription: null }); return settings(); }
    if (await Notification.requestPermission() !== 'granted') return toast('Notifications refusées dans le navigateur');
    const { publicKey } = await api('/api/vapid');
    const reg = await navigator.serviceWorker.ready;
    const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: publicKey });
    await api('/api/me/push', 'PUT', { subscription: sub.toJSON() });
    toast('Notifications activées 🔔');
    settings();
  });
  document.getElementById('push-test')?.addEventListener('click', async () => {
    const r = await api('/api/me/test-push', 'POST');
    toast(r.sent ? 'Envoyée !' : 'Rien envoyé');
  });
  $app.querySelectorAll('input[name="notify"]').forEach((i) => i.addEventListener('change', () => {
    api('/api/me/notify', 'PUT', { kinds: [...$app.querySelectorAll('input[name="notify"]:checked')].map((x) => x.value) });
  }));
  document.getElementById('bonus-access').addEventListener('change', async (e) => {
    try {
      await api('/api/bonus-access', 'PUT', { access: e.target.checked ? 'after_routine' : 'free' });
    } catch {
      e.target.checked = !e.target.checked;   // api() already toasted the error
      return;
    }
    toast('Enregistré');
  });
  document.getElementById('night')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const f = e.target;
    const body = { days: {} };
    for (const [k] of NIGHT_DAYS) {
      body.days[k] = f[`on-${k}`].checked ? { start: f[`start-${k}`].value, end: f[`end-${k}`].value } : null;
    }
    const pin = f.pin.value.trim();
    if (pin) {
      if (!/^\d{4}$/.test(pin)) return toast('Le code doit faire 4 chiffres');
      body.pin = pin;
    }
    try { await api('/api/night-lock', 'PUT', body); } catch { return; }   // api() already toasted the error
    toast('Enregistré');
    settings();
  });
  if (holidays) {
    const saveHolidays = async (periods) => {
      try { await api('/api/holidays', 'PUT', { periods }); } catch { return; }   // api() already toasted the error
      toast('Enregistré');
      settings();
    };
    document.getElementById('holiday-add').addEventListener('submit', (e) => {
      e.preventDefault();
      const { from, to } = e.target;
      if (to.value < from.value) return toast('La fin doit être après le début');
      saveHolidays([...holidays.periods, { from: from.value, to: to.value }]);
    });
    document.getElementById('holidays').addEventListener('click', (e) => {
      const x = e.target.closest('[data-holiday-del]');
      if (x) saveHolidays(holidays.periods.filter((_, i) => i !== Number(x.dataset.holidayDel)));
    });
  }
  document.getElementById('pair-new').addEventListener('click', async () => {
    const p = await api('/api/pairing', 'POST');
    const qr = window.qrcode(0, 'M');
    qr.addData(p.url);
    qr.make();
    document.getElementById('qr').innerHTML = `${qr.createSvgTag({ cellSize: 6, margin: 2, scalable: true })}
      <p class="muted center">À scanner avec le nouveau téléphone. Valable 10 minutes, une seule fois.</p>`;
  });
  document.getElementById('child-add').addEventListener('submit', async (e) => {
    e.preventDefault();
    const button = e.target.querySelector('button');
    button.disabled = true;
    try {
      openChild((await api('/api/children', 'POST', { name: e.target.name.value })).id);
    } catch { button.disabled = false; }   // api() already toasted the error
  });
  const cf = document.getElementById('child');
  const drawNicks = () => {
    document.getElementById('nicknames').innerHTML = nicknames.length
      ? nicknames.map((n, i) => `<span class="chip">${esc(n)}<button type="button" aria-label="Retirer ${esc(n)}" data-nick="${i}">✕</button></span>`).join('')
      : '<span class="muted">Aucun pour l\'instant</span>';
  };
  const addNick = () => {
    const n = cf.nick.value.trim();
    if (n && !nicknames.includes(n)) nicknames.push(n);
    cf.nick.value = '';
    drawNicks();
  };
  drawNicks();
  document.getElementById('nick-add').addEventListener('click', addNick);
  cf.nick.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); addNick(); } });
  document.getElementById('nicknames').addEventListener('click', (e) => {
    const x = e.target.closest('[data-nick]');
    if (x) { nicknames.splice(Number(x.dataset.nick), 1); drawNicks(); }
  });
  cf.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (cf.nick.value.trim()) addNick();
    const saved = await api('/api/child', 'PUT', { name: cf.name.value, nicknames });
    nicknames = [...saved.nicknames];
    drawNicks();
    await loadChildren();
    toast('Enregistré ✔');
  });

  const mf = document.getElementById('mascot');
  mf.hue.addEventListener('input', () => mf.querySelector('.swatch').style.setProperty('--h', mf.hue.value));
  mf.addEventListener('submit', async (e) => {
    e.preventDefault();
    await api('/api/mascot', 'PUT', { name: mf.name.value, hue: Number(mf.hue.value), autoHue: mf.autoHue.checked });
    toast('Mascotte mise à jour ✔');
  });
}

function voiceText(v) {
  if (v.status === 'on') {
    return v.generatedAt
      ? `🗣️ Ses phrases sont écrites par Claude (dernière fois : ${new Date(v.generatedAt).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}).`
      : '🗣️ Ses phrases sont en cours d\'écriture par Claude.';
  }
  if (v.status.startsWith('en pause')) return `🗣️ Phrases de Claude ${esc(v.status)}. En attendant, elle dit ses phrases habituelles.`;
  return '🗣️ Phrases habituelles (Claude n\'est pas configuré sur la tablette).';
}

// ------------------------------------------------------------------ shared actions

$app.addEventListener('click', async (e) => {
  if (e.target.closest('#jar-empty')) {
    if (!confirm('Vider toute la cagnotte ?')) return;
    await api('/api/stars/spend', 'POST', { all: true, note: 'Cagnotte vidée' });
    toast('Cagnotte vidée');
    return show('today');
  }
  const el = e.target.closest('[data-check],[data-uncheck],[data-delete],[data-require],[data-revoke]');
  if (!el) return;
  const d = el.dataset;
  if (d.check) await api(`/api/tasks/${d.check}/check`, 'POST');
  if (d.uncheck) await api(`/api/tasks/${d.uncheck}/uncheck`, 'POST');
  if (d.delete) { if (!confirm('Supprimer cette tâche ?')) return; await api(`/api/tasks/${d.delete}`, 'DELETE'); }
  if (d.require) {
    const slot = $app.querySelector(`[data-require-slot="${d.require}"]`).value || null;
    await api(`/api/bonus/${d.require}/require`, 'POST', { date: isoDay(new Date()), slot });
    toast('Ajoutée aux tâches du jour ✔');
  }
  if (d.revoke) { if (!confirm('Retirer ce téléphone ?')) return; await api(`/api/devices/${d.revoke}`, 'DELETE'); }
  show(tab);
});

$tabs.addEventListener('click', (e) => {
  const b = e.target.closest('[data-tab]');
  if (b) show(b.dataset.tab);
});

const SCREENS = { today, add, plan, settings };
async function show(name) {
  tab = name;
  sessionStorage.setItem('tab', name);
  $tabs.querySelectorAll('[data-tab]').forEach((b) => b.setAttribute('aria-current', b.dataset.tab === name ? 'page' : 'false'));
  try {
    if (!children) await loadChildren();
    await SCREENS[name]();
  } catch (err) { if (err.message !== 'unpaired') console.error(err); }
}

function start() {
  if (!localStorage.getItem(KEY)) return pairScreen();
  $tabs.hidden = false;
  show(tab);
}

if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js');
document.addEventListener('visibilitychange', () => { if (!document.hidden && tab === 'today' && localStorage.getItem(KEY)) show('today'); });
start();
