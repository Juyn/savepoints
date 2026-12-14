// Pompon in real-time 3D: shell-textured fur, eyes that look around and follow touches, eyelids,
// breathing, springs for every motion (nothing snaps), idle behaviours that differ by mood,
// and reactions to taps and checked tasks.
//
//   const m = await createMascot3D(container, { hue: 270, vendor: 'http://127.0.0.1:8081/vendor' });
//   m.setMood('pensive', 0.3); m.celebrate(); m.poke(); m.setHue(200); m.dispose();
//
// Moods: neutral, encourage, joy, content, pensive, sad (same as the server's mood engine).
//
// Motion rules (the person found constant motion unnatural, 2026-12-14): at rest he is STILL and only
// breathes, blinks and shifts his gaze now and then. Nothing oscillates forever: no sway, no wind in the
// fur, no jelly wobble (springs are close to critical damping, jumps are one ballistic arc). The body
// only turns for a wide, deliberate look, after the eyes. Gestures are rare and separated by long rests.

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

// A jump: one arc under gravity, then he lands and stays down (no bouncing).
class Jump {
  constructor(gravity = 6) { this.value = 0; this.vel = 0; this.g = gravity; this.impact = 0; }
  jump(height) { if (this.value === 0) this.vel = Math.sqrt(2 * this.g * height); }
  step(dt) {
    if (this.value === 0 && this.vel === 0) return 0;
    this.vel -= this.g * dt;
    this.value += this.vel * dt;
    if (this.value <= 0) { this.impact = -this.vel; this.value = 0; this.vel = 0; }
    return this.value;
  }
}

// What each mood looks like (targets for the springs) and how it behaves.
const MOODS = {
  neutral:   { lid: 0.92, lower: 0.0, brow: 0.0, browY: 0.0, smile: 0.45, open: 0.05, teeth: 0.0, frown: 0, wave: 0, arms: 0.1, breath: 1.0, idleEvery: [6, 12], actions: ['look', 'tilt', 'look', 'yawn', 'wave'] },
  encourage: { lid: 1.0, lower: 0.0, brow: 0.0, browY: 0.04, smile: 0.7, open: 0.2, teeth: 0.2, frown: 0, wave: 0, arms: 0.3, breath: 1.2, idleEvery: [4.5, 8], actions: ['nudge', 'look', 'tilt', 'wave'] },
  joy:       { lid: 1.0, lower: 0.55, brow: 0.0, browY: 0.07, smile: 1.0, open: 0.75, teeth: 1.0, frown: 0, wave: 0, arms: 0.9, breath: 1.4, idleEvery: [4, 7], actions: ['wave', 'hop', 'tilt', 'look', 'spin'] },
  content:   { lid: 0.85, lower: 0.35, brow: 0.0, browY: 0.03, smile: 0.85, open: 0.3, teeth: 0.5, frown: 0, wave: 0, arms: 0.25, breath: 1.0, idleEvery: [6, 11], actions: ['look', 'tilt', 'wave', 'shake'] },
  pensive:   { lid: 0.72, lower: 0.0, brow: 0.35, browY: 0.02, smile: 0.0, open: 0.0, teeth: 0.0, frown: 0.15, wave: 1.0, arms: -0.1, breath: 0.8, idleEvery: [6, 11], actions: ['ponder', 'look', 'sigh', 'tilt'] },
  sad:       { lid: 0.55, lower: 0.0, brow: 0.7, browY: -0.02, smile: 0.0, open: 0.1, teeth: 0.0, frown: 1.0, wave: 0, arms: -0.35, breath: 0.6, idleEvery: [7, 13], actions: ['sigh', 'look', 'sniff'] },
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
    p += (uGravity + uLag) * bend * lenMask;      // still at rest: the coat only moves when he does
    // combed: strands lie down along the surface (towards the ground, a bit outwards), so the coat
    // reads as flowing fur instead of a carpet of dots seen end-on
    vec3 down = vec3(position.x * 0.35, -1.0, 0.0);
    vec3 comb = normalize(down - n * dot(n, down) + 1e-4);
    p += comb * pow(aShell, 1.6) * uLen * 0.9 * lenMask;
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
  uniform sampler2D uFur;
  varying vec3 vPos;
  varying vec3 vNormal;
  varying float vShell;
  varying float vLenMask;
  // assets/fur.png, baked by blender/make_assets.py: R = distance to the strand centre,
  // G = strand length (clumped into tufts), B = per-strand random. 44 strands across one tile.
  vec4 strand(vec3 p, vec3 n) {
    vec3 a = abs(n);
    vec2 uv = (a.x > a.y && a.x > a.z) ? p.yz : (a.y > a.z ? p.xz : p.xy);
    return texture2D(uFur, uv);
  }
  void main() {
    vec4 f = strand(vPos * (uDensity / 44.0), normalize(vPos));
    float alpha = 1.0;
    if (vShell > 0.001) {
      float strandLen = mix(0.45, 1.0, f.g);
      if (vShell > strandLen) discard;
      float t = vShell / strandLen;
      // thick at the root, thin soft tip
      float radius = 0.68 * (1.0 - pow(t, 1.15));
      // soft edge about a pixel wide: hard-cut strands crawl and sparkle at the slightest movement
      float edge = clamp(fwidth(f.r) * 1.2, 0.015, 0.35);
      alpha = 1.0 - smoothstep(radius - edge, radius + edge, f.r);
      if (alpha < 0.03) discard;
    }
    vec3 N = normalize(vNormal);
    float diff = dot(N, normalize(uLight)) * 0.5 + 0.5;
    float rim = pow(1.0 - max(N.z, 0.0), 2.5);
    float ao = mix(0.32, 1.0, pow(vShell, 0.7));
    vec3 col = mix(uColor, uTip, smoothstep(0.35, 1.0, vShell));
    col *= mix(0.86, 1.12, f.b) * mix(0.92, 1.05, f.g);   // strands and tufts not all the same shade
    col *= ao * (0.45 + 0.75 * diff);
    col += uTip * rim * 0.35 * vShell;
    gl_FragColor = vec4(col, alpha);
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
  const furMap = await new THREE.TextureLoader().loadAsync(new URL('./assets/fur.png', import.meta.url).href);
  furMap.wrapS = furMap.wrapT = THREE.RepeatWrapping;
  furMap.colorSpace = THREE.NoColorSpace;
  furMap.anisotropy = 4;
  const furUniforms = {
    uFur: { value: furMap },
    uLen: { value: 0.27 }, uTime: { value: 0 }, uGravity: { value: new THREE.Vector3(0, -0.05, 0) },
    uLag: { value: new THREE.Vector3() }, uColor: { value: furColor }, uTip: { value: furTip },
    uDensity: { value: 58 }, uLight: { value: new THREE.Vector3(-0.45, 0.65, 0.6) }, uFaceClear: { value: 1 },
  };
  const furMaterials = [];
  function furMaterial(overrides = {}) {
    const u = { ...furUniforms };
    for (const [k, v] of Object.entries(overrides)) u[k] = { value: v };
    // shells are drawn from the skin outwards, so plain blending gives the strands soft edges. They do
    // not write depth: a half-transparent strand edge would otherwise punch a hole in the limb behind it.
    const m = new THREE.ShaderMaterial({ uniforms: u, vertexShader: FUR_VERTEX, fragmentShader: FUR_FRAGMENT, transparent: true, depthWrite: false });
    // the skin under the coat is opaque and is what occludes; it shares the uniforms, so hue and lag follow
    m.userData.skin = new THREE.ShaderMaterial({ uniforms: u, vertexShader: FUR_VERTEX, fragmentShader: FUR_FRAGMENT });
    furMaterials.push(m);
    return m;
  }
  function furGeometry(base, count) {
    const g = new THREE.InstancedBufferGeometry();
    g.index = base.index;
    g.attributes.position = base.attributes.position;
    g.attributes.normal = base.attributes.normal;
    const layers = new Float32Array(count);
    for (let i = 0; i < count; i++) layers[i] = count > 1 ? i / (count - 1) : 0;
    g.setAttribute('aShell', new THREE.InstancedBufferAttribute(layers, 1));
    g.instanceCount = count;
    return g;
  }
  const furMeshes = [];
  function furBall(radius, detail, material) {
    const base = new THREE.IcosahedronGeometry(radius, detail);
    const mesh = new THREE.Mesh(furGeometry(base, shells), material);
    mesh.frustumCulled = false;
    mesh.renderOrder = 1;
    const skin = new THREE.Mesh(furGeometry(base, 1), material.userData.skin);
    skin.frustumCulled = false;
    skin.raycast = () => {};                 // touches are tested against the coat mesh only
    mesh.add(skin);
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
  mouth.renderOrder = 2;          // over the coat, which is now blended too
  body.add(mouth);
  let lastMouthKey = '';
  // teeth: a strip rendered in Blender (assets/teeth.png, gum on top), cut in slices that follow the lip
  const teethImg = new Image();
  teethImg.crossOrigin = 'anonymous';
  teethImg.onload = () => { lastMouthKey = ''; };
  teethImg.src = new URL('./assets/teeth.png', import.meta.url).href;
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
    if (p.teeth > 0.02 && teethImg.complete && teethImg.naturalWidth) {
      const W = w * 1.85, H = W * (teethImg.naturalHeight / teethImg.naturalWidth) * (0.55 + 0.45 * p.teeth);
      const slices = 24, sw = teethImg.naturalWidth / slices, x0 = cx - W / 2;
      for (let i = 0; i < slices; i++) {
        const x = x0 + (i * W) / slices;
        const y = top(x + W / slices / 2) - H * (0.2 + 0.25 * (1 - p.teeth));   // gum tucked under the lip
        g.drawImage(teethImg, i * sw, 0, sw, teethImg.naturalHeight, x, y, W / slices + 0.6, H);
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
    hop: new Jump(),                    // root height: one arc, no bounce
    squash: new Spring(1, 170, 20),     // body scale y: a single soft overshoot on landing
    tilt: new Spring(0, 55, 14),        // z rotation
    yaw: new Spring(0, 60, 15),         // y rotation
    pitch: new Spring(0, 60, 15),       // x rotation
    lookX: new Spring(0, 320, 34), lookY: new Spring(0, 320, 34),     // eyes: quick, and they never overshoot
    turnX: new Spring(0, 18, 8.5), turnY: new Spring(0, 18, 8.5),     // body following a wide look, slowly
    lid: new Spring(1, 260, 30), lower: new Spring(0, 120, 21),
    brow: new Spring(0, 90, 18), browY: new Spring(0, 90, 18),
    smile: new Spring(0.45, 70, 16), open: new Spring(0.05, 90, 18), teeth: new Spring(0, 70, 16),
    frown: new Spring(0, 70, 16), wave: new Spring(0, 70, 16),
    armL: new Spring(0.1, 60, 14), armR: new Spring(0.1, 60, 14),
    breath: new Spring(1, 20, 9),
  };
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  let lastAction = '';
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
    s.breath.target = preset.breath;
    s.pitch.target = mood === 'sad' ? 0.12 : 0;
    s.tilt.target = 0;
  }

  // ------------------------------------------------------------ behaviours
  const ACTIONS = {
    look() {
      const n = Math.random() < 0.5 ? 1 : 2;      // one or two unhurried looks, each held, then back to you
      for (let i = 0; i < n; i++) after(i * rand(1.3, 1.9), () => lookAt(rand(-0.8, 0.8), rand(-0.3, 0.4), 1.6));
    },
    tilt() {
      s.tilt.target = pick([-1, 1]) * rand(0.12, 0.22);
      lookAt(rand(-0.3, 0.3), 0.2, 1.4);
      after(1.4, () => { s.tilt.target = 0; });
    },
    hop() {
      s.squash.kick(-2.2);
      after(0.14, () => { s.hop.jump(0.10 * (0.8 + energy * 0.4)); s.squash.kick(1.2); });
      after(0.1, () => { s.armL.kick(-5); s.armR.kick(-5); });
    },
    spin() {
      s.squash.kick(-2);
      after(0.14, () => { s.hop.jump(0.14); s.yaw.target += TAU; });
      after(1.6, () => { s.yaw.value -= TAU; s.yaw.target -= TAU; });
    },
    shake() {
      for (let i = 0; i < 5; i++) after(i * 0.08, () => s.yaw.kick(i % 2 ? 5 : -5));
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
      for (let i = 0; i < 2; i++) after(i * 0.22, () => s.squash.kick(-0.8));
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
  // Like a finger on the tablet: he looks where you press and follows a drag, not a hovering mouse.
  let pressing = false;
  const onDown = (e) => { pressing = true; onPointer(e); };
  const onMove = (e) => { if (pressing) onPointer(e); };
  const onUp = () => { pressing = false; };
  window.addEventListener('pointerdown', onDown, { passive: true });
  window.addEventListener('pointermove', onMove, { passive: true });
  window.addEventListener('pointerup', onUp, { passive: true });
  window.addEventListener('pointercancel', onUp, { passive: true });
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
    after(0.15, () => s.hop.jump(0.05));
    after(0.7, applyMood);
    actionLock = 1;
  }

  function celebrate() {
    s.squash.kick(-3);
    s.lid.target = 0.9; s.lower.target = 0.6; s.smile.target = 1; s.open.target = 0.9; s.teeth.target = 1;
    s.armL.target = 2.6; s.armR.target = 2.6;
    after(0.14, () => { s.hop.jump(0.2); s.yaw.target += TAU; });
    after(1.7, () => { s.yaw.value -= TAU; s.yaw.target -= TAU; applyMood(); });
    actionLock = 2;
  }

  // ------------------------------------------------------------ frame loop
  let last = performance.now();
  let raf = 0;
  let visible = true;
  const frameTimes = [];
  let prevBodyY = 0, prevYaw = 0;
  let breathPhase = 0;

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
      if (!reducedMotion.matches) {
        lastAction = pick(preset.actions.filter((a) => a !== lastAction));     // never the same gesture twice
        doAction(lastAction);
      }
      nextIdle = rand(...preset.idleEvery);
    }

    // gaze: touches first, then deliberate looks, then small saccades
    lookHold -= dt;
    if (pointer && (pressing || time - pointerAt < 2.5)) {
      if (pressing) pointerAt = time;
      s.lookX.target = clamp(pointer.x * 1.1, -1, 1);
      s.lookY.target = clamp(pointer.y * 0.9 + 0.1, -1, 1);
    } else if (lookHold <= 0) {
      // fixations: he mostly looks at you, sometimes a little aside, and holds each one for a while
      if (Math.random() < 0.45) lookAt(0, 0.05, rand(2.5, 5));
      else lookAt(rand(-0.25, 0.25), rand(-0.12, 0.15), rand(1.8, 4));
    }
    // the body only turns for a wide look, and after the eyes
    const wide = (v) => Math.sign(v) * Math.max(0, Math.abs(v) - 0.4);
    s.turnX.target = wide(s.lookX.target) * 0.22;
    s.turnY.target = wide(s.lookY.target) * -0.08;

    // blinking (more often when tired or sad)
    nextBlink -= dt;
    if (nextBlink <= 0) {
      blinkUntil = time + 0.11;
      nextBlink = Math.random() < 0.18 ? 0.25 : rand(2, 5.5) * (mood === 'sad' ? 0.7 : 1);
    }

    // springs are integrated in small steps so a slow frame never makes them overshoot
    const springs = Object.values(s);
    for (let left = dt; left > 1e-6; left -= 1 / 120) { const h = Math.min(left, 1 / 120); for (const sp of springs) sp.step(h); }

    // breathing: slow and slight, the only thing that never stops
    breathPhase += dt * TAU * (0.14 + 0.07 * s.breath.value);
    const breath = Math.sin(breathPhase) * 0.007 * s.breath.value;

    root.position.y = s.hop.value;
    if (s.hop.impact) { s.squash.kick(-1.1 * s.hop.impact); s.hop.impact = 0; }     // landing: one soft squash

    const sq = s.squash.value;
    const girth = 1 / Math.sqrt(sq);
    body.scale.set(girth * (1 + breath * 0.6), sq * (1 + breath), girth * (1 + breath * 0.6));
    body.position.y = (sq * (1 + breath) - 1) * 1.1;          // squash from the feet
    body.rotation.set(s.pitch.value + s.turnY.value, s.yaw.value + s.turnX.value, s.tilt.value);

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
    const vy = (root.position.y - prevBodyY) / Math.max(dt, 1e-3);          // jumps only: breathing must not stir the coat
    const vyaw = (body.rotation.y - prevYaw) / Math.max(dt, 1e-3);
    prevBodyY = root.position.y;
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
      nextIdle = 1.2;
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
      window.removeEventListener('pointerdown', onDown);
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      window.removeEventListener('pointercancel', onUp);
      renderer.dispose();
      canvas.remove();
    },
  };
}
