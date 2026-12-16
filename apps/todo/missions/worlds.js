// The worlds of the missions: one hand-drawn backdrop each, in the same "picture book" style
// (soft flat colours, dark rounded outlines, 330×190). The universe names are the real ones the child
// knows (Minecraft, Pokémon…), the pictures stay our own: no franchise characters or art.
// `token` is what fills up in the scene as the child answers (planks, blocks, goals…).

const OUT = 'stroke="#3a2a33" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"';

// ---- block world: pixel textures (8×8 "pixels" per block), drawn here, no game asset copied.
function rng(seed) { let s = seed; return () => ((s = (s * 16807) % 2147483647) / 2147483647); }
function tex(id, size, palette, seed, top = null) {
  const r = rng(seed); const px = size / 8; let cells = '';
  for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) {
    let pal = palette;
    if (top && (y < 2 || (y === 2 && r() < 0.5))) pal = top;
    cells += `<rect x="${x * px}" y="${y * px}" width="${px + 0.2}" height="${px + 0.2}" fill="${pal[Math.floor(r() * pal.length)]}"/>`;
  }
  return `<pattern id="${id}" width="${size}" height="${size}" patternUnits="userSpaceOnUse">${cells}</pattern>`;
}
function ore(id, size, seed, color) {
  const r = rng(seed); const px = size / 8; let cells = '';
  for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) {
    const stone = ['#8c8c8c', '#7a7a7a', '#9a9a9a', '#858585'];
    const hit = ((x === 2 || x === 3) && (y === 2 || y === 3)) || ((x === 5 || x === 6) && (y === 4 || y === 5)) || (x === 2 && y === 6);
    cells += `<rect x="${x * px}" y="${y * px}" width="${px + 0.2}" height="${px + 0.2}" fill="${hit ? color[Math.floor(r() * color.length)] : stone[Math.floor(r() * 4)]}"/>`;
  }
  return `<pattern id="${id}" width="${size}" height="${size}" patternUnits="userSpaceOnUse">${cells}</pattern>`;
}
const B = 20; // block size in the 330×190 scene
const blk = (x, y, fill, n = 1, m = 1) => `<rect x="${x}" y="${y}" width="${B * n}" height="${B * m}" fill="url(#${fill})"/>`;
function blockWorld() {
  const defs = [
    tex('mc-grass', B, ['#7a5230', '#8a5d36', '#6b4628', '#93653c'], 3, ['#5fae3a', '#6cbf44', '#52a032', '#77c94e']),
    tex('mc-dirt', B, ['#7a5230', '#8a5d36', '#6b4628', '#93653c'], 7),
    tex('mc-stone', B, ['#8c8c8c', '#7a7a7a', '#9a9a9a', '#858585'], 11),
    tex('mc-log', B, ['#6b4a2a', '#5a3d22', '#7a5532'], 13),
    tex('mc-leaf', B, ['#3f8f2f', '#357d27', '#4aa338', '#2f6f22'], 17),
    tex('mc-plank', B, ['#b8894f', '#a67a44', '#c49558'], 19),
    ore('mc-diamond', B, 23, ['#5ef0e6', '#2fd4c9', '#bafcf6']),
    ore('mc-gold', B, 29, ['#ffd94a', '#f2b62e']),
    ore('mc-coal', B, 31, ['#2b2b2b', '#3a3a3a']),
  ].join('');
  // terrain: columns of [height in blocks]
  const cols = [3, 3, 4, 4, 3, 3, 3, 3, 3, 3, 3, 4, 5, 5, 4, 4, 3];
  let ground = '';
  cols.forEach((h, i) => {
    const x = i * B; const top = 190 - h * B;
    ground += blk(x, top, 'mc-grass');
    ground += blk(x, top + B, 'mc-dirt');
    for (let k = 2; k < h; k++) ground += blk(x, top + k * B, k === 2 && i % 5 === 3 ? 'mc-diamond' : k === 2 && i % 7 === 1 ? 'mc-gold' : k === 2 && i % 4 === 2 ? 'mc-coal' : 'mc-stone');
  });
  // a tree on column 1 and a little house on columns 9-11
  const tTop = 190 - cols[1] * B;
  const tree = blk(B, tTop - 3 * B, 'mc-log', 1, 3) + blk(0, tTop - 5 * B, 'mc-leaf', 3, 2) + blk(B, tTop - 6 * B, 'mc-leaf');
  const hTop = 190 - 3 * B;
  const house = blk(9 * B, hTop - 2 * B, 'mc-plank', 3, 2) + `<rect x="${10 * B + 4}" y="${hTop - B - 4}" width="${B - 8}" height="${B + 4}" fill="#4a3220"/>`
    + `<path d="M${9 * B - 6} ${hTop - 2 * B} L${10.5 * B} ${hTop - 3.3 * B} L${12 * B + 6} ${hTop - 2 * B}Z" fill="url(#mc-log)"/>`;
  const torch = `<rect x="${7 * B + 9}" y="${190 - 3 * B - 14}" width="4" height="14" fill="#7a5532"/><rect x="${7 * B + 8}" y="${190 - 3 * B - 19}" width="6" height="6" fill="#ffcc33"/>`;
  const clouds = `<g fill="#ffffff" opacity=".95"><rect x="40" y="22" width="66" height="12"/><rect x="52" y="14" width="34" height="10"/><rect x="200" y="34" width="54" height="10"/><rect x="212" y="26" width="24" height="10"/></g>`;
  const pick = `<g transform="translate(286 30) rotate(-20)"><rect x="-2" y="0" width="5" height="34" fill="#7a5532"/><rect x="-16" y="-4" width="34" height="7" fill="#5ef0e6" stroke="#1f7f78" stroke-width="1.5"/><rect x="-18" y="1" width="6" height="6" fill="#5ef0e6" stroke="#1f7f78" stroke-width="1.5"/><rect x="13" y="1" width="6" height="6" fill="#5ef0e6" stroke="#1f7f78" stroke-width="1.5"/></g>`;
  return `<defs>${defs}</defs><rect width="330" height="190" fill="#8ec9ff"/><rect width="330" height="80" fill="#79bcff"/>
    <rect x="258" y="14" width="26" height="26" fill="#fff6a8"/><rect x="262" y="18" width="18" height="18" fill="#fffbd6"/>${clouds}${pick}
    <g shape-rendering="crispEdges">${tree}${house}${ground}${torch}</g>
    <g fill="#5ef0e6" stroke="#1f7f78" stroke-width="1.5"><path d="M120 92 l6 -6 l6 6 l-6 8Z"/><path d="M196 104 l5 -5 l5 5 l-5 7Z"/></g>`;
}

// ---- pocket creatures route: tall grass, our own creatures and capture ball, a badge.
function creatureRoute() {
  const grass = (x, y, s = 1) => `<path transform="translate(${x} ${y}) scale(${s})" d="M0 16 L4 0 L8 12 L12 -2 L16 12 L20 2 L24 16Z" fill="#3f9e3a" stroke="#1f5e22" stroke-width="2" stroke-linejoin="round"/>`;
  let tall = '';
  for (let i = 0; i < 7; i++) tall += grass(150 + (i % 4) * 22, 132 + Math.floor(i / 4) * 12, 1);
  const eye = (x, y) => `<ellipse cx="${x}" cy="${y}" rx="3.2" ry="4" fill="#1d1740"/><circle cx="${x + 1}" cy="${y - 1.5}" r="1.3" fill="#fff"/>`;
  return `<defs><linearGradient id="g-poke" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7cc8ff"/><stop offset="1" stop-color="#d8f1ff"/></linearGradient></defs>
    <rect width="330" height="190" fill="url(#g-poke)"/>
    <ellipse cx="70" cy="34" rx="30" ry="10" fill="#fff"/><ellipse cx="92" cy="28" rx="20" ry="10" fill="#fff"/><ellipse cx="250" cy="24" rx="32" ry="10" fill="#fff"/>
    <path d="M0 104 Q60 70 130 96 Q200 64 330 92 V190 H0Z" fill="#a6dd84" ${OUT}/>
    <g ${OUT}><rect x="232" y="56" width="62" height="34" fill="#fff4e0"/><path d="M226 58 L263 36 L300 58Z" fill="#ff6b5c"/><rect x="256" y="70" width="14" height="20" fill="#7cc8ff"/>
      <circle cx="263" cy="48" r="6" fill="#ffd84d"/></g>
    <path d="M0 128 Q110 112 210 132 T330 124 V190 H0Z" fill="#7fcf5e" ${OUT}/>
    <path d="M40 190 Q70 150 120 138 Q160 130 200 140" fill="none" stroke="#e8cf9a" stroke-width="16" stroke-linecap="round"/>
    <g ${OUT}><rect x="196" y="98" width="5" height="30" fill="#a8743f"/><rect x="180" y="92" width="38" height="16" rx="3" fill="#d9a066"/></g>
    <text x="199" y="104" font-size="9" font-weight="900" text-anchor="middle" fill="#5a3a1a" font-family="sans-serif">ROUTE 1</text>
    ${tall}
    <g ${OUT}><path d="M262 150 Q262 124 282 122 Q302 124 302 150Z" fill="#7fd36b"/><path d="M282 122 Q276 104 288 98 Q292 112 282 122Z" fill="#4fae5a"/><path d="M282 122 Q296 108 306 114 Q296 122 282 122Z" fill="#4fae5a"/></g>
    ${eye(274, 136)}${eye(290, 136)}<path d="M279 144 q3 3 6 0" fill="none" stroke="#1d1740" stroke-width="2" stroke-linecap="round"/>
    <g ${OUT}><path d="M226 178 Q226 156 244 156 Q262 156 256 178Z" fill="#6cc6ff"/><path d="M244 156 Q248 142 256 148 Q252 154 244 156Z" fill="#6cc6ff"/></g>
    ${eye(238, 167)}${eye(250, 167)}
    <g transform="translate(118 160)" ${OUT}><circle r="11" fill="#fff"/><path d="M-11 0 A11 11 0 0 1 11 0Z" fill="#3f7bff"/><path d="M-11 0 H11"/><circle r="4" fill="#ffd84d"/></g>
    <g transform="translate(30 70)" ${OUT}><path d="M0 -12 L4 -4 L13 -3 L6 3 L8 12 L0 7 L-8 12 L-6 3 L-13 -3 L-4 -4Z" fill="#ffd84d"/></g>`;
}

const DRAWN = {
  dinos: {
    label: 'Dinosaures', emoji: '🦕', token: '🦴', tokenLabel: 'os', color: '#ffe2b8',
    svg: `<defs><linearGradient id="g-dinos" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffd59a"/><stop offset="1" stop-color="#ffe9c7"/></linearGradient></defs>
      <rect width="330" height="190" fill="url(#g-dinos)"/><circle cx="270" cy="38" r="20" fill="#fff4c2"/>
      <path d="M150 120 L200 40 L215 40 L265 120Z" fill="#a0675a" ${OUT}/>
      <path d="M200 40 Q207 30 215 40 L210 60 L204 52 L198 62Z" fill="#ff7a4d" ${OUT}/>
      <circle cx="205" cy="22" r="7" fill="#e9d9d2"/><circle cx="216" cy="12" r="5" fill="#e9d9d2"/>
      <path d="M0 125 Q80 105 165 122 T330 118 V190 H0Z" fill="#8bcf5e" ${OUT}/>
      <path d="M0 150 Q90 138 180 152 T330 146 V190 H0Z" fill="#6fb848"/>
      <path d="M38 128 Q34 90 44 62" fill="none" stroke="#7a4f2e" stroke-width="7"/>
      <path d="M44 62 Q20 52 8 66 Q28 60 44 62 Q36 40 18 36 Q42 38 46 60 Q60 38 80 40 Q60 48 46 62 Q72 56 86 70 Q64 62 44 62Z" fill="#4fae5a" ${OUT}/>
      <g transform="translate(-34 0)" ${OUT}><path d="M262 132 Q262 104 290 102 Q318 102 318 130 L318 150 L262 150Z" fill="#ffb347"/>
      <path d="M300 104 Q302 80 318 74 Q330 74 330 86" fill="none" stroke="#ffb347" stroke-width="12"/><path d="M300 104 Q302 80 318 74 Q330 74 330 86" fill="none"/>
      <circle cx="322" cy="82" r="2.5" fill="#3a2a33"/><path d="M270 150 v10 M290 150 v10 M310 150 v10"/><path d="M276 108 l6-8 l6 8 M292 104 l6-8 l6 8" fill="#ff7a4d"/></g>`,
  },
  minecraft: {
    label: 'Minecraft', emoji: '⛏️', token: '💎', tokenLabel: 'diamants', color: '#cfeeb8',
    svg: blockWorld(),
  },
  pokemon: {
    label: 'Pokémon', emoji: '⚡', token: '🏅', tokenLabel: 'badges', color: '#ffe6a8',
    svg: creatureRoute(),
  },
  foot: {
    label: 'Foot', emoji: '⚽', token: '⚽', tokenLabel: 'buts', color: '#d6ecff',
    svg: `<defs><linearGradient id="g-foot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6fc3ff"/><stop offset="1" stop-color="#c9ecff"/></linearGradient></defs>
      <rect width="330" height="190" fill="url(#g-foot)"/><rect y="96" width="330" height="94" fill="#4fbf5b"/>
      <g fill="#45ad50"><rect y="110" width="330" height="14"/><rect y="138" width="330" height="14"/><rect y="166" width="330" height="14"/></g>
      <g fill="none" stroke="#fff" stroke-width="3"><path d="M0 120 H330"/><ellipse cx="165" cy="150" rx="46" ry="16"/><path d="M250 104 h70 v40 h-70z"/></g>
      <g stroke="#2a2a3a" stroke-width="2"><path d="M250 104 v-26 h70 v26" fill="none"/><path d="M252 82 h66 M252 90 h66 M252 98 h66 M262 78 v26 M276 78 v26 M290 78 v26 M304 78 v26" stroke="#e8eef5" stroke-width="1.5"/></g>
      <g fill="#fff" opacity=".85"><rect x="20" y="70" width="60" height="22" rx="4"/><rect x="100" y="64" width="80" height="28" rx="4"/></g>`,
  },
  basket: {
    label: 'Basket', emoji: '🏀', token: '🏀', tokenLabel: 'paniers', color: '#ffd9cf',
    svg: `<defs><linearGradient id="g-bask" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffc7a8"/><stop offset="1" stop-color="#ffe6d6"/></linearGradient></defs>
      <rect width="330" height="190" fill="url(#g-bask)"/><circle cx="60" cy="40" r="18" fill="#fff0a8"/>
      <rect y="110" width="330" height="80" fill="#e98a4f" ${OUT}/>
      <g fill="none" stroke="#fff" stroke-width="3"><path d="M0 150 H330"/><path d="M200 110 Q240 160 330 160"/><circle cx="110" cy="150" r="22"/></g>
      <g ${OUT}><rect x="268" y="30" width="8" height="82" fill="#7d7d8c"/><rect x="240" y="26" width="56" height="38" fill="#fff"/><rect x="258" y="40" width="20" height="14" fill="none"/>
      <path d="M252 64 h32" stroke="#ff5a3c" stroke-width="4"/><path d="M254 66 l6 16 h16 l6 -16" fill="none" stroke="#fff" stroke-width="2"/></g>`,
  },
  animaux: {
    label: 'Animaux', emoji: '🐾', token: '🐾', tokenLabel: 'pattes', color: '#e1f5e9',
    svg: `<defs><linearGradient id="g-ani" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#bdeccf"/><stop offset="1" stop-color="#f0fff5"/></linearGradient></defs>
      <rect width="330" height="190" fill="url(#g-ani)"/>
      <g ${OUT}><path d="M30 130 V70" stroke="#7a4f2e" stroke-width="8"/><circle cx="30" cy="60" r="28" fill="#5cb85c"/><path d="M300 130 V80" stroke="#7a4f2e" stroke-width="8"/><circle cx="300" cy="66" r="24" fill="#4fae5a"/></g>
      <path d="M0 126 Q90 110 170 128 T330 122 V190 H0Z" fill="#a6d96a" ${OUT}/>
      <path d="M0 156 Q110 142 210 160 T330 152 V190 H0Z" fill="#8cc850"/>
      <g ${OUT}><path d="M200 140 q0 -26 30 -26 q30 0 30 26 z" fill="#c9a36a"/><path d="M200 140 h60" /><rect x="222" y="124" width="16" height="16" fill="#7a4f2e"/></g>
      <g ${OUT}><ellipse cx="120" cy="140" rx="16" ry="10" fill="#fff"/><circle cx="104" cy="130" r="8" fill="#fff"/><path d="M98 124 l-2 -8 M104 122 l2 -8" /></g>`,
  },
  licornes: {
    label: 'Licornes', emoji: '🦄', token: '🌈', tokenLabel: 'couleurs', color: '#ffe0f2',
    svg: `<defs><linearGradient id="g-lic" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffd1ec"/><stop offset="1" stop-color="#f3e8ff"/></linearGradient></defs>
      <rect width="330" height="190" fill="url(#g-lic)"/>
      <g fill="none" stroke-width="8" opacity=".9"><path d="M60 140 A105 105 0 0 1 270 140" stroke="#ff8a8a"/><path d="M72 140 A93 93 0 0 1 258 140" stroke="#ffc86b"/><path d="M84 140 A81 81 0 0 1 246 140" stroke="#fff07a"/><path d="M96 140 A69 69 0 0 1 234 140" stroke="#9be07a"/><path d="M108 140 A57 57 0 0 1 222 140" stroke="#8fd3ff" stroke-dasharray="6 8"/><path d="M120 140 A45 45 0 0 1 210 140" stroke="#c7a6ff" stroke-dasharray="6 8"/></g>
      <g fill="#fff" ${OUT}><path d="M0 150 q30 -30 60 -10 q20 -24 50 -6 q30 -14 50 10 q30 -20 60 0 q30 -16 60 4 q20 -6 50 6 V190 H0Z"/></g>
      <g fill="#ffe36b"><path d="M40 40 l4 10 l10 2 l-8 6 l2 10 l-8 -6 l-8 6 l2 -10 l-8 -6 l10 -2z"/><path d="M290 30 l3 7 l7 1 l-5 4 l1 7 l-6 -4 l-6 4 l1 -7 l-5 -4 l7 -1z"/></g>`,
  },
  espace: {
    label: 'Espace', emoji: '🚀', token: '⭐', tokenLabel: 'étoiles', color: '#dcd8ff',
    svg: `<defs><linearGradient id="g-esp" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2a2366"/><stop offset="1" stop-color="#5b3f9c"/></linearGradient></defs>
      <rect width="330" height="190" fill="url(#g-esp)"/>
      <g fill="#fff"><circle cx="30" cy="30" r="1.6"/><circle cx="90" cy="60" r="1.2"/><circle cx="160" cy="20" r="1.8"/><circle cx="240" cy="50" r="1.3"/><circle cx="300" cy="24" r="1.7"/><circle cx="200" cy="90" r="1"/><circle cx="120" cy="100" r="1.4"/></g>
      <circle cx="250" cy="110" r="44" fill="#ff9f6b" stroke="#1d1740" stroke-width="3"/>
      <ellipse cx="250" cy="110" rx="70" ry="14" fill="none" stroke="#ffd36b" stroke-width="5"/>
      <circle cx="70" cy="70" r="14" fill="#8fd3ff" stroke="#1d1740" stroke-width="3"/>
      <path d="M0 165 Q120 150 330 170 V190 H0Z" fill="#8a7bd1"/>`,
  },
  autre: {
    label: 'Autre univers', emoji: '✨', token: '⭐', tokenLabel: 'étoiles', color: '#ffe3f1',
    svg: `<defs><linearGradient id="g-autre" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffd1e8"/><stop offset="1" stop-color="#fff1d6"/></linearGradient></defs>
      <rect width="330" height="190" fill="url(#g-autre)"/>
      <g fill="#fff" ${OUT}><path d="M60 40 l5 10 l11 2 l-8 8 l2 11 l-10-5 l-10 5 l2-11 l-8-8 l11-2Z" fill="#ffd84d"/>
      <path d="M270 28 l4 8 l9 1 l-6 6 l1 9 l-8-4 l-8 4 l1-9 l-6-6 l9-1Z" fill="#ffd84d"/></g>
      <path d="M150 128 Q200 60 250 128" fill="none" stroke="#ff8fb8" stroke-width="10"/><path d="M160 128 Q200 72 240 128" fill="none" stroke="#ffd84d" stroke-width="8"/>
      <path d="M170 128 Q200 84 230 128" fill="none" stroke="#7fd8c9" stroke-width="8"/>
      <path d="M0 132 Q110 112 200 134 T330 126 V190 H0Z" fill="#b6e38c" ${OUT}/><path d="M0 158 Q120 146 330 160 V190 H0Z" fill="#9bd46c"/>`,
  },
};

// Same order as the server (missions.WORLDS).
export const WORLDS = Object.fromEntries(['minecraft', 'pokemon', 'dinos', 'foot', 'basket', 'animaux', 'licornes', 'espace', 'autre']
  .map((k) => [k, DRAWN[k]]));

export function sceneSvg(world) {
  const w = WORLDS[world] || WORLDS.autre;
  return `<svg viewBox="0 0 330 190" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${w.svg}</svg>`;
}

// ---- Pistache's gear per universe: an SVG layer laid over the mascot (the 3D module is never edited).
// head: 'hat' sits on top of the head, 'band' across the forehead, 'helmet' around the head; hand: held in her right paw.
const L = 'stroke="#2a2340" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"';
const px = (cells, size, colors) => cells.map((row, y) => [...row].map((c, x) => (c === '.' ? '' : `<rect x="${x * size}" y="${y * size}" width="${size}" height="${size}" fill="${colors[c]}"/>`)).join('')).join('');
const ball = (fill, seams) => `<circle cx="50" cy="50" r="30" fill="${fill}" ${L}/>${seams}`;
export const GEAR = {
  minecraft: {
    head: ['hat', `<svg viewBox="0 0 100 60"><g shape-rendering="crispEdges" transform="translate(26 4)">${px([
      'gggggggg', 'gGgggGgg', 'dgdGgdgd', 'dddddddd', 'dDdddDdd', 'ddDdddDd', 'dddDdddd'], 6.5, { g: '#6cbf44', G: '#52a032', d: '#8a5d36', D: '#6b4628' })}
      <rect width="52" height="45.5" fill="none" stroke="#2a2340" stroke-width="2.5"/></g></svg>`],
    hand: `<svg viewBox="0 0 100 100"><g shape-rendering="crispEdges">${px([
      '...ccccc..', '..cCCCCCc.', '.....cbCc.', '....b.cCc.', '...b...cc.', '..b.......', '.b........', 'b.........'], 10, { c: '#2fd4c9', C: '#bafcf6', b: '#7a5532' })}</g></svg>`,
  },
  pokemon: {
    head: ['hat', `<svg viewBox="0 0 100 60"><path d="M18 46 Q18 10 52 10 Q84 10 84 46Z" fill="#e8463c" ${L}/><path d="M18 46 Q50 38 84 46 L98 50 Q60 58 18 50Z" fill="#fff" ${L}/>
      <path d="M38 30 Q51 14 64 30Z" fill="#fff" ${L}/><path d="M51 18 l3 6 l6 1 l-4 4 l1 6 l-6 -3 l-6 3 l1 -6 l-4 -4 l6 -1Z" fill="#ffd84d" stroke="#2a2340" stroke-width="1.5"/></svg>`],
    hand: `<svg viewBox="0 0 100 100">${ball('#fff', `<path d="M20 50 A30 30 0 0 1 80 50Z" fill="#3f7bff" ${L}/><circle cx="50" cy="50" r="9" fill="#ffd84d" ${L}/>`)}</svg>`,
  },
  dinos: {
    head: ['hat', `<svg viewBox="0 0 100 60"><ellipse cx="50" cy="48" rx="46" ry="8" fill="#d9b878" ${L}/><path d="M24 46 Q24 12 50 12 Q76 12 76 46Z" fill="#e8cd92" ${L}/><path d="M25 38 H75" stroke="#8a5d36" stroke-width="6"/></svg>`],
    hand: `<svg viewBox="0 0 100 100"><g ${L} fill="#fff6e6"><path d="M30 70 L66 34" stroke-width="14" stroke="#2a2340"/><path d="M30 70 L66 34" stroke-width="9" stroke="#fff6e6"/>
      <circle cx="24" cy="70" r="8"/><circle cx="30" cy="78" r="8"/><circle cx="66" cy="26" r="8"/><circle cx="74" cy="34" r="8"/></g></svg>`,
  },
  foot: {
    head: ['band', `<svg viewBox="0 0 100 24"><path d="M4 8 Q50 -2 96 8 L96 18 Q50 8 4 18Z" fill="#3f7bff" ${L}/><path d="M4 13 Q50 3 96 13" stroke="#fff" stroke-width="3" fill="none"/></svg>`],
    hand: `<svg viewBox="0 0 100 100">${ball('#fff', `<path d="M50 38 l10 7 l-4 12 h-12 l-4 -12Z" fill="#2a2340"/><path d="M50 38 V22 M60 45 L76 40 M56 57 L64 72 M44 57 L36 72 M40 45 L24 40" stroke="#2a2340" stroke-width="2.5"/>`)}</svg>`,
  },
  basket: {
    head: ['band', `<svg viewBox="0 0 100 24"><path d="M4 8 Q50 -2 96 8 L96 18 Q50 8 4 18Z" fill="#ff8a1f" ${L}/></svg>`],
    hand: `<svg viewBox="0 0 100 100">${ball('#f08a24', `<path d="M20 50 H80 M50 20 V80 M28 28 Q44 50 28 72 M72 28 Q56 50 72 72" fill="none" stroke="#2a2340" stroke-width="2.5"/>`)}</svg>`,
  },
  animaux: {
    head: ['hat', `<svg viewBox="0 0 100 60"><ellipse cx="50" cy="47" rx="47" ry="9" fill="#6f9a3a" ${L}/><path d="M26 45 Q28 14 50 14 Q72 14 74 45Z" fill="#86b34a" ${L}/><path d="M27 37 Q50 31 73 37" stroke="#4a6b22" stroke-width="5" fill="none"/></svg>`],
    hand: `<svg viewBox="0 0 100 100"><path d="M30 76 L48 56" stroke="#7a5532" stroke-width="10" stroke-linecap="round"/><circle cx="60" cy="42" r="20" fill="#d8f3ff" fill-opacity=".85" ${L}/><path d="M52 34 q6 -5 12 0" stroke="#fff" stroke-width="3" fill="none"/></svg>`,
  },
  licornes: {
    head: ['hat', `<svg viewBox="0 0 100 60"><path d="M42 58 L52 2 L62 58Z" fill="#ffe27a" ${L}/><path d="M45 44 L60 38 M47 30 L58 25 M49 17 L56 13" stroke="#e8a92e" stroke-width="3"/>
      <circle cx="30" cy="52" r="7" fill="#ff9fd1" ${L}/><circle cx="74" cy="52" r="7" fill="#b9a3ff" ${L}/></svg>`],
    hand: `<svg viewBox="0 0 100 100"><path d="M28 80 L58 46" stroke="#ff9fd1" stroke-width="8" stroke-linecap="round"/><path d="M64 18 l6 12 l13 2 l-9 9 l2 13 l-12 -6 l-12 6 l2 -13 l-9 -9 l13 -2Z" fill="#ffd84d" ${L}/></svg>`,
  },
  espace: {
    head: ['helmet', `<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="46" fill="#cfeaff" fill-opacity=".28" stroke="#e8f4ff" stroke-width="4"/>
      <circle cx="50" cy="50" r="46" fill="none" stroke="#2a2340" stroke-width="2" opacity=".5"/><path d="M22 30 Q30 16 46 12" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round" opacity=".85"/>
      <path d="M50 4 V-8" stroke="#2a2340" stroke-width="3"/><circle cx="50" cy="-10" r="4" fill="#ff6b5c"/></svg>`],
    hand: `<svg viewBox="0 0 100 100"><path d="M34 84 V22" stroke="#9aa0a6" stroke-width="5" stroke-linecap="round"/><path d="M36 22 H76 L68 34 L76 46 H36Z" fill="#7b5cff" ${L}/><path d="M52 28 l2 5 l5 0 l-4 3 l2 5 l-5 -3 l-5 3 l2 -5 l-4 -3 l5 0Z" fill="#ffd84d"/></svg>`,
  },
  autre: {
    head: ['hat', `<svg viewBox="0 0 100 60"><path d="M26 54 L22 18 L38 34 L50 10 L62 34 L78 18 L74 54Z" fill="#ffd84d" ${L}/><circle cx="50" cy="44" r="5" fill="#ff6b9a" ${L}/><circle cx="34" cy="46" r="3.5" fill="#6cc6ff"/><circle cx="66" cy="46" r="3.5" fill="#7fd36b"/></svg>`],
    hand: `<svg viewBox="0 0 100 100"><circle cx="54" cy="46" r="24" fill="#fff4d6" ${L}/><path d="M54 28 L60 46 L54 64 L48 46Z" fill="#e8463c" ${L}/><circle cx="54" cy="46" r="3" fill="#2a2340"/></svg>`,
  },
};
