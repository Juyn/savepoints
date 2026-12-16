// The worlds of the missions: one hand-drawn backdrop each, in the same "picture book" style
// (soft flat colours, dark rounded outlines, 330×190). The universe names are the real ones the child
// knows (Minecraft, Pokémon…), the pictures stay our own: no franchise characters or art.
// `token` is what fills up in the scene as the child answers (planks, blocks, goals…).

const OUT = 'stroke="#3a2a33" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"';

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
    label: 'Minecraft', emoji: '⛏️', token: '🧱', tokenLabel: 'blocs', color: '#d9f3c9',
    svg: `<defs><linearGradient id="g-cubes" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8fd3ff"/><stop offset="1" stop-color="#d4f0ff"/></linearGradient></defs>
      <rect width="330" height="190" fill="url(#g-cubes)"/><rect x="250" y="20" width="30" height="30" fill="#fff6b0"/>
      <g stroke="#2b3a2b" stroke-width="2"><rect x="0" y="130" width="330" height="60" fill="#7a5132"/><rect x="0" y="122" width="330" height="14" fill="#6cc24a"/>
      <rect x="30" y="66" width="48" height="56" fill="#3f8f3a"/><rect x="46" y="96" width="16" height="26" fill="#7a5132"/>
      <rect x="230" y="94" width="28" height="28" fill="#c9c9c9"/><rect x="258" y="94" width="28" height="28" fill="#b0b0b0"/><rect x="244" y="66" width="28" height="28" fill="#d8d8d8"/>
      <rect x="140" y="98" width="24" height="24" fill="#ffcf3d"/><rect x="164" y="98" width="24" height="24" fill="#ff6b6b"/>
      <rect x="20" y="150" width="14" height="14" fill="#9aa0a6"/><rect x="290" y="160" width="14" height="14" fill="#5cc8ff"/></g>`,
  },
  pokemon: {
    label: 'Pokémon', emoji: '⚡', token: '✨', tokenLabel: 'étincelles', color: '#e9e0ff',
    svg: `<defs><linearGradient id="g-crea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#bfe6ff"/><stop offset="1" stop-color="#eaf7ff"/></linearGradient></defs>
      <rect width="330" height="190" fill="url(#g-crea)"/>
      <ellipse cx="60" cy="40" rx="34" ry="12" fill="#fff"/><ellipse cx="230" cy="30" rx="40" ry="13" fill="#fff"/>
      <path d="M0 120 Q90 96 170 116 T330 108 V190 H0Z" fill="#9be07a" ${OUT}/>
      <path d="M0 152 Q110 138 210 156 T330 148 V190 H0Z" fill="#7fcf5e"/>
      <g ${OUT}><ellipse cx="250" cy="130" rx="46" ry="12" fill="#c98a4b"/><ellipse cx="236" cy="112" rx="14" ry="18" fill="#fff3d6"/><ellipse cx="262" cy="110" rx="14" ry="19" fill="#ffd1e8"/>
      <path d="M228 106 l4 4 l4 -4 M256 104 l4 4 l4 -4" fill="none"/></g>
      <g ${OUT}><circle cx="50" cy="124" r="13" fill="#ffd36b"/><circle cx="46" cy="122" r="2" fill="#3a2a33"/><circle cx="55" cy="122" r="2" fill="#3a2a33"/><path d="M40 112 l-4 -8 l8 4 M60 112 l4 -8 l-8 4" fill="#ffd36b"/></g>
      <g fill="#ff8ab3"><circle cx="120" cy="150" r="4"/><circle cx="180" cy="160" r="4"/><circle cx="300" cy="166" r="4"/></g>`,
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
