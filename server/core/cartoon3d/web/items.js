// Things a line can show (picture cards, simple 3D objects), emoji particle effects and the headline sign.
import { THREE, clamp, lerp, smooth, easeOut, bell, hash, pop, colour, shade, mat, G, mesh, group, ball,
         canvasTexture, emojiTexture, roundRect, fitText, EMOJI_FONT, TEXT_FONT } from './util.js';

function extrude(shape, depth = 0.16) {
  const g = new THREE.ExtrudeGeometry(shape, { depth, bevelEnabled: true, bevelThickness: 0.05, bevelSize: 0.05, bevelSegments: 3, curveSegments: 14 });
  g.center();
  return g;
}
let STAR = null, HEART = null;
function starGeo() {
  if (STAR) return STAR;
  const s = new THREE.Shape();
  for (let i = 0; i < 10; i++) { const a = (i / 10) * Math.PI * 2 + Math.PI / 2, r = i % 2 ? 0.2 : 0.46; if (i) s.lineTo(Math.cos(a) * r, Math.sin(a) * r); else s.moveTo(Math.cos(a) * r, Math.sin(a) * r); }
  s.closePath();
  return (STAR = extrude(s));
}
function heartGeo() {
  if (HEART) return HEART;
  const s = new THREE.Shape();
  s.moveTo(0, -0.38); s.bezierCurveTo(-0.6, 0.05, -0.38, 0.52, 0, 0.2); s.bezierCurveTo(0.38, 0.52, 0.6, 0.05, 0, -0.38);
  return (HEART = extrude(s));
}
export const SOLID_ITEMS = ['star', 'heart', 'gem', 'orb', 'ball', 'balloon', 'cube', 'square', 'sphere', 'circle', 'cone', 'triangle',
  'pyramid', 'cylinder', 'ring', 'apple', 'crystal', 'diamond', 'bubble', 'light'];

// One thing shown next to the characters. Returns { group, w, h, spin }.
export function makeItem(spec) {
  const kind = String(spec.item || '').toLowerCase().trim(), g = group(), c = colour(spec.color, '#ffb020');
  const solid = (geo, m, s, extra = {}) => { mesh(geo, m, { to: g, s, ...extra }); return { group: g, w: 0.9, h: 0.9, spin: true }; };
  switch (SOLID_ITEMS.includes(kind) ? kind : '') {
    case 'star': return solid(starGeo(), mat(spec.color ? c : '#ffd23f', { rough: 0.3, glow: 0.25 }), 1.1);
    case 'heart': return solid(heartGeo(), mat(spec.color ? c : '#e63946', { rough: 0.3 }), 1.15);
    case 'gem': case 'crystal': case 'diamond': return solid(G.gem, mat(c, { rough: 0.15, flat: true, glow: 0.3 }), [0.36, 0.48, 0.36]);
    case 'orb': case 'light': case 'bubble': { ball(c, 0.34, [0, 0, 0], { to: g, m: { glow: 0.7, rough: 0.2 } }); ball(shade(c, 0.5), 0.46, [0, 0, 0], { to: g, m: { alpha: 0.25 }, shadow: false }); return { group: g, w: 0.9, h: 0.9, spin: true }; }
    case 'ball': case 'sphere': case 'circle': return solid(G.sphereHi, mat(c, { rough: 0.35 }), 0.4);
    case 'cube': case 'square': return solid(G.box, mat(c, { rough: 0.4 }), 0.62);
    case 'cone': return solid(G.cone, mat(c, { rough: 0.4 }), [0.4, 0.8, 0.4]);
    case 'triangle': case 'pyramid': return solid(G.cone4, mat(c, { rough: 0.4, flat: true }), [0.5, 0.75, 0.5]);
    case 'cylinder': return solid(G.cyl, mat(c, { rough: 0.4 }), [0.34, 0.72, 0.34]);
    case 'ring': return solid(G.torus, mat(c, { rough: 0.3 }), 0.34);
    case 'balloon': { ball(c, [0.34, 0.42, 0.34], [0, 0.1, 0], { to: g, m: { rough: 0.2 } }); mesh(G.cone, mat(c), { to: g, s: [0.05, 0.07, 0.05], p: [0, -0.34, 0] }); mesh(G.cylLo, mat('#ffffff'), { to: g, s: [0.006, 0.7, 0.006], p: [0, -0.72, 0], shadow: false }); return { group: g, w: 0.8, h: 1.0, spin: false }; }
    case 'apple': { ball(spec.color ? c : '#e63946', [0.36, 0.34, 0.36], [0, 0, 0], { to: g, m: { rough: 0.3 } }); mesh(G.cylLo, mat('#6b4a2b'), { to: g, s: [0.02, 0.16, 0.02], p: [0, 0.38, 0] }); ball('#5cc24a', [0.12, 0.03, 0.07], [0.1, 0.42, 0], { to: g, r: [0, 0, 0.4] }); return { group: g, w: 0.85, h: 0.9, spin: true }; }
  }
  // a picture card: big emoji (or a big number or word), optional word under it
  const big = String(spec.text || '').trim().slice(0, 16), emoji = big ? '' : (spec.emoji || '⭐');
  const label = String(spec.label || '').slice(0, 22), border = spec.color ? `#${c.getHexString()}` : '#ffb020';
  const tex = canvasTexture(`card|${emoji}|${big}|${label}|${border}`, 512, 640, (x, w, h) => {
    x.clearRect(0, 0, w, h);
    roundRect(x, 10, 10, w - 20, h - 20, 56); x.fillStyle = border; x.fill();
    roundRect(x, 34, 34, w - 68, h - 68, 38); x.fillStyle = '#ffffff'; x.fill();
    x.textAlign = 'center'; x.textBaseline = 'middle';
    if (big) {                              // the number fills the card: on two rows when it has two long parts
      const parts = big.split(/\s+/), rows = parts.length > 1 && big.length > 7 ? [parts.slice(0, Math.ceil(parts.length / 2)).join(' '), parts.slice(Math.ceil(parts.length / 2)).join(' ')] : [big];
      const mid = label ? h * 0.42 : h * 0.5;
      x.fillStyle = border === '#ffb020' ? '#e8590c' : border;
      rows.forEach((row, i) => { const s = fitText(x, row, w - 110, rows.length > 1 ? 150 : 230); x.fillText(row, w / 2, mid + (i - (rows.length - 1) / 2) * Math.min(160, s * 1.15)); });
    } else { x.font = `${label ? 290 : 340}px ${EMOJI_FONT}`; x.fillText(emoji, w / 2, label ? h * 0.42 : h * 0.52); }
    if (label) { x.fillStyle = '#1f2937'; fitText(x, label, w - 110, 96); x.fillText(label, w / 2, h * 0.83); }
  });
  const m = new THREE.MeshBasicMaterial({ map: tex, transparent: true });
  const card = new THREE.Mesh(G.plane, m); card.scale.set(0.84, 1.05, 1); card.position.z = 0.026; g.add(card);
  mesh(G.box, mat(border), { to: g, s: [0.8, 1.01, 0.04] });
  return { group: g, w: 0.84, h: 1.05, spin: false };
}

// ------------------------------------------------------------------ effects
const STYLES = {
  sparkles: ['✨', 'twinkle', 12, 1.8], hearts: ['❤️', 'rise', 8, 2.2], stars: ['⭐', 'burst', 10, 1.6], notes: ['🎵', 'rise', 7, 2.6],
  question: ['❓', 'above', 1, 2.0], exclaim: ['❗', 'above', 1, 1.6], idea: ['💡', 'above', 1, 2.2], zzz: ['💤', 'rise', 4, 3.0],
  tears: ['💧', 'drip', 6, 2.4], anger: ['💢', 'above', 1, 1.8], sweat: ['💦', 'above', 1, 1.8], magic: ['🌟', 'orbit', 10, 2.4],
  splash: ['💦', 'burst', 8, 1.2], fire: ['🔥', 'rise', 6, 2.0], snowflakes: ['❄️', 'fall', 26, 4.0], leaves: ['🍃', 'fall', 22, 4.0],
  bubbles: ['🫧', 'rise', 10, 2.6], boom: ['💥', 'above', 1, 0.9], lightning: ['⚡', 'above', 1, 0.8], confetti: ['🎉', 'fall', 40, 3.6],
  petals: ['🌸', 'fall', 24, 4.0], dust: ['💨', 'burst', 5, 1.0], love: ['💖', 'rise', 8, 2.2], clap: ['👏', 'above', 1, 1.6],
};
export const EFFECT_NAMES = Object.keys(STYLES);
const CONFETTI = ['#e63946', '#ffd23f', '#3b82f6', '#5cc24a', '#c77dff', '#ff8c2b', '#ff8fc0'];

export class Effects {
  constructor(scene, list) {
    this.list = [];
    list.forEach((fx, n) => {
      const st = STYLES[fx.name] || (fx.emoji ? [fx.emoji, fx.style || 'burst', fx.count || 8, fx.dur || 1.8] : null);
      if (!st) return;
      const [emoji, style, count, dur] = [fx.emoji || st[0], fx.style || st[1], Math.min(60, fx.count || st[2]), fx.dur || st[3]];
      const sprites = [];
      for (let i = 0; i < count; i++) {
        const confetti = fx.name === 'confetti';
        const m = new THREE.SpriteMaterial(confetti ? { color: CONFETTI[i % CONFETTI.length], transparent: true, depthWrite: false }
                                                    : { map: emojiTexture(emoji, 128), transparent: true, depthWrite: false });
        const s = new THREE.Sprite(m); s.visible = false; s.renderOrder = 20; scene.add(s);
        sprites.push({ s, m, a: hash(n * 31 + i * 7.1), b: hash(n * 17 + i * 3.3 + 5), c: hash(n * 5 + i * 11.7 + 9), small: confetti });
      }
      this.list.push({ ...fx, style, dur, sprites });
    });
  }
  update(t, where) {
    for (const fx of this.list) {
      const lt = t - fx.t, onNow = lt >= 0 && lt <= fx.dur + 0.8;
      const w = where[fx.at], ax = w && w.visible ? w.x : 0, az = w && w.visible ? w.z : 0, top = w && w.visible ? w.y + w.h : 1.4;
      for (let i = 0; i < fx.sprites.length; i++) {
        const p = fx.sprites[i], sp = p.s;
        if (!onNow) { sp.visible = false; continue; }
        let u, x = ax, y = top, z = az + 0.3, size = 0.34, alpha = 1;
        const ang = p.a * Math.PI * 2;
        if (fx.style === 'burst') { u = clamp(lt / fx.dur); const r = 0.3 + 1.2 * easeOut(u); x += Math.cos(ang) * r; y += -0.35 + Math.sin(ang) * r * 0.7 + 0.5 * u - 0.5 * u * u; size = 0.3 * (1 - u * u); alpha = 1 - u * u * u; }
        else if (fx.style === 'rise') { const d = i * (fx.dur * 0.45 / fx.sprites.length); u = clamp((lt - d) / (fx.dur * 0.6)); x += (p.a - 0.5) * 1.0 + 0.16 * Math.sin(lt * 3 + i); y += -0.25 + 1.5 * u; size = 0.28 * bell(Math.min(1, u * 1.15)); alpha = lt < d ? 0 : 1 - u * u; }
        else if (fx.style === 'above') { u = clamp(lt / fx.dur); y += 0.32 + 0.05 * Math.sin(lt * 6); x += 0.28; size = 0.46 * pop(clamp(lt / 0.3)) * (u > 0.85 ? 1 - (u - 0.85) / 0.15 : 1); }
        else if (fx.style === 'twinkle') { u = clamp(lt / fx.dur); const r = 0.55 + 0.75 * p.b; x += Math.cos(ang) * r; y += -0.55 + Math.sin(ang) * r * 0.9; z += 0.2; size = 0.3 * Math.abs(Math.sin(lt * 5 + p.c * 6)) * bell(u); }
        else if (fx.style === 'orbit') { u = clamp(lt / fx.dur); const a2 = ang + lt * 3.2; x += Math.cos(a2) * 0.75; z += Math.sin(a2) * 0.75; y += -1.2 + 1.5 * ((p.b + u) % 1); size = 0.24 * bell(u); }
        else if (fx.style === 'drip') { const cyc = ((lt * 1.6 + p.a) % 1); u = clamp(lt / fx.dur); x += (i % 2 ? 0.13 : -0.13); y += -0.42 - 0.6 * cyc * cyc; z += 0.25; size = 0.13 * (1 - cyc * 0.4) * (u > 0.9 ? 0 : 1); }
        else { u = clamp((lt - p.b * 0.9) / (fx.dur - 0.9)); x = (p.a - 0.5) * 11 + 0.4 * Math.sin(lt * 2 + i); y = 6.2 - 6.4 * u; z = -1.5 + p.c * 4; size = p.small ? 0.11 : 0.26; alpha = u <= 0 || u >= 1 ? 0 : 1; p.m.rotation = lt * (2 + p.c * 3) * (i % 2 ? 1 : -1); }
        sp.visible = size > 0.004 && alpha > 0.01;
        sp.position.set(x, y, z); sp.scale.set(size, p.small ? size * 0.6 : size, 1); p.m.opacity = clamp(alpha);
      }
    }
  }
}

// ------------------------------------------------------------------ headline sign (fixed to the screen)
export function makeSign(text, accent = '#ffb020') {
  const label = String(text || '').slice(0, 60);
  const tex = canvasTexture(`sign|${label}|${accent}`, 1400, 240, (x, w, h) => {
    x.clearRect(0, 0, w, h);
    const size = fitText(x, label, w - 180, 112);
    const tw = Math.min(w - 40, x.measureText(label).width + 150);
    roundRect(x, (w - tw) / 2, 22, tw, h - 44, (h - 44) / 2); x.fillStyle = 'rgba(255,255,255,0.96)'; x.fill();
    x.lineWidth = 12; x.strokeStyle = accent; x.stroke();
    x.fillStyle = '#1f2937'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.font = `bold ${size}px ${TEXT_FONT}`;
    x.fillText(label, w / 2, h / 2 + 4);
  });
  const m = new THREE.Mesh(G.plane, new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthTest: false, fog: false }));
  m.renderOrder = 50;
  m.userData.ratio = 1400 / 240;
  return m;
}
