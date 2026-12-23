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

// ---------------------------------------------------------------- materials and shapes (cached)
const MATS = new Map();
export function mat(c, o = {}) {
  const col = c.isColor ? c : colour(c);
  const key = `${col.getHexString()}|${o.rough ?? ''}|${o.alpha ?? ''}|${o.glow ?? ''}|${o.flat ?? ''}|${o.side ?? ''}|${o.basic ?? ''}`;
  if (MATS.has(key)) return MATS.get(key);
  let m;
  if (o.basic) m = new THREE.MeshBasicMaterial({ color: col });
  else {
    m = new THREE.MeshStandardMaterial({ color: col, roughness: o.rough ?? 0.62, metalness: 0, flatShading: !!o.flat });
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
