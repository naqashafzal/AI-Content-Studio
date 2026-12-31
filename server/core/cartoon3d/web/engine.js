// Draws the show: for any time t it places the camera, poses every character, updates the scenery and
// renders one picture. Frames are independent, so several browser pages can draw different parts at once.
import { THREE, clamp, lerp, smooth, easeOut, bell, hash, pop, colour, G, canvasTexture, STYLE, BACKDROP, setStyle } from './util.js';
import { Character, poseAt, posAt, KNOWN_KINDS, EMOTIONS, ACTIONS } from './characters.js';
import { buildSet, SET_NAMES } from './sets.js';
import { makeItem, Effects, makeSign, SOLID_ITEMS, EFFECT_NAMES } from './items.js';

const S = { cur: -1 };
const V = new THREE.Vector3();
const ZOOM = 2.2;                 // (toon) how much longer the lens is: the camera stands that much further back

async function init(show) {
  try { await document.fonts.load('64px "Noto Color Emoji"', '✨'); } catch (e) { /* the fallback fonts still work */ }
  S.show = show; S.cur = -1;
  // "supersample" draws a bigger picture that ffmpeg scales down: smooth edges for less work than the driver's MSAA
  const big = clamp(show.supersample || 1, 1, 2);
  const W = Math.round(show.width * big / 2) * 2, H = Math.round(show.height * big / 2) * 2, canvas = document.getElementById('c');
  canvas.width = W; canvas.height = H;
  setStyle(show, W, H);                            // before anything is built: materials and shapes depend on it
  const toon = STYLE.toon;
  const renderer = S.renderer = new THREE.WebGLRenderer({ canvas, antialias: show.antialias === true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(1); renderer.setSize(W, H, false);
  renderer.shadowMap.enabled = show.shadows !== false && !toon; renderer.shadowMap.type = THREE.PCFShadowMap;
  const scene = S.scene = new THREE.Scene();
  scene.fog = new THREE.Fog('#ffffff', 22, 95);
  S.portrait = H > W;
  const camera = S.camera = new THREE.PerspectiveCamera(S.portrait ? 40 : 30, W / H, 0.1, 500);
  scene.add(camera);
  S.wide = null;
  if (toon) {
    // the far scenery keeps the normal lens (S.wide); the stage is seen through a long one, which flattens it
    S.wide = new THREE.PerspectiveCamera(camera.fov, W / H, 0.1, 500); S.wide.layers.set(BACKDROP);
    camera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2) / ZOOM));
    camera.near = 0.5; camera.updateProjectionMatrix();
    renderer.setOpaqueSort(linesLast);
  }
  S.hemi = new THREE.HemisphereLight('#ffffff', '#99bb77', 1); scene.add(S.hemi);
  const sun = S.sun = new THREE.DirectionalLight('#ffffff', 2); sun.castShadow = !toon;
  sun.shadow.mapSize.set(show.shadowMap || 2048, show.shadowMap || 2048);
  Object.assign(sun.shadow.camera, { left: -9, right: 9, top: 10, bottom: -6, near: 1, far: 60 });
  sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.035;
  scene.add(sun); scene.add(sun.target);
  S.fill = new THREE.DirectionalLight('#ffffff', 0.55); scene.add(S.fill);       // keeps faces readable from the camera side
  if (toon) for (const l of [S.hemi, sun, S.fill]) l.layers.enableAll();

  // scenes in the same place at the same time of day share one set: it is built once and looks the same
  const built = new Map();
  S.sets = show.scenes.map((sc) => {
    const key = JSON.stringify([sc.set, sc.time, sc.weather, sc.props, sc.seed]);
    if (!built.has(key)) { const e = buildSet(sc); e.group.visible = false; scene.add(e.group); built.set(key, e); }
    return built.get(key);
  });
  S.chars = show.cast.map((c, i) => { const ch = new Character(c, i); ch.root.visible = false; scene.add(ch.root); return ch; });
  S.blobs = toon ? S.chars.map((ch) => { const b = makeBlob(ch); scene.add(b); return b; }) : [];
  S.items = (show.items || []).map((it) => {
    const copies = [];
    const cols = Array.isArray(it.colors) && it.colors.length > 1 ? it.colors : null;
    for (let i = 0; i < Math.max(1, Math.min(12, cols ? cols.length : (it.count || 1))); i++) { const o = makeItem(cols ? { ...it, color: cols[i] } : it); o.group.visible = false; scene.add(o.group); copies.push(o); }
    return { ...it, copies };
  });
  S.effects = new Effects(scene, show.effects || []);
  S.signs = (show.signs || []).map((s) => { const m = makeSign(s.text, s.color); m.visible = false; camera.add(m); return { ...s, mesh: m }; });
  S.fade = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.MeshBasicMaterial({ color: '#ffffff', transparent: true, opacity: 0, depthTest: false, fog: false }));
  S.fade.position.z = -0.5; S.fade.renderOrder = 100; camera.add(S.fade);
  draw(0);                                         // compiles the shaders
  return { cast: S.chars.map((ch) => ({ id: ch.id, kind: ch.kind, height: +ch.height.toFixed(2) })), sets: S.sets.map((e) => e.name) };
}

function useLook(set) {
  const L = set.look, scene = S.scene;
  scene.background = colour(L.fog || L.low);
  scene.fog.color.copy(colour(L.fog || L.low));
  scene.fog.near = L.noFog ? 900 : L.fogNear; scene.fog.far = L.noFog ? 1000 : L.fogFar;
  S.hemi.color.copy(colour(L.hemiSky)); S.hemi.groundColor.copy(colour(L.hemiGround)); S.hemi.intensity = L.hemiI;
  S.sun.color.copy(colour(L.sun)); S.sun.intensity = L.sunI;
  S.sun.position.set(L.sunDir[0], L.sunDir[1], L.sunDir[2]).normalize().multiplyScalar(26);
  S.sun.target.position.set(0, 0, 0);
  S.fade.material.color.copy(colour(L.fog || L.low)).lerp(new THREE.Color('#ffffff'), 0.5);
  if (STYLE.toon) {
    // flat light: one even tone everywhere plus one key light from the front left. Their colours carry the mood of the place.
    const even = colour(L.hemiSky).multiplyScalar(L.hemiI).addScalar(0.55).multiplyScalar(0.285 * Math.PI);
    S.hemi.color.copy(even); S.hemi.groundColor.copy(even); S.hemi.intensity = 1;
    S.sun.color.copy(colour(L.sun)).multiplyScalar(L.sunI * 0.185 * Math.PI); S.sun.intensity = 1;
    if (set.time === 'sunset') S.sun.position.set(-0.9, 0.4, 0.75); else S.sun.position.set(-0.45, 0.75, 0.85);
    S.sun.position.normalize().multiplyScalar(26);
    S.fill.intensity = 0;
  }
}

// ------------------------------------------------------------------ (toon) helpers of the flat 2D style
// lines are drawn after the colours, so most of their dots are already hidden and cost nothing
function linesLast(a, b) {
  const la = a.material.userData.hull ? 1 : 0, lb = b.material.userData.hull ? 1 : 0;
  if (a.groupOrder !== b.groupOrder) return a.groupOrder - b.groupOrder;
  if (a.renderOrder !== b.renderOrder) return a.renderOrder - b.renderOrder;
  if (la !== lb) return la - lb;
  if (a.material.id !== b.material.id) return a.material.id - b.material.id;
  if (a.z !== b.z) return a.z - b.z;
  return a.id - b.id;
}
// the soft dark patch on the ground under a character (instead of real shadows)
function makeBlob(ch) {
  const tex = canvasTexture('blob', 128, 128, (c, w, h) => {
    const g = c.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, w / 2);
    g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.5, 'rgba(255,255,255,0.92)'); g.addColorStop(1, 'rgba(255,255,255,0)');
    c.clearRect(0, 0, w, h); c.fillStyle = g; c.fillRect(0, 0, w, h);
  });
  const b = new THREE.Mesh(G.plane, new THREE.MeshBasicMaterial({ map: tex, color: '#101a30', transparent: true, opacity: 0.3, depthWrite: false }));
  b.visible = false; b.renderOrder = -1;
  b.userData.r = clamp(ch.width * 0.46, 0.26, 0.8);
  return b;
}
function placeBlobs(set) {
  const cam = S.camera, y0 = set.groundY || 0;
  S.chars.forEach((ch, i) => {
    const b = S.blobs[i], p = ch.root.position;
    b.visible = ch.root.visible;
    if (!b.visible) return;
    // smaller and lighter while the character is in the air
    const air = Math.max(0, p.y - y0), k = (ch.root.scale.x / ch.size) / (1 + 0.55 * air), r = b.userData.r * k;
    // the ground is seen almost from the side, so the patch is long toward the camera: on the picture it is a neat oval
    const dx = cam.position.x - p.x, dz = cam.position.z - p.z, flat = Math.hypot(dx, dz), slope = Math.max(0.02, (cam.position.y - y0) / Math.max(0.1, flat));
    b.position.set(p.x, y0 + 0.03, p.z);
    b.rotation.set(-Math.PI / 2, 0, Math.atan2(dx, dz));
    b.scale.set(2 * r, 2 * r * clamp(0.3 / slope, 1, 4.5), 1);
    b.material.opacity = 0.32 * (0.5 + 0.5 * clamp(k));
  });
}
// the same framing through the long lens: same height and side as the normal camera, ZOOM times further back
function flatLens(target) {
  const w = S.wide, c = S.camera;
  c.position.set(w.position.x, w.position.y, target.z + (w.position.z - target.z) * ZOOM);
  c.lookAt(target);
  S.back = c.position.distanceTo(target) - w.position.distanceTo(target);
}
// far scenery first (normal lens), then the stage on top (long lens)
function drawToon(set) {
  const r = S.renderer, scene = S.scene, L = set.look, bg = scene.background;
  const near = L.noFog ? 900 : L.fogNear, far = L.noFog ? 1000 : L.fogFar;
  scene.fog.near = near; scene.fog.far = far;
  r.autoClear = true;
  r.render(scene, S.wide);
  // the stage: a little less haze than in the 3D look, counted from where the normal camera would stand
  scene.fog.near = S.back + near * 1.5; scene.fog.far = S.back + far * 1.7;
  scene.background = null; r.autoClear = false; r.clearDepth();
  r.render(scene, S.camera);
  scene.background = bg; r.autoClear = true;
}

const span = (list, t) => { for (const s of list || []) if (t >= s.t0 && t < s.t1) return s; return null; };

function rainbowAlpha(sc, t) {
  let v = sc.rainbow0 ? 1 : 0;
  for (const e of sc.rainbow || []) { if (t < e.t) break; v = lerp(v, e.on ? 1 : 0, smooth((t - e.t) / 1.6)); }
  return v;
}

function placeCamera(sh, t, where, set) {
  const cam = S.wide || S.camera, tanV = Math.tan((cam.fov * Math.PI) / 360), tanH = tanV * cam.aspect;
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity, z = 0, n = 0;
  const add = (x, yLow, yHigh, zz, half) => { x0 = Math.min(x0, x - half); x1 = Math.max(x1, x + half); y0 = Math.min(y0, yLow); y1 = Math.max(y1, yHigh); z += zz; n++; };
  let ids = (sh.targets || []).filter((id) => where[id] && where[id].visible);
  if (!ids.length) ids = Object.keys(where).filter((id) => where[id].visible);
  // somebody still walking in from far away does not pull the camera back: they walk into the picture
  const reach = S.portrait ? 2.6 : 5.2, mid = ids.reduce((m, id) => m + clamp(where[id].x, -reach, reach), 0) / Math.max(1, ids.length);
  for (const id of ids) { const w = where[id]; add(ids.length > 1 ? clamp(w.x, mid - reach, mid + reach) : w.x, w.y, w.y + w.h, w.z, Math.max(0.35, w.w / 2)); }
  for (const it of S.items) if (it.box && t >= it.t0 && t < it.t1 && (sh.type === 'show' || sh.type === 'wide' || sh.type === 'group')) add(it.box.x, it.box.y - it.box.h / 2, it.box.y + it.box.h / 2, it.box.z, it.box.w / 2);
  if (!n) add(0, 0, 1.4, 0, 2.2);
  z /= n;
  const cx = (x0 + x1) / 2, type = sh.type || 'wide';
  let bw = x1 - x0, bh = y1 - y0, cy = (y0 + y1) / 2;
  let dist, elev = 0.1, lookUp = 0;
  if (type === 'single') { bw = bw * 1.2 + 0.9; bh = bh * 1.32 + 0.2; dist = Math.max(bw / 2 / tanH, bh / 2 / tanV, 2.7); elev = 0.05; }
  else if (type === 'two' || type === 'show') { bw = bw * 1.15 + 0.8; bh = bh * 1.32 + 0.25; dist = Math.max(bw / 2 / tanH, bh / 2 / tanV, 3.4); elev = 0.06; }
  else if (type === 'group') { bw = bw * 1.15 + 1.0; bh = bh * 1.35 + 0.3; dist = Math.max(bw / 2 / tanH, bh / 2 / tanV, 4.6); elev = 0.07; }
  else { bw = S.portrait ? Math.max(bw * 1.2 + 1.0, 2.9) : Math.max(bw * 1.3 + 2.0, 8.2); bh = bh * 1.7 + 0.8; dist = Math.max(bw / 2 / tanH, bh / 2 / tanV, 6.6); elev = type === 'sky' ? 0.0 : 0.09; if (type === 'sky') lookUp = 0.17; }
  const u = clamp((t - sh.t0) / Math.max(0.01, sh.t1 - sh.t0)), v = sh.v || 0;
  const push = type === 'wide' && sh.establish ? lerp(1.32, 1.0, easeOut(u)) : lerp(1.05, 0.95, u);
  dist *= push;
  if (set.indoor) dist = Math.min(dist, 15);
  const side = ((v % 3) - 1) * (type === 'wide' || type === 'sky' ? 0.1 : 0.17) + (u - 0.5) * 0.07 * (v % 2 ? 1 : -1);
  // the words of the video sit at the bottom, so the subject is framed a little above the middle
  const lift = dist * tanV * (S.portrait ? 0.2 : 0.07);
  const target = V.set(cx, cy - lift + dist * lookUp, z);
  cam.position.set(target.x + Math.sin(side) * Math.cos(elev) * dist, target.y + Math.sin(elev) * dist, target.z + Math.cos(side) * Math.cos(elev) * dist);
  if (cam.position.y < 0.35) cam.position.y = 0.35;
  if (sh.shake) { const k = sh.shake * bell(u) * 0.05; cam.position.x += Math.sin(t * 47) * k; cam.position.y += Math.cos(t * 53) * k; }
  cam.lookAt(target);
  if (S.wide) flatLens(target);
  return dist;
}

function updateItems(t, where) {
  for (const it of S.items) {
    const on = t >= it.t0 && t < it.t1, n = it.copies.length;
    if (!on) { for (const o of it.copies) o.group.visible = false; continue; }
    const lt = t - it.t0, left = it.t1 - t;
    const vis = Object.keys(where).filter((id) => where[id].visible);
    const near = where[it.near] && where[it.near].visible ? where[it.near] : null;
    let cx = 0, cy = 1.5, cz = 0, k = 1;
    const top = vis.reduce((m, id) => Math.max(m, where[id].y + where[id].h), 1.2);
    if (n > 1) { cy = top + 0.85; k = Math.min(1, 5.2 / (n * 1.15)); cz = -0.4; cx = vis.length ? vis.reduce((s, id) => s + where[id].x, 0) / vis.length : 0; }
    else if (near) {
      // beside the speaker, on the side with the most room; above it when both sides are taken
      let gapL = 9, gapR = 9;
      for (const id of vis) { const o = where[id]; if (!o || o === near) continue; const d = o.x - near.x; if (d < 0) gapL = Math.min(gapL, -d); else gapR = Math.min(gapR, d); }
      if (!S.portrait && Math.max(gapL, gapR) >= 2.4) { const side = gapR > gapL ? 1 : gapR < gapL ? -1 : (near.x > 0.4 ? -1 : 1); cx = near.x + side * (near.w / 2 + 0.72); cy = near.y + Math.max(0.7, near.h * 0.66); cz = near.z + 0.05; }
      else { cx = near.x; cy = near.y + near.h + 0.62; cz = near.z - 0.25; }
    }
    else { cy = top + 0.85; cz = -0.3; }
    const w0 = it.copies[0].w, h0 = it.copies[0].h;
    it.box = { x: cx, y: cy, z: cz, w: (n > 1 ? n * 1.15 : 1) * w0 * k, h: h0 * k };
    it.copies.forEach((o, i) => {
      const d = n > 1 ? i * Math.min(0.28, (it.t1 - it.t0) * 0.6 / n) : 0, a = lt - d;
      const s = a <= 0 ? 0 : pop(clamp(a / 0.38)) * (left < 0.22 ? left / 0.22 : 1) * k;
      o.group.visible = s > 0.01;
      o.group.position.set(cx + (i - (n - 1) / 2) * 1.15 * w0 * k, cy + 0.06 * Math.sin(t * 2.2 + i), cz);
      o.group.scale.setScalar(Math.max(0.001, s));
      o.group.rotation.set(0, o.spin ? t * 1.1 + i : 0.16 * Math.sin(t * 1.3 + i), o.spin ? 0 : 0.04 * Math.sin(t * 1.7 + i));
    });
  }
}

function draw(t) {
  const show = S.show;
  let si = show.scenes.findIndex((s) => t >= s.t0 && t < s.t1);
  if (si < 0) si = t < show.scenes[0].t0 ? 0 : show.scenes.length - 1;
  const set = S.sets[si], sc = show.scenes[si];
  if (si !== S.cur) { S.sets.forEach((e) => { e.group.visible = e === set; }); useLook(set); S.cur = si; }
  const where = {};
  for (const ch of S.chars) {
    const tr = show.chars[ch.id] || {}, p = posAt(tr, t);
    where[ch.id] = { x: p.x, z: p.z, y: p.air + (set.float ? 0.35 + (ch.fly ? 0.3 : 0) : 0), h: ch.height, w: ch.width, visible: !!span(tr.on, t) };
  }
  updateItems(t, where);
  const sh = span(show.shots, t) || { type: 'wide', t0: sc.t0, t1: sc.t1, targets: [] };
  const dist = placeCamera(sh, t, where, set);
  where.cam = { x: S.camera.position.x, z: S.camera.position.z, visible: true };
  S.fill.position.copy(S.camera.position);
  const ctx = { where, mouth: show.mouth, fps: show.fps, float: set.float, groundY: set.groundY || 0 };
  for (const ch of S.chars) ch.apply(poseAt(ch, show.chars[ch.id] || {}, t, ctx));
  if (STYLE.toon) placeBlobs(set);
  S.effects.update(t, where);
  set.update(t, { rainbow: rainbowAlpha(sc, t) });
  const flash = set.flash ? set.flash(t) : 0;
  S.hemi.intensity = (STYLE.toon ? 1 : set.look.hemiI) * (1 + 1.8 * flash);
  // headline sign, fixed to the top of the picture
  const tanV = Math.tan((S.camera.fov * Math.PI) / 360), D = 4, fh = 2 * D * tanV, fw = fh * S.camera.aspect;
  for (const s of S.signs) {
    const on = t >= s.t0 && t < s.t1; s.mesh.visible = on;
    if (!on) continue;
    const w = fw * (S.portrait ? 0.86 : 0.46), k = pop(clamp((t - s.t0) / 0.35)) * clamp((s.t1 - t) / 0.2);
    s.mesh.scale.set(w * k, (w / s.mesh.userData.ratio) * k, 1);
    s.mesh.position.set(0, fh * (S.portrait ? 0.37 : 0.4), -D);
  }
  // soft dip at scene changes and at the very start
  let fade = clamp(1 - t / 0.45);
  // (only where the place, the time of day or the weather really changes)
  show.scenes.forEach((b, i) => {
    const a = show.scenes[i - 1];
    if (a && (a.set !== b.set || a.time !== b.time || a.weather !== b.weather)) fade = Math.max(fade, clamp(1 - Math.abs(t - b.t0) / 0.3));
  });
  S.fade.material.opacity = fade; S.fade.visible = fade > 0.004;
  S.fade.scale.set(S.camera.aspect * 2, 2, 1);
  if (STYLE.toon) drawToon(set); else S.renderer.render(S.scene, S.camera);
  return dist;
}

const toBlob = (type, q) => new Promise((res) => document.getElementById('c').toBlob(res, type, q));

window.cartoon = {
  init,
  draw,
  async still(t) { draw(t); return document.getElementById('c').toDataURL('image/jpeg', 0.92); },
  // draws frames f0..f1-1 and posts each one to the local collector
  async range(f0, f1, url, quality = 0.95) {
    const fps = S.show.fps;
    for (let f = f0; f < f1; f++) {
      draw(f / fps);
      const blob = await toBlob('image/jpeg', quality);
      const r = await fetch(`${url}&f=${f}`, { method: 'POST', body: blob });
      if (!r.ok) throw new Error(`collector answered ${r.status}`);
    }
    return f1 - f0;
  },
  // how much work the last picture was (for tuning): draw calls and triangles
  stats: () => ({ calls: S.renderer.info.render.calls, triangles: S.renderer.info.render.triangles, w: S.renderer.domElement.width, h: S.renderer.domElement.height }),
  catalogue: () => ({ kinds: KNOWN_KINDS, sets: SET_NAMES, emotions: EMOTIONS, actions: ACTIONS, items: SOLID_ITEMS, effects: EFFECT_NAMES }),
};
window.READY = true;
