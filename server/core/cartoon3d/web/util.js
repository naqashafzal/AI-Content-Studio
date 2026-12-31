// Shared helpers of the 3D cartoon engine: maths, cached shapes and materials, picture textures.
import * as THREE from './vendor/three.module.js';
export { THREE };

export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, t) => a + (b - a) * t;
export const smooth = (t) => { t = clamp(t); return t * t * (3 - 2 * t); };
export const easeOut = (t) => 1 - Math.pow(1 - clamp(t), 3);
export const bell = (t) => Math.sin(Math.PI * clamp(t));
export const hash = (n) => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
// 0..1 weight that fades in after t0 and out before t1
export const env = (t, t0, t1, fade = 0.2) => {
  if (t < t0 || t > t1) return 0;
  const f = Math.max(0.001, Math.min(fade, (t1 - t0) / 2));
  return smooth(Math.min((t - t0) / f, (t1 - t) / f, 1));
};
// overshooting pop used when things appear
export const pop = (t) => { t = clamp(t); return 1 + 2.7 * Math.pow(t - 1, 3) + 1.7 * Math.pow(t - 1, 2); };

export function rng(seed) {
  let a = (seed >>> 0) || 1;
  return () => {
    a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ---------------------------------------------------------------- colours
const NAMED = {
  red: '#e63946', orange: '#ff8c2b', yellow: '#ffd23f', green: '#5cc24a', blue: '#3b82f6', purple: '#9b5de5',
  violet: '#8b5cf6', indigo: '#4b4fd9', pink: '#ff8fc0', brown: '#9a6a3c', black: '#2b2d33', white: '#f7f7f5',
  grey: '#9aa3ad', gray: '#9aa3ad', gold: '#f5c33b', golden: '#f5c33b', silver: '#c9d1d9', cream: '#fff1c9',
  beige: '#ecd9b6', tan: '#d2a679', teal: '#2bb3a3', turquoise: '#35c9c0', cyan: '#3fd0e6', lime: '#a6dc3c',
  navy: '#27408b', maroon: '#8a2638', peach: '#ffc6a0', lavender: '#c8b6ff', magenta: '#e645c0', sky: '#7cc4ff',
  rainbow: '#ff8fc0', aqua: '#3fd0e6', mint: '#9be7c4', coral: '#ff7f6b', olive: '#8a9a3b', rose: '#ff7aa8',
};
export function colour(c, fallback = '#cccccc') {
  if (!c) return new THREE.Color(fallback);
  const s = String(c).trim().toLowerCase();
  if (/^#[0-9a-f]{6}$/.test(s) || /^#[0-9a-f]{3}$/.test(s)) return new THREE.Color(s);
  const words = s.split(/[\s-]+/);
  for (let i = words.length - 1; i >= 0; i--) {
    if (NAMED[words[i]]) {
      const col = new THREE.Color(NAMED[words[i]]);
      if (words.includes('light') || words.includes('pale') || words.includes('baby')) col.lerp(new THREE.Color('#ffffff'), 0.4);
      if (words.includes('dark') || words.includes('deep')) col.multiplyScalar(0.62);
      return col;
    }
  }
  return new THREE.Color(fallback);
}
export const shade = (c, k) => {           // k > 0 lighter, k < 0 darker
  const col = c.clone ? c.clone() : new THREE.Color(c);
  return k >= 0 ? col.lerp(new THREE.Color('#ffffff'), k) : col.multiplyScalar(1 + k);
};

// ---------------------------------------------------------------- drawing style
// The usual look is smooth 3D. With show.style === "toon" the same show is drawn as a flat 2D cartoon: colours in
// hard steps, a dark line around solid things, no shadow maps, a long lens. Everything marked (toon) below only
// runs in that style; the engine sets the style before it builds anything.
export const STYLE = { toon: false, outline: 1 };
export const BACKDROP = 2;                 // (toon) layer of the far scenery, drawn first through the normal lens
const INK = '#2b2233';
const HULL = { thick: { value: 3.2 }, res: { value: new THREE.Vector2(1920, 1080) }, near: { value: 9 } };
export function setStyle(show, w = 1920, h = 1080) {
  STYLE.toon = show.style === 'toon';
  if (!STYLE.toon) return;
  STYLE.outline = show.outline === undefined ? 1 : clamp(Number(show.outline) || 0, 0, 3);
  HULL.res.value.set(w, h);
  HULL.thick.value = STYLE.outline * Math.min(w, h) * 0.003;      // about 3 dots on a 1080 picture, upright or wide
}
// (toon) light falls in steps: deep shade on the far side, a shade tone, then the plain colour
let RAMP = null;
function ramp() {
  if (RAMP) return RAMP;
  const n = 256, d = new Uint8Array(n * 4);
  for (let i = 0; i < n; i++) {
    const dot = ((i + 0.5) / n) * 2 - 1, w = 0.012, step = (at) => smooth((dot - at + w) / (2 * w));
    const v = Math.round(255 * (0.22 * step(-0.5) + 0.78 * step(0.1)));
    d.set([v, v, v, 255], i * 4);
  }
  RAMP = new THREE.DataTexture(d, n, 1, THREE.RGBAFormat);
  RAMP.minFilter = RAMP.magFilter = THREE.LinearFilter; RAMP.generateMipmaps = false; RAMP.needsUpdate = true;
  return RAMP;
}
// a lit material made by hand: the usual smooth one, or its flat-shaded twin in the toon style
export function lit(p) {
  if (!STYLE.toon) return new THREE.MeshStandardMaterial(p);
  const { roughness, metalness, flatShading, ...rest } = p;
  const m = new THREE.MeshToonMaterial({ ...rest, gradientMap: ramp() });
  if (flatShading) m.flatShading = true;
  return m;
}
// (toon) the dark line: the back faces of the same shape, pushed outward on the screen by a fixed number of dots
const HULL_VERT = `
attribute vec3 onormal;
attribute vec3 onormal2;
attribute vec3 onormal3;
uniform float thick;
uniform vec2 res;
uniform float near;
uniform float wide;
uniform float bias;
uniform float tint;
varying vec3 vTint;
#include <common>
#include <fog_pars_vertex>
vec3 seen(vec3 n) {
  #ifdef USE_INSTANCING
    mat3 im = mat3(instanceMatrix);
    n /= vec3(dot(im[0], im[0]), dot(im[1], im[1]), dot(im[2], im[2]));
    n = im * n;
  #endif
  return normalize(normalMatrix * n);
}
void main() {
  vec4 p = vec4(position, 1.0);
  #ifdef USE_INSTANCING
    p = instanceMatrix * p;
  #endif
  vec4 mvPosition = modelViewMatrix * p;
  gl_Position = projectionMatrix * mvPosition;
  // sharp corners (boxes, lids) carry the directions of all their sides, so the line keeps its width there
  vec3 n = seen(onormal);
  float sides = 1.0;
  if (dot(onormal2, onormal2) > 0.5) { n += seen(onormal2); sides += 1.0; }
  if (dot(onormal3, onormal3) > 0.5) { n += seen(onormal3); sides += 1.0; }
  float len = length(n.xy);
  vec2 dir = sides > 1.5 ? n.xy * min(1.0, 1.45 / max(len, 0.001)) : n.xy / max(len, 0.35);
  float px = thick * wide * clamp(sqrt(near / max(0.01, -mvPosition.z)), 0.4, 1.0);
  gl_Position.xy += dir * px * 2.0 / res * gl_Position.w;
  if (bias > 0.0) {                       // small parts that sit in a bigger shape (eyes): bring the line in front of it
    vec4 q = projectionMatrix * (mvPosition + vec4(0.0, 0.0, bias * length(modelViewMatrix[2].xyz), 0.0));
    gl_Position.z = q.z / q.w * gl_Position.w;
  }
  vTint = vec3(1.0);
  #ifdef USE_INSTANCING_COLOR
    vTint = instanceColor;
  #endif
  #include <fog_vertex>
}`;
const HULL_FRAG = `
uniform vec3 ink;
uniform float tint;
varying vec3 vTint;
#include <common>
#include <fog_pars_fragment>
void main() {
  gl_FragColor = vec4(mix(ink, vTint * 0.28, tint), 1.0);
  #include <colorspace_fragment>
  #include <fog_fragment>
}`;
const HULLS = new Map();
function hullMat(o) {
  const wide = o.wide ?? 1, bias = o.bias ?? 0, tint = o.tint ?? 0, ink = o.ink || INK, key = `${wide}|${bias}|${tint}|${ink}`;
  if (HULLS.has(key)) return HULLS.get(key);
  const m = new THREE.ShaderMaterial({
    uniforms: { ...THREE.UniformsUtils.clone(THREE.UniformsLib.fog), thick: HULL.thick, res: HULL.res, near: HULL.near,
                wide: { value: wide }, bias: { value: bias }, tint: { value: tint }, ink: { value: new THREE.Color(ink) } },
    vertexShader: HULL_VERT, fragmentShader: HULL_FRAG, side: THREE.BackSide, fog: true,
  });
  m.userData.hull = true;
  HULLS.set(key, m);
  return m;
}
function hullShape(geo) {                  // adds what the line needs to a shape, once; false for flat shapes
  if (geo.userData.hull !== undefined) return geo.userData.hull;
  const pos = geo.attributes.position, nor = geo.attributes.normal;
  if (!pos || !nor || geo.type === 'PlaneGeometry' || geo.type === 'CircleGeometry') return (geo.userData.hull = false);
  const at = new Map(), keys = [], n = new THREE.Vector3();
  for (let i = 0; i < pos.count; i++) {
    const key = `${Math.round(pos.getX(i) * 1e4)}|${Math.round(pos.getY(i) * 1e4)}|${Math.round(pos.getZ(i) * 1e4)}`;
    keys.push(key);
    if (!at.has(key)) at.set(key, []);
    const list = at.get(key);
    n.fromBufferAttribute(nor, i).normalize();
    if (!list.some((m) => m.dot(n) > 0.999)) list.push(n.clone());
  }
  const a = new Float32Array(pos.count * 3), b = new Float32Array(pos.count * 3), c = new Float32Array(pos.count * 3);
  for (let i = 0; i < pos.count; i++) {
    const list = at.get(keys[i]);
    if (list.length > 3) {                 // a point where many sides meet (the tip of a cone): their middle
      n.set(0, 0, 0); for (const m of list) n.add(m);
      if (n.lengthSq() < 1e-6) n.copy(list[0]);
      n.normalize().toArray(a, i * 3);
    } else { list[0].toArray(a, i * 3); if (list[1]) list[1].toArray(b, i * 3); if (list[2]) list[2].toArray(c, i * 3); }
  }
  geo.setAttribute('onormal', new THREE.BufferAttribute(a, 3));
  geo.setAttribute('onormal2', new THREE.BufferAttribute(b, 3));
  geo.setAttribute('onormal3', new THREE.BufferAttribute(c, 3));
  geo.clearGroups(); geo.addGroup(0, Infinity, 0); geo.addGroup(0, Infinity, 1);      // drawn twice: colour, then line
  return (geo.userData.hull = true);
}
// (toon) gives a solid thing its dark line. `how` can be { wide, bias, tint, ink }; nothing happens in the usual style
export function outline(m, how = true) {
  if (!STYLE.toon || !how || !STYLE.outline) return m;
  const mt = m.material;
  if (Array.isArray(mt) || mt.transparent || mt.isMeshBasicMaterial || !hullShape(m.geometry)) return m;
  m.material = [mt, hullMat(how === true ? {} : how)];
  return m;
}
// (toon) far scenery (sky, clouds, hills) goes on its own layer
export function far(obj) {
  if (STYLE.toon) obj.traverse((o) => o.layers.set(BACKDROP));
  return obj;
}

// ---------------------------------------------------------------- materials and shapes (cached)
const MATS = new Map();
export function mat(c, o = {}) {
  const col = c.isColor ? c : colour(c);
  const key = `${col.getHexString()}|${o.rough ?? ''}|${o.alpha ?? ''}|${o.glow ?? ''}|${o.flat ?? ''}|${o.side ?? ''}|${o.basic ?? ''}${STYLE.toon ? '|toon' : ''}`;
  if (MATS.has(key)) return MATS.get(key);
  let m;
  if (o.basic) m = new THREE.MeshBasicMaterial({ color: col });
  else {
    m = lit({ color: col, roughness: o.rough ?? 0.62, metalness: 0, flatShading: !!o.flat });
    if (o.glow) { m.emissive = col.clone(); m.emissiveIntensity = o.glow; }
  }
  if (o.alpha !== undefined && o.alpha < 1) { m.transparent = true; m.opacity = o.alpha; m.depthWrite = false; }
  if (o.side) m.side = THREE.DoubleSide;
  MATS.set(key, m);
  return m;
}

export const G = {
  sphere: new THREE.SphereGeometry(1, 20, 14),
  sphereHi: new THREE.SphereGeometry(1, 30, 22),
  sphereLo: new THREE.SphereGeometry(1, 10, 7),
  half: new THREE.SphereGeometry(1, 20, 8, 0, Math.PI * 2, 0, Math.PI / 2),
  cyl: new THREE.CylinderGeometry(1, 1, 1, 16),
  cylLo: new THREE.CylinderGeometry(1, 1, 1, 8),
  cone: new THREE.ConeGeometry(1, 1, 14),
  cone4: new THREE.ConeGeometry(1, 1, 4),
  box: new THREE.BoxGeometry(1, 1, 1),
  plane: new THREE.PlaneGeometry(1, 1),
  disc: new THREE.CircleGeometry(1, 24),
  rock: new THREE.IcosahedronGeometry(1, 0),
  gem: new THREE.OctahedronGeometry(1, 0),
  torus: new THREE.TorusGeometry(1, 0.28, 10, 24),
  ring: new THREE.TorusGeometry(1, 0.08, 6, 28),
  arc: new THREE.TorusGeometry(1, 0.16, 6, 14, Math.PI),
};
const CAPS = new Map();
export function capsule(r, len) {          // stands along -Y from the origin (a limb hanging from its joint)
  const key = `${r.toFixed(3)}|${len.toFixed(3)}`;
  if (!CAPS.has(key)) {
    const g = new THREE.CapsuleGeometry(r, Math.max(0.001, len), 5, 12);
    g.translate(0, -len / 2, 0);
    CAPS.set(key, g);
  }
  return CAPS.get(key);
}

export function mesh(geo, material, o = {}) {
  const m = new THREE.Mesh(geo, material);
  if (o.p) m.position.set(o.p[0], o.p[1], o.p[2]);
  if (o.s !== undefined) { if (Array.isArray(o.s)) m.scale.set(o.s[0], o.s[1], o.s[2]); else m.scale.setScalar(o.s); }
  if (o.r) m.rotation.set(o.r[0], o.r[1], o.r[2]);
  m.castShadow = o.shadow !== false;
  m.receiveShadow = o.receive !== false && o.shadow !== false;
  if (STYLE.toon) outline(m, o.outline === undefined ? o.shadow !== false : o.outline);   // what throws a shadow gets a line
  if (o.to) o.to.add(m);
  return m;
}
export function group(o = {}) {
  const g = new THREE.Group();
  if (o.p) g.position.set(o.p[0], o.p[1], o.p[2]);
  if (o.r) g.rotation.set(o.r[0], o.r[1], o.r[2]);
  if (o.s !== undefined) { if (Array.isArray(o.s)) g.scale.set(o.s[0], o.s[1], o.s[2]); else g.scale.setScalar(o.s); }
  if (o.to) o.to.add(g);
  return g;
}
// an ellipsoid: the most used building block
export const ball = (c, s, p, o = {}) => mesh(o.hi ? G.sphereHi : G.sphere, c.isMaterial ? c : mat(c, o.m), { s, p, ...o });

// ---------------------------------------------------------------- textures drawn in the page
const TEX = new Map();
export function canvasTexture(key, w, h, draw) {
  if (TEX.has(key)) return TEX.get(key);
  const cv = document.createElement('canvas');
  cv.width = w; cv.height = h;
  draw(cv.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  TEX.set(key, t);
  return t;
}
export const EMOJI_FONT = '"Noto Color Emoji", "Apple Color Emoji", "Segoe UI Emoji", sans-serif';
export const TEXT_FONT = '"Liberation Sans", "DejaVu Sans", Arial, sans-serif';
export function emojiTexture(emoji, size = 256) {
  return canvasTexture(`emoji|${emoji}|${size}`, size, size, (c, w, h) => {
    c.clearRect(0, 0, w, h);
    c.textAlign = 'center'; c.textBaseline = 'middle';
    c.font = `${Math.round(size * 0.78)}px ${EMOJI_FONT}`;
    c.fillText(emoji, w / 2, h / 2 + size * 0.04);
  });
}
export function roundRect(c, x, y, w, h, r) {
  c.beginPath(); c.moveTo(x + r, y);
  c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
}
export function fitText(c, text, maxWidth, size, weight = 'bold') {
  let s = size;
  do { c.font = `${weight} ${s}px ${TEXT_FONT}`; s -= 4; } while (c.measureText(text).width > maxWidth && s > 18);
  return s + 4;
}
