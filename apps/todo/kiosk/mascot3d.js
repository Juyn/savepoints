// Pompon in real-time 3D: shell-textured fur, eyes that look around and follow touches, eyelids,
// breathing, springs for every motion (nothing snaps), idle behaviours that differ by mood,
// and reactions to taps and checked tasks.
//
//   const m = await createMascot3D(container, { hue: 270, vendor: 'http://127.0.0.1:8081/vendor' });
//   m.setMood('pensive', 0.3); m.celebrate(); m.poke(); m.setHue(200); m.dispose();
//
// Moods: neutral, encourage, joy, content, pensive, sad (same as the server's mood engine).

const TAU = Math.PI * 2;
const rand = (a, b) => a + Math.random() * (b - a);
const pick = (xs) => xs[Math.floor(Math.random() * xs.length)];
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));

// A critically-damped-ish spring: every animated value goes through one, so motion stays smooth.
class Spring {
  constructor(value = 0, stiffness = 120, damping = 18) {
    this.value = value; this.target = value; this.vel = 0; this.k = stiffness; this.d = damping;
  }
  step(dt) {
    const a = this.k * (this.target - this.value) - this.d * this.vel;
    this.vel += a * dt;
    this.value += this.vel * dt;
    return this.value;
  }
  kick(v) { this.vel += v; }
}

// What each mood looks like (targets for the springs) and how it behaves.
const MOODS = {
  neutral:   { lid: 0.92, lower: 0.0, brow: 0.0, browY: 0.0, smile: 0.45, open: 0.05, teeth: 0.0, frown: 0, wave: 0, arms: 0.1, breath: 1.0, bounce: 0.0, idleEvery: [3, 7], actions: ['look', 'look', 'tilt', 'shake', 'wave', 'yawn', 'hop'] },
  encourage: { lid: 1.0, lower: 0.0, brow: 0.0, browY: 0.04, smile: 0.7, open: 0.2, teeth: 0.2, frown: 0, wave: 0, arms: 0.3, breath: 1.2, bounce: 0.0, idleEvery: [2, 5], actions: ['nudge', 'look', 'hop', 'wave', 'tilt'] },
  joy:       { lid: 1.0, lower: 0.55, brow: 0.0, browY: 0.07, smile: 1.0, open: 0.75, teeth: 1.0, frown: 0, wave: 0, arms: 0.9, breath: 1.4, bounce: 1.0, idleEvery: [3, 6], actions: ['wave', 'look', 'hop', 'tilt', 'wave', 'spin'] },
  content:   { lid: 0.85, lower: 0.35, brow: 0.0, browY: 0.03, smile: 0.85, open: 0.3, teeth: 0.5, frown: 0, wave: 0, arms: 0.25, breath: 1.0, bounce: 0.0, idleEvery: [3, 7], actions: ['look', 'tilt', 'hop', 'wave'] },
  pensive:   { lid: 0.72, lower: 0.0, brow: 0.35, browY: 0.02, smile: 0.0, open: 0.0, teeth: 0.0, frown: 0.15, wave: 1.0, arms: -0.1, breath: 0.8, bounce: 0.0, idleEvery: [3, 6], actions: ['ponder', 'look', 'tilt', 'sigh'] },
  sad:       { lid: 0.55, lower: 0.0, brow: 0.7, browY: -0.02, smile: 0.0, open: 0.1, teeth: 0.0, frown: 1.0, wave: 0, arms: -0.35, breath: 0.6, bounce: 0.0, idleEvery: [4, 8], actions: ['sigh', 'look', 'sniff'] },
};

const FUR_VERTEX = /* glsl */`
  attribute float aShell;
  uniform float uLen;
  uniform float uTime;
  uniform vec3 uGravity;
  uniform vec3 uLag;
  uniform float uFaceClear;
  varying vec3 vPos;
  varying vec3 vNormal;
  varying float vShell;
  varying float vLenMask;
  void main() {
    vec3 n = normalize(normal);
    // shorter fur on the face, so eyes and mouth stay visible
    float face = smoothstep(0.55, 0.85, n.z) * (1.0 - smoothstep(0.55, 0.8, abs(n.y - 0.05)));
    float lenMask = mix(1.0, 0.25, face * uFaceClear);
    float h = aShell * uLen * lenMask;
    vec3 p = position + n * h;
    float bend = aShell * aShell;
    float wind = sin(uTime * 1.7 + position.x * 3.0 + position.y * 2.0) * 0.012;
    p += (uGravity + uLag + vec3(wind, 0.0, wind * 0.5)) * bend * lenMask;
    vPos = position;
    vNormal = normalize(normalMatrix * n);
    vShell = aShell;
    vLenMask = lenMask;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  }
`;

const FUR_FRAGMENT = /* glsl */`
  uniform vec3 uColor;
  uniform vec3 uTip;
  uniform float uDensity;
  uniform vec3 uLight;
  varying vec3 vPos;
  varying vec3 vNormal;
  varying float vShell;
  varying float vLenMask;
  float hash(vec3 p) { return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453); }
  vec3 hash3(vec3 p) {
    return fract(sin(vec3(dot(p, vec3(127.1, 311.7, 74.7)), dot(p, vec3(269.5, 183.3, 246.1)),
                          dot(p, vec3(113.5, 271.9, 124.6)))) * 43758.5453);
  }
  void main() {
    if (vShell > 0.001) {
      vec3 q = vPos * uDensity;
      vec3 cell = floor(q);
      vec3 local = fract(q) - 0.5 - (hash3(cell) - 0.5) * 0.5;
      vec3 n = normalize(vPos);
      vec3 tang = local - dot(local, n) * n;
      float strandLen = mix(0.55, 1.0, hash(cell + 7.0));
      if (vShell > strandLen) discard;
      float radius = 0.42 * (1.0 - vShell / strandLen);
      if (length(tang) > radius) discard;
    }
    vec3 N = normalize(vNormal);
    float diff = dot(N, normalize(uLight)) * 0.5 + 0.5;
    float rim = pow(1.0 - max(N.z, 0.0), 2.5);
    float ao = mix(0.28, 1.0, pow(vShell, 0.7));
    vec3 col = mix(uColor, uTip, smoothstep(0.4, 1.0, vShell));
    col *= ao * (0.45 + 0.75 * diff);
    col += uTip * rim * 0.35 * vShell;
    gl_FragColor = vec4(col, 1.0);
    #include <colorspace_fragment>
  }
`;

export async function createMascot3D(container, { hue = 270, vendor = '/vendor', shells = 22 } = {}) {
  const THREE = await import(`${vendor}/three/three.module.js`);

  // ------------------------------------------------------------ renderer, scene, camera
  const canvas = document.createElement('canvas');
  canvas.className = 'mz3d';
  canvas.style.cssText = 'width:100%;height:100%;display:block;touch-action:none';
  container.append(canvas);
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
  let pixelRatio = Math.min(window.devicePixelRatio || 1, 1.5);
  renderer.setPixelRatio(pixelRatio);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 50);
  camera.position.set(0, 0.25, 7.2);
  camera.lookAt(0, -0.05, 0);

  scene.add(new THREE.HemisphereLight(0xfff4ea, 0x5b4a8c, 1.6));
  const key = new THREE.DirectionalLight(0xffffff, 2.4);
  key.position.set(-2.5, 3.5, 4);
  scene.add(key);
  const rimLight = new THREE.DirectionalLight(0xbfe3ff, 1.4);
  rimLight.position.set(2.5, 1.5, -3);
  scene.add(rimLight);

  // ------------------------------------------------------------ colors
  const furColor = new THREE.Color();
  const furTip = new THREE.Color();
  const skinColor = new THREE.Color();
  const hornColor = new THREE.Color();
  function applyHue(h) {
    const x = ((h % 360) + 360) % 360 / 360;
    furColor.setHSL(x, 0.70, 0.42);
    furTip.setHSL((x + 0.02) % 1, 0.85, 0.72);
    skinColor.setHSL(x, 0.6, 0.42);
    hornColor.setHSL((x + 0.97) % 1, 0.55, 0.36);
  }
  applyHue(hue);

  // ------------------------------------------------------------ fur
  const furUniforms = {
    uLen: { value: 0.27 }, uTime: { value: 0 }, uGravity: { value: new THREE.Vector3(0, -0.05, 0) },
    uLag: { value: new THREE.Vector3() }, uColor: { value: furColor }, uTip: { value: furTip },
    uDensity: { value: 58 }, uLight: { value: new THREE.Vector3(-0.45, 0.65, 0.6) }, uFaceClear: { value: 1 },
  };
  const furMaterials = [];
  function furMaterial(overrides = {}) {
    const u = { ...furUniforms };
    for (const [k, v] of Object.entries(overrides)) u[k] = { value: v };
    const m = new THREE.ShaderMaterial({ uniforms: u, vertexShader: FUR_VERTEX, fragmentShader: FUR_FRAGMENT });
    furMaterials.push(m);
    return m;
  }
  function furGeometry(base, count) {
    const g = new THREE.InstancedBufferGeometry();
    g.index = base.index;
    g.attributes.position = base.attributes.position;
    g.attributes.normal = base.attributes.normal;
    const layers = new Float32Array(count);
    for (let i = 0; i < count; i++) layers[i] = i / (count - 1);
    g.setAttribute('aShell', new THREE.InstancedBufferAttribute(layers, 1));
    g.instanceCount = count;
    return g;
  }
  const furMeshes = [];
  function furBall(radius, detail, material) {
    const base = new THREE.IcosahedronGeometry(radius, detail);
    const mesh = new THREE.Mesh(furGeometry(base, shells), material);
    mesh.frustumCulled = false;
    furMeshes.push(mesh);
    return mesh;
  }

  // ------------------------------------------------------------ the creature
  const root = new THREE.Group();          // position on the ground (hops)
  const body = new THREE.Group();          // squash, tilt, turn
  root.add(body);
  scene.add(root);

  const bodyFur = furBall(1, 4, furMaterial());
  bodyFur.scale.set(1.0, 1.1, 0.94);
  body.add(bodyFur);

  // horns: a cone bent outwards
  function horn(side) {
    const g = new THREE.ConeGeometry(0.17, 0.8, 24, 12);
    const pos = g.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const y = pos.getY(i) + 0.4;           // 0 at the base, 0.8 at the tip
      pos.setX(i, pos.getX(i) + side * 0.3 * (y * y));
    }
    g.computeVertexNormals();
    const m = new THREE.Mesh(g, new THREE.MeshPhysicalMaterial({ color: hornColor, roughness: 0.35, clearcoat: 0.6 }));
    m.position.set(side * 0.5, 1.12, 0.05);
    m.rotation.z = -side * 0.35;
    return m;
  }
  const horns = [horn(-1), horn(1)];
  horns.forEach((h) => body.add(h));

  // eyes: a white ball with a painted iris that rotates to look, a fixed glint, and two eyelids
  const irisTex = (() => {
    const c = document.createElement('canvas');
    c.width = 512; c.height = 256;
    const g = c.getContext('2d');
    g.fillStyle = '#f7f4ee'; g.fillRect(0, 0, 512, 256);
    const cx = 128, cy = 128;
    const grad = g.createRadialGradient(cx, cy, 10, cx, cy, 66);
    grad.addColorStop(0, '#9ad6ff'); grad.addColorStop(0.55, '#3d8ff0'); grad.addColorStop(0.9, '#1d55b8'); grad.addColorStop(1, '#0f2f6e');
    g.fillStyle = grad; g.beginPath(); g.arc(cx, cy, 66, 0, TAU); g.fill();
    g.strokeStyle = 'rgba(255,255,255,0.18)'; g.lineWidth = 2;
    for (let a = 0; a < TAU; a += TAU / 28) { g.beginPath(); g.moveTo(cx + Math.cos(a) * 34, cy + Math.sin(a) * 34); g.lineTo(cx + Math.cos(a) * 60, cy + Math.sin(a) * 60); g.stroke(); }
    g.fillStyle = '#070b1c'; g.beginPath(); g.arc(cx, cy, 29, 0, TAU); g.fill();
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  })();
  const eyeMat = new THREE.MeshPhysicalMaterial({ map: irisTex, roughness: 0.15, clearcoat: 1, clearcoatRoughness: 0.05 });
  const lidMat = new THREE.MeshStandardMaterial({ color: skinColor, roughness: 0.8 });
  const eyes = [-1, 1].map((side) => {
    const g = new THREE.Group();
    g.position.set(side * 0.36, 0.28, 0.76);
    const ball = new THREE.Mesh(new THREE.SphereGeometry(0.27, 48, 32), eyeMat);
    g.add(ball);
    const glint = new THREE.Mesh(new THREE.SphereGeometry(0.035, 16, 8), new THREE.MeshBasicMaterial({ color: 0xffffff }));
    glint.position.set(-0.07, 0.09, 0.25);
    g.add(glint);
    const upper = new THREE.Mesh(new THREE.SphereGeometry(0.29, 40, 20, 0, TAU, 0, Math.PI / 2), lidMat);
    const lower = new THREE.Mesh(new THREE.SphereGeometry(0.285, 40, 20, 0, TAU, Math.PI / 2, Math.PI / 2), lidMat);
    g.add(upper, lower);
    const brow = new THREE.Mesh(new THREE.CapsuleGeometry(0.045, 0.22, 6, 12), lidMat);
    brow.rotation.z = Math.PI / 2;
    brow.position.set(0, 0.36, 0.12);
    g.add(brow);
    body.add(g);
    return { side, g, ball, glint, upper, lower, brow };
  });

  // mouth: a canvas redrawn from a few parameters, on a patch of the face
  const mouthCanvas = document.createElement('canvas');
  mouthCanvas.width = 512; mouthCanvas.height = 256;
  const mctx = mouthCanvas.getContext('2d');
  const mouthTex = new THREE.CanvasTexture(mouthCanvas);
  mouthTex.colorSpace = THREE.SRGBColorSpace;
  const mouth = new THREE.Mesh(
    new THREE.SphereGeometry(1.065, 48, 24, Math.PI / 2 - 0.62, 1.24, Math.PI / 2 - 0.05, 0.62),
    new THREE.MeshStandardMaterial({ map: mouthTex, transparent: true, roughness: 0.6, depthWrite: false }),
  );
  mouth.scale.copy(bodyFur.scale);
  // phi = PI/2 is +Z in three.js spheres, so the patch is already centred on the face
  body.add(mouth);
  let lastMouthKey = '';
  function drawMouth(p) {
    const key = [p.smile, p.open, p.teeth, p.frown, p.wave].map((v) => v.toFixed(2)).join();
    if (key === lastMouthKey) return;
    lastMouthKey = key;
    const g = mctx;
    g.clearRect(0, 0, 512, 256);
    const cx = 256, cy = 70, w = 120 + 70 * p.smile + 30 * p.open;
    const curve = 70 * p.smile - 60 * p.frown;               // >0 smile, <0 frown
    const open = 10 + 110 * p.open;
    // outline of the mouth: top lip and bottom lip as quadratic curves
    const top = (x) => cy + curve * (1 - ((x - cx) / w) ** 2) * 0.35 + p.wave * 10 * Math.sin((x - cx) / 18);
    const bot = (x) => top(x) + open * (1 - ((x - cx) / w) ** 2);
    g.beginPath();
    for (let x = cx - w; x <= cx + w; x += 4) g.lineTo(x, top(x));
    for (let x = cx + w; x >= cx - w; x -= 4) g.lineTo(x, bot(x));
    g.closePath();
    g.fillStyle = '#2a0d3d';
    g.fill();
    g.save();
    g.clip();
    // tongue
    g.fillStyle = '#ff6b8a';
    g.beginPath();
    g.ellipse(cx, cy + curve * 0.35 + open * 0.95, w * 0.45, open * 0.45, 0, 0, TAU);
    g.fill();
    // teeth: small triangles hanging from the top lip
    if (p.teeth > 0.02) {
      const n = 9;
      for (let i = 0; i < n; i++) {
        const t = (i + 0.5) / n * 2 - 1;                       // -1..1 along the lip
        const x = cx + t * w * 0.8;
        const size = 26 * p.teeth * (1 - 0.35 * Math.abs(t));
        const y = top(x) - 3;
        const tg = g.createLinearGradient(x - size, y, x + size, y + size * 1.6);
        tg.addColorStop(0, '#ffffff'); tg.addColorStop(1, '#e6dccb');
        g.fillStyle = tg;
        g.beginPath();
        g.moveTo(x - size * 0.62, y);
        g.quadraticCurveTo(x - size * 0.45, y + size * 1.0, x, y + size * 1.5);
        g.quadraticCurveTo(x + size * 0.45, y + size * 1.0, x + size * 0.62, y);
        g.closePath(); g.fill();
      }
    }
    g.restore();
    g.lineWidth = 8; g.lineJoin = 'round'; g.lineCap = 'round'; g.strokeStyle = '#2a0d3d';
    g.beginPath();
    for (let x = cx - w; x <= cx + w; x += 4) g.lineTo(x, top(x));
    g.stroke();
    mouthTex.needsUpdate = true;
  }

  // arms and feet: small fur balls on pivots
  function limb(x, y, z, r, scale) {
    const pivot = new THREE.Group();
    pivot.position.set(x, y, z);
    const m = furBall(r, 3, furMaterial({ uFaceClear: 0, uLen: 0.12, uDensity: 60 }));
    m.scale.set(...scale);
    pivot.add(m);
    return { pivot, m };
  }
  const armL = limb(-0.88, -0.05, 0.25, 0.26, [0.8, 1.25, 0.85]);
  const armR = limb(0.88, -0.05, 0.25, 0.26, [0.8, 1.25, 0.85]);
  armL.m.position.set(-0.08, -0.22, 0);
  armR.m.position.set(0.08, -0.22, 0);
  body.add(armL.pivot, armR.pivot);
  const footL = limb(-0.42, -1.07, 0.2, 0.28, [1.15, 0.6, 1.2]);
  const footR = limb(0.42, -1.07, 0.2, 0.28, [1.15, 0.6, 1.2]);
  root.add(footL.pivot, footR.pivot);

  // soft shadow on the ground
  const shadowTex = (() => {
    const c = document.createElement('canvas');
    c.width = c.height = 128;
    const g = c.getContext('2d');
    const grad = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    grad.addColorStop(0, 'rgba(29,23,51,0.38)'); grad.addColorStop(1, 'rgba(29,23,51,0)');
    g.fillStyle = grad; g.fillRect(0, 0, 128, 128);
    return new THREE.CanvasTexture(c);
  })();
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(2.6, 1.0),
    new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false }));
  shadow.rotation.x = -Math.PI / 2;
  shadow.position.y = -1.27;
  scene.add(shadow);

  // ------------------------------------------------------------ animation state
  const s = {
    hop: new Spring(0, 90, 9),          // root height
    squash: new Spring(1, 160, 11),     // body scale y
    tilt: new Spring(0, 60, 9),         // z rotation
    yaw: new Spring(0, 50, 10),         // y rotation
    pitch: new Spring(0, 60, 10),       // x rotation
    lookX: new Spring(0, 140, 16), lookY: new Spring(0, 140, 16),
    lid: new Spring(1, 260, 22), lower: new Spring(0, 120, 16),
    brow: new Spring(0, 90, 13), browY: new Spring(0, 90, 13),
    smile: new Spring(0.45, 70, 13), open: new Spring(0.05, 90, 13), teeth: new Spring(0, 70, 13),
    frown: new Spring(0, 70, 13), wave: new Spring(0, 70, 13),
    armL: new Spring(0.1, 70, 8), armR: new Spring(0.1, 70, 8),
    breath: new Spring(1, 20, 8), bounce: new Spring(0, 20, 8),
  };
  let mood = 'neutral';
  let preset = MOODS.neutral;
  let energy = 0.5;
  let blinkUntil = 0, nextBlink = 1.5;
  let nextIdle = 2;
  let lookHold = 0;                 // seconds left on a deliberate gaze
  let pointer = null, pointerAt = -10;
  let actionLock = 0;               // an action owns some springs for a while
  let time = 0;
  const timeline = [];              // scheduled steps of the current action: [at, fn]

  function after(dt, fn) { timeline.push([time + dt, fn]); }
  function lookAt(x, y, hold = 1.2) { s.lookX.target = clamp(x, -1, 1); s.lookY.target = clamp(y, -1, 1); lookHold = hold; }

  function applyMood() {
    s.lid.target = preset.lid; s.lower.target = preset.lower;
    s.brow.target = preset.brow; s.browY.target = preset.browY;
    s.smile.target = preset.smile; s.open.target = preset.open; s.teeth.target = preset.teeth;
    s.frown.target = preset.frown; s.wave.target = preset.wave;
    s.armL.target = preset.arms; s.armR.target = preset.arms;
    s.breath.target = preset.breath; s.bounce.target = preset.bounce;
    s.pitch.target = mood === 'sad' ? 0.12 : 0;
    s.tilt.target = 0;
  }

  // ------------------------------------------------------------ behaviours
  const ACTIONS = {
    look() {
      const n = Math.floor(rand(2, 4));
      for (let i = 0; i < n; i++) after(i * rand(0.5, 0.9), () => lookAt(rand(-0.9, 0.9), rand(-0.5, 0.6), 0.8));
    },
    tilt() {
      s.tilt.target = pick([-1, 1]) * rand(0.12, 0.22);
      lookAt(rand(-0.3, 0.3), 0.2, 1.4);
      after(1.4, () => { s.tilt.target = 0; });
    },
    hop() {
      s.squash.kick(-2.2);
      after(0.12, () => { s.hop.kick(rand(2.4, 3) * (0.8 + energy * 0.3)); s.squash.kick(1.6); });
      after(0.1, () => { s.armL.kick(-8); s.armR.kick(-8); });
    },
    spin() {
      s.squash.kick(-2);
      after(0.12, () => { s.hop.kick(3.2); s.yaw.target += TAU; });
      after(1.6, () => { s.yaw.value -= TAU; s.yaw.target -= TAU; });
    },
    shake() {
      for (let i = 0; i < 6; i++) after(i * 0.07, () => s.yaw.kick(i % 2 ? 6 : -6));
      s.lid.target = 0.1;
      after(0.5, () => { s.lid.target = preset.lid; });
    },
    wave() {
      const arm = pick([s.armL, s.armR]);
      arm.target = 2.4;
      for (let i = 0; i < 4; i++) after(0.25 + i * 0.22, () => arm.kick(i % 2 ? 7 : -7));
      after(1.3, () => { arm.target = preset.arms; });
    },
    yawn() {
      s.open.target = 0.95; s.smile.target = 0.1; s.lid.target = 0.15; s.squash.target = 1.06;
      after(1.4, () => { applyMood(); s.squash.target = 1; });
    },
    nudge() {          // looks towards the task list, as if to say "come on!"
      lookAt(0.95, -0.1, 1.6);
      s.tilt.target = -0.12;
      s.armR.target = 1.6;
      after(0.3, () => s.hop.kick(1.6));
      after(1.5, () => { s.tilt.target = 0; s.armR.target = preset.arms; });
    },
    ponder() {
      lookAt(0.6, 0.8, 2.2);
      s.armR.target = 1.2;
      s.tilt.target = 0.1;
      after(2.2, () => { s.armR.target = preset.arms; s.tilt.target = 0; });
    },
    sigh() {
      s.squash.target = 1.06;
      s.lid.target = 0.4;
      after(0.9, () => { s.squash.target = 0.95; s.open.target = 0.3; });
      after(1.8, () => { applyMood(); s.squash.target = 1; });
    },
    sniff() {
      for (let i = 0; i < 3; i++) after(i * 0.18, () => s.squash.kick(i % 2 ? 1.2 : -1.2));
      lookAt(0, -0.6, 1.2);
    },
  };

  function doAction(name, lock = 1.5) {
    ACTIONS[name]();
    actionLock = lock;
  }

  // ------------------------------------------------------------ input: gaze follows touches, taps poke
  const ndc = new THREE.Vector2();
  const raycaster = new THREE.Raycaster();
  function onPointer(e) {
    const r = canvas.getBoundingClientRect();
    pointer = { x: ((e.clientX - r.left) / r.width) * 2 - 1, y: -(((e.clientY - r.top) / r.height) * 2 - 1) };
    pointerAt = time;
  }
  window.addEventListener('pointermove', onPointer, { passive: true });
  window.addEventListener('pointerdown', onPointer, { passive: true });
  canvas.addEventListener('pointerdown', (e) => {
    const r = canvas.getBoundingClientRect();
    ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -(((e.clientY - r.top) / r.height) * 2 - 1));
    raycaster.setFromCamera(ndc, camera);
    if (raycaster.intersectObject(bodyFur, false).length || raycaster.intersectObjects(eyes.map((x) => x.ball)).length) poke();
  });

  function poke() {
    s.squash.kick(-3.5);
    s.lid.target = 0.9; s.lower.target = 0.6; s.open.target = 0.8; s.smile.target = 1; s.teeth.target = 1;
    s.armL.kick(-6); s.armR.kick(-6);
    after(0.15, () => s.hop.kick(1.8));
    after(0.7, applyMood);
    actionLock = 1;
  }

  function celebrate() {
    s.squash.kick(-3);
    s.lid.target = 0.9; s.lower.target = 0.6; s.smile.target = 1; s.open.target = 0.9; s.teeth.target = 1;
    s.armL.target = 2.6; s.armR.target = 2.6;
    after(0.12, () => { s.hop.kick(4.2); s.yaw.target += TAU; });
    after(1.7, () => { s.yaw.value -= TAU; s.yaw.target -= TAU; applyMood(); });
    actionLock = 2;
  }

  // ------------------------------------------------------------ frame loop
  let last = performance.now();
  let raf = 0;
  let visible = true;
  const frameTimes = [];
  let prevBodyY = 0, prevYaw = 0;

  function resize() {
    const w = container.clientWidth || 300, h = container.clientHeight || 300;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  const ro = new ResizeObserver(resize);
  ro.observe(container);
  resize();

  function adaptQuality(dt) {
    frameTimes.push(dt);
    if (frameTimes.length < 120) return;
    const avg = frameTimes.reduce((a, b) => a + b, 0) / frameTimes.length;
    frameTimes.length = 0;
    if (avg > 0.024) {             // under ~40 fps: fewer shells, then fewer pixels
      const count = furMeshes[0].geometry.instanceCount;
      if (count > 14) furMeshes.forEach((m) => { m.geometry.instanceCount = Math.max(14, Math.round(count * 0.75)); });
      else if (pixelRatio > 1) { pixelRatio = 1; renderer.setPixelRatio(1); resize(); }
    }
  }

  function frame(now) {
    raf = requestAnimationFrame(frame);
    if (!visible) { last = now; return; }
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    time += dt;
    adaptQuality(dt);

    // scheduled steps
    for (let i = timeline.length - 1; i >= 0; i--) {
      if (timeline[i][0] <= time) { const fn = timeline[i][1]; timeline.splice(i, 1); fn(); }
    }
    actionLock = Math.max(0, actionLock - dt);

    // idle behaviours
    nextIdle -= dt;
    if (nextIdle <= 0 && actionLock === 0) {
      doAction(pick(preset.actions));
      nextIdle = rand(...preset.idleEvery);
    }

    // gaze: touches first, then deliberate looks, then small saccades
    lookHold -= dt;
    if (pointer && time - pointerAt < 2.5) {
      s.lookX.target = clamp(pointer.x * 1.1, -1, 1);
      s.lookY.target = clamp(pointer.y * 0.9 + 0.1, -1, 1);
    } else if (lookHold <= 0 && Math.random() < dt * 0.9) {
      lookAt(rand(-0.35, 0.35), rand(-0.2, 0.25), rand(0.6, 1.8));
    }

    // blinking (more often when tired or sad)
    nextBlink -= dt;
    if (nextBlink <= 0) {
      blinkUntil = time + 0.11;
      nextBlink = Math.random() < 0.18 ? 0.25 : rand(2, 5.5) * (mood === 'sad' ? 0.7 : 1);
    }

    // springs are integrated in small steps so a slow frame never makes them overshoot
    const springs = Object.values(s);
    for (let left = dt; left > 1e-6; left -= 1 / 120) { const h = Math.min(left, 1 / 120); for (const sp of springs) sp.step(h); }

    // breathing and the joyful bounce
    const breath = Math.sin(time * TAU * (0.22 + 0.06 * s.breath.value)) * 0.018 * s.breath.value;
    const sway = Math.sin(time * TAU * 0.45) * 0.07 * s.bounce.value;   // happy, slow side-to-side sway

    root.position.y = Math.max(0, s.hop.value * 0.06);
    if (s.hop.value < 0) { s.hop.value = 0; s.hop.vel = Math.abs(s.hop.vel) * 0.25; s.squash.kick(-1.2); }
    s.hop.target = 0;

    const sy = s.squash.value * (1 + breath);
    body.scale.set(1 / Math.sqrt(sy), sy, 1 / Math.sqrt(sy));
    body.position.y = (sy - 1) * 1.1;          // squash from the feet
    body.rotation.set(s.pitch.value + s.lookY.value * -0.06, s.yaw.value + s.lookX.value * 0.18, s.tilt.value + sway);

    // eyes
    const lidOpen = time < blinkUntil ? 0 : clamp(s.lid.value, 0, 1);
    for (const e of eyes) {
      e.glint.visible = lidOpen > 0.6 && s.lower.value < 0.7;
      e.ball.rotation.set(-s.lookY.value * 0.45, s.lookX.value * 0.6, 0);
      // upper lid: cap rotated from fully forward (closed) to tucked behind (open); lower lid pushes up when smiling
      e.upper.rotation.x = Math.PI / 2 - lidOpen * (Math.PI / 2 + 1.45);
      e.lower.rotation.x = 1.45 - clamp(s.lower.value, 0, 1) * 1.9;
      e.brow.position.y = 0.36 + s.browY.value - s.brow.value * 0.02;
      e.brow.rotation.z = Math.PI / 2 - e.side * s.brow.value * 0.45;   // >0 lifts the inner ends (worried)
    }

    drawMouth({ smile: s.smile.value, open: clamp(s.open.value, 0, 1), teeth: clamp(s.teeth.value, 0, 1),
      frown: clamp(s.frown.value, 0, 1), wave: s.wave.value });

    armL.pivot.rotation.z = -s.armL.value * 0.9 - 0.15;
    armR.pivot.rotation.z = s.armR.value * 0.9 + 0.15;

    // fur follows motion with a lag (secondary motion), and droops a bit when sad
    const vy = (root.position.y + body.position.y - prevBodyY) / Math.max(dt, 1e-3);
    const vyaw = (body.rotation.y - prevYaw) / Math.max(dt, 1e-3);
    prevBodyY = root.position.y + body.position.y;
    prevYaw = body.rotation.y;
    const lag = furUniforms.uLag.value;
    lag.x += ((-vyaw * 0.03) - lag.x) * Math.min(1, dt * 10);
    lag.y += ((-vy * 0.05) - lag.y) * Math.min(1, dt * 10);
    if (lag.length() > 0.1) lag.setLength(0.1);
    furUniforms.uGravity.value.y = mood === 'sad' ? -0.1 : -0.05;
    for (const m of furMaterials) { m.uniforms.uTime.value = time; m.uniforms.uLag.value.copy(lag); }

    shadow.scale.setScalar(1 - Math.min(0.4, root.position.y * 0.5));
    renderer.render(scene, camera);
  }

  const io = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting && !document.hidden; });
  io.observe(container);
  const onVis = () => { visible = !document.hidden; };
  document.addEventListener('visibilitychange', onVis);

  applyMood();
  raf = requestAnimationFrame(frame);

  return {
    setMood(next, e = 0.5) {
      energy = e;
      if (!MOODS[next]) next = 'neutral';
      if (next === mood) return;
      const wasSad = mood === 'sad' || mood === 'pensive';
      mood = next;
      preset = MOODS[next];
      applyMood();
      nextIdle = 0.4;
      if (wasSad && (next === 'joy' || next === 'content')) after(0.2, () => doAction('hop'));
    },
    celebrate,
    poke,
    setHue(h) { applyHue(h); lidMat.color.copy(skinColor); horns.forEach((m) => m.material.color.copy(hornColor)); },
    get mood() { return mood; },
    fps() { return renderer.info.render.frame; },
    dispose() {
      cancelAnimationFrame(raf);
      ro.disconnect(); io.disconnect();
      document.removeEventListener('visibilitychange', onVis);
      window.removeEventListener('pointermove', onPointer);
      window.removeEventListener('pointerdown', onPointer);
      renderer.dispose();
      canvas.remove();
    },
  };
}
