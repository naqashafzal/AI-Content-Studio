// Places where a scene happens: sky, light, ground, plants, buildings, weather and moving background props.
import { THREE, clamp, lerp, smooth, hash, rng, colour, shade, mat, G, mesh, group, ball, canvasTexture, lit, outline, far } from './util.js';

const TIMES = {
  morning: { top: '#4da8ff', mid: '#a9d8ff', low: '#eef6ff', sun: '#fff1d6', sunI: 2.5, hemiSky: '#e6f3ff', hemiGround: '#c2dc9c', hemiI: 1.25, sunDir: [5, 7, 7], stars: 0 },
  day: { top: '#2f95f5', mid: '#8fcbff', low: '#d9efff', sun: '#ffffff', sunI: 2.7, hemiSky: '#e8f4ff', hemiGround: '#bcd69a', hemiI: 1.3, sunDir: [3, 9, 6], stars: 0 },
  sunset: { top: '#4a5fd0', mid: '#f08a7a', low: '#ffc978', sun: '#ffb070', sunI: 2.2, hemiSky: '#ffd2c0', hemiGround: '#b59a80', hemiI: 1.05, sunDir: [-7, 3.5, 5], stars: 0.15 },
  night: { top: '#070d2b', mid: '#16245c', low: '#33488c', sun: '#aebfff', sunI: 1.25, hemiSky: '#7f93d9', hemiGround: '#3c4a70', hemiI: 0.95, sunDir: [-4, 8, 6], stars: 1 },
  storm: { top: '#48566a', mid: '#75869a', low: '#a6b3bf', sun: '#cfd9e6', sunI: 1.2, hemiSky: '#b6c4d4', hemiGround: '#7f8f86', hemiI: 1.15, sunDir: [3, 8, 6], stars: 0 },
  indoor: { top: '#f4e3c8', mid: '#f4e3c8', low: '#f4e3c8', sun: '#fff2dc', sunI: 1.9, hemiSky: '#fff3e0', hemiGround: '#d9b78c', hemiI: 1.35, sunDir: [3, 8, 7], stars: 0 },
  space: { top: '#02030a', mid: '#05081a', low: '#0b1030', sun: '#ffffff', sunI: 2.6, hemiSky: '#8a94c8', hemiGround: '#40425a', hemiI: 0.85, sunDir: [6, 6, 6], stars: 1 },
  underwater: { top: '#0d5fa6', mid: '#1583c4', low: '#22a6d4', sun: '#bfeaff', sunI: 1.8, hemiSky: '#9fe0ff', hemiGround: '#2f7fa6', hemiI: 1.3, sunDir: [1, 10, 3], stars: 0 },
};
const SETS = {
  meadow: { ground: '#79cf58', trees: 12, pines: 0, palms: 0, bushes: 8, flowers: 70, tufts: 140, rocks: 5, hills: '#6cc04f', clouds: 7 },
  forest: { ground: '#63b54c', trees: 46, pines: 14, bushes: 18, flowers: 28, tufts: 150, rocks: 8, mushrooms: 9, hills: '#4f9e45', clouds: 4, fogNear: 16, fogFar: 70 },
  jungle: { ground: '#55a94a', trees: 26, palms: 18, bushes: 30, flowers: 40, tufts: 150, rocks: 6, hills: '#3f8f42', clouds: 4, fogNear: 14, fogFar: 60 },
  beach: { ground: '#f3dfa2', palms: 8, rocks: 7, shells: 14, sea: -7, hills: null, clouds: 6 },
  island: { ground: '#f3dfa2', palms: 6, rocks: 5, shells: 10, sea: 0, islandR: 7, hills: null, clouds: 6 },
  underwater: { ground: '#d8c48a', seaweed: 34, corals: 16, rocks: 10, bubbles: 60, float: true, time: 'underwater', hills: '#2f7fa6', fogNear: 5, fogFar: 38, clouds: 0 },
  snow: { ground: '#f2f7ff', pines: 26, rocks: 6, mountains: 1, snowfall: true, hills: '#e6eefb', clouds: 5, snowy: true },
  mountain: { ground: '#7cc85c', pines: 22, trees: 6, rocks: 12, flowers: 30, tufts: 90, mountains: 1, hills: '#6ab455', clouds: 6 },
  desert: { ground: '#eac57c', cacti: 14, rocks: 14, mesas: 1, hills: '#e0b468', clouds: 2 },
  city: { ground: '#9aa3ae', buildings: 1, road: 1, lamps: 4, trees: 5, hills: null, clouds: 5 },
  village: { ground: '#7fcf5c', houses: 6, trees: 12, bushes: 8, fences: 1, path: 1, flowers: 40, tufts: 90, hills: '#6cc04f', clouds: 6 },
  farm: { ground: '#86cf5a', houses: 2, barn: 1, trees: 8, fences: 1, hay: 5, path: 1, flowers: 30, tufts: 90, hills: '#73c350', clouds: 6 },
  flood: { ground: '#7fb85c', houses: 7, trees: 8, sea: -0.22, islandR: 4.6, debris: 8, hills: '#6aa85a', clouds: 9, weather: 'rain', submerged: true },
  park: { ground: '#79cf58', trees: 12, bushes: 10, flowers: 60, tufts: 110, benches: 2, lamps: 2, path: 1, fences: 1, hills: '#6cc04f', clouds: 6 },
  garden: { ground: '#7ad25a', trees: 6, bushes: 14, flowers: 150, tufts: 100, fences: 1, veg: 1, hills: '#6cc04f', clouds: 6 },
  castle: { ground: '#79cf58', trees: 12, bushes: 6, flowers: 50, tufts: 100, castle: 1, path: 1, hills: '#6cc04f', clouds: 6 },
  cave: { ground: '#8a7560', cave: 1, rocks: 22, crystals: 12, time: 'night', hills: null, clouds: 0, fogNear: 8, fogFar: 40 },
  space: { ground: '#b7bbc7', craters: 16, rocks: 12, time: 'space', planets: 1, hills: null, clouds: 0, noFog: true },
  room: { indoor: 'room' }, bedroom: { indoor: 'bedroom' }, kitchen: { indoor: 'kitchen' }, classroom: { indoor: 'classroom' },
  shop: { indoor: 'shop' }, hospital: { indoor: 'hospital' }, lab: { indoor: 'lab' }, office: { indoor: 'office' },
};
const SET_ALIASES = {
  field: 'meadow', grass: 'meadow', hill: 'meadow', hills: 'meadow', outdoor: 'meadow', outside: 'meadow', valley: 'meadow', sky: 'meadow',
  woods: 'forest', wood: 'forest', rainforest: 'jungle', swamp: 'jungle', savanna: 'desert', safari: 'desert',
  sea: 'island', ocean: 'island', shore: 'beach', coast: 'beach', seaside: 'beach', lake: 'beach', river: 'beach', pond: 'park',
  sea_floor: 'underwater', reef: 'underwater', aquarium: 'underwater', winter: 'snow', arctic: 'snow', ice: 'snow', north_pole: 'snow',
  mountains: 'mountain', volcano: 'mountain', canyon: 'desert', dunes: 'desert', town: 'city', street: 'city', road: 'city', downtown: 'city',
  market: 'village', neighborhood: 'village', neighbourhood: 'village', barn: 'farm', ranch: 'farm', flooded: 'flood', playground: 'park',
  backyard: 'garden', yard: 'garden', orchard: 'garden', palace: 'castle', kingdom: 'castle', tower: 'castle', cavern: 'cave', mine: 'cave',
  moon: 'space', planet: 'space', galaxy: 'space', mars: 'space', home: 'room', house: 'room', living_room: 'room', indoor: 'room', inside: 'room',
  school: 'classroom', class: 'classroom', library: 'classroom', store: 'shop', supermarket: 'shop', clinic: 'hospital', laboratory: 'lab',
  studio: 'office', museum: 'room', restaurant: 'kitchen', cafe: 'kitchen', bakery: 'kitchen', zoo: 'park', stadium: 'park', camp: 'forest',
};
export const SET_NAMES = Object.keys(SETS);
export function resolveSet(name) {
  const key = String(name || 'meadow').toLowerCase().trim().replace(/[\s-]+/g, '_');
  if (SETS[key]) return key;
  if (SET_ALIASES[key]) return SET_ALIASES[key];
  for (const w of key.split('_')) { if (SETS[w]) return w; if (SET_ALIASES[w]) return SET_ALIASES[w]; }
  return 'meadow';
}

function instanced(parent, geo, material, list, shadow = true) {
  if (!list.length) return null;
  const im = new THREE.InstancedMesh(geo, material, list.length);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), p = new THREE.Vector3(), s = new THREE.Vector3();
  list.forEach((it, i) => {
    e.set(...(it.r || [0, 0, 0])); q.setFromEuler(e); p.set(...it.p);
    if (Array.isArray(it.s)) s.set(...it.s); else s.setScalar(it.s);
    im.setMatrixAt(i, m.compose(p, q, s));
    if (it.c) im.setColorAt(i, it.c);
  });
  im.castShadow = shadow; im.receiveShadow = true;
  im.frustumCulled = false;
  if (shadow) outline(im);                 // (2D look) solid things get their dark line
  parent.add(im);
  return im;
}
const WHITE = () => lit({ color: '#ffffff', roughness: 0.75 });

export function buildSet(spec, opts = {}) {
  const name = resolveSet(spec.set), cfg = { ...SETS[name] }, R = rng((spec.seed || 1) * 7919 + name.length);
  const weather = String(spec.weather || cfg.weather || 'clear').toLowerCase();
  let time = String(cfg.time || spec.time || 'day').toLowerCase();
  if (!TIMES[time]) time = /night|midnight|dark/.test(time) ? 'night' : /sunset|dusk|evening|sunrise|dawn/.test(time) ? 'sunset' : /morning/.test(time) ? 'morning' : 'day';
  const stormy = /storm|thunder/.test(weather), rainy = stormy || /rain|drizzle|shower/.test(weather);
  const base = cfg.indoor ? TIMES.indoor : (stormy || (rainy && time !== 'night')) && !cfg.time ? TIMES.storm : TIMES[time];
  const look = { ...base, fogNear: cfg.fogNear || 22, fogFar: cfg.fogFar || 95, noFog: !!cfg.noFog || !!cfg.indoor };
  if (/fog|mist/.test(weather)) { look.fogNear = 6; look.fogFar = 40; }
  const g = group(), updates = [], B = { trunk: [], leaf: [], cone: [], rock: [], stem: [], bloom: [], tuft: [], white: [], box: [] };
  const props = (spec.props || []).map((p) => String(p).toLowerCase());
  const has = (re) => props.some((p) => re.test(p));
  const rr = (a, b) => a + (b - a) * R();
  const env = { group: g, look, float: !!cfg.float, indoor: !!cfg.indoor, name, time, rainbow: null, water: null };
  // a place behind or beside the stage (the stage itself, x -4.5..4.5 and z -1.6..4, stays clear)
  const spot = (zMin = -34, zMax = 2, xMax = 30, clearX = 5) => {
    for (let i = 0; i < 30; i++) {
      const x = rr(-xMax, xMax), z = rr(zMin, zMax);
      if (Math.abs(x) < clearX && z > -2.6) continue;
      if (cfg.road && z < -2.2 && z > -7.2) continue;
      if (cfg.sea !== undefined && !cfg.islandR && z < cfg.sea + 1) continue;
      if (cfg.islandR && Math.hypot(x, z) > cfg.islandR - 0.8) continue;
      return [x, z];
    }
    return [rr(-xMax, xMax) < 0 ? -xMax : xMax, zMin];
  };

  // ---------------------------------------------------------------- sky
  if (!cfg.indoor) {
    const geo = new THREE.SphereGeometry(140, 24, 16), cols = [], pos = geo.attributes.position;
    const top = colour(look.top), mid = colour(look.mid), low = colour(look.low), c = new THREE.Color();
    for (let i = 0; i < pos.count; i++) {
      const h = clamp(pos.getY(i) / 140, -0.2, 1);
      if (h < 0.18) c.copy(low).lerp(mid, clamp((h + 0.05) / 0.23)); else c.copy(mid).lerp(top, clamp((h - 0.18) / 0.6));
      cols.push(c.r, c.g, c.b);
    }
    geo.setAttribute('color', new THREE.Float32BufferAttribute(cols, 3));
    const sky = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide, fog: false, depthWrite: false }));
    sky.renderOrder = -10; g.add(far(sky));
    look.fog = cfg.float ? look.mid : look.low;
    if (look.stars > 0) {
      const n = 700, p = new Float32Array(n * 3);
      for (let i = 0; i < n; i++) { const a = R() * 6.28, b = Math.asin(R() * 0.95 + 0.04); p.set([Math.cos(a) * Math.cos(b) * 130, Math.sin(b) * 130, Math.sin(a) * Math.cos(b) * 130], i * 3); }
      const sg = new THREE.BufferGeometry(); sg.setAttribute('position', new THREE.BufferAttribute(p, 3));
      g.add(far(new THREE.Points(sg, new THREE.PointsMaterial({ color: '#ffffff', size: 2.2, sizeAttenuation: false, fog: false, transparent: true, opacity: 0.55 + 0.45 * look.stars }))));
    }
    // sun or moon
    if (name !== 'underwater' && !stormy && !(rainy && time !== 'night')) {
      const night = time === 'night' || time === 'space';
      const d = new THREE.Vector3(night ? -0.35 : (time === 'sunset' ? -0.55 : 0.45), time === 'sunset' ? 0.16 : 0.5, -1).normalize().multiplyScalar(118);
      if (name === 'space') { far(ball('#3f8cff', 9, [d.x, d.y + 8, d.z], { to: g, m: { basic: true }, shadow: false })); far(ball('#57c26a', [4.5, 3.5, 1], [d.x - 2, d.y + 9, d.z + 8.2], { to: g, m: { basic: true }, shadow: false })); }
      else {
        const disc = new THREE.Mesh(G.sphere, new THREE.MeshBasicMaterial({ color: night ? '#f6f3d8' : (time === 'sunset' ? '#ffd9a0' : '#fff7c7'), fog: false }));
        disc.scale.setScalar(night ? 4.5 : 5.5); disc.position.copy(d); g.add(far(disc));
        const halo = new THREE.Mesh(G.sphere, new THREE.MeshBasicMaterial({ color: night ? '#b9c6ff' : '#fff2b0', transparent: true, opacity: 0.22, fog: false, depthWrite: false }));
        halo.scale.setScalar(night ? 6.5 : 8.5); halo.position.copy(d); g.add(far(halo));
        if (night) { const bite = new THREE.Mesh(G.sphere, new THREE.MeshBasicMaterial({ color: look.mid, fog: false })); bite.scale.setScalar(3.9); bite.position.copy(d).add(new THREE.Vector3(2.0, 1.1, 1)); g.add(far(bite)); }
      }
    }
  }

  // ---------------------------------------------------------------- ground
  const groundCol = colour(cfg.ground || '#79cf58');
  let groundY = 0;
  if (cfg.indoor) indoor(cfg.indoor, g, R, env, updates, has);
  else {
    if (cfg.islandR) {
      const top = mesh(G.cyl, mat(groundCol), { to: g, s: [cfg.islandR, 1.2, cfg.islandR], p: [0, -0.6, 0] }); top.castShadow = false;
      mesh(new THREE.CylinderGeometry(cfg.islandR, cfg.islandR + 2.2, 1, 28, 1, true), mat(shade(groundCol, -0.12)), { to: g, p: [0, -0.5, 0], shadow: false });
    } else {
      const ground = new THREE.Mesh(new THREE.CircleGeometry(120, 40), mat(groundCol, { rough: 0.9 }));
      ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; g.add(ground);
    }
    // soft patches of lighter and darker ground
    for (let i = 0; i < 26 && !cfg.islandR; i++) { const [x, z] = [rr(-28, 28), rr(-30, 6)]; const d = new THREE.Mesh(G.disc, mat(shade(groundCol, rr(-0.07, 0.09)), { rough: 0.9 })); d.rotation.x = -Math.PI / 2; d.position.set(x, 0.006 + i * 0.0004, z); d.scale.set(rr(1.5, 4.5), rr(1, 2.6), 1); d.receiveShadow = true; g.add(d); }
    if (cfg.hills) for (let i = 0; i < 13; i++) { const a = -Math.PI * (0.06 + 0.88 * (i / 12)), r = rr(46, 70); ball(shade(colour(cfg.hills), rr(-0.1, 0.1)), [rr(14, 24), rr(4, 9), rr(10, 16)], [Math.cos(a) * r, -1, Math.sin(a) * r], { to: g, shadow: false }); }
    if (cfg.mountains) for (let i = 0; i < 7; i++) { const x = -60 + i * 20 + rr(-5, 5), h = rr(22, 38), z = rr(-88, -70); mesh(G.cone, mat(cfg.snowy ? '#cfdcf0' : '#8fa3b8', { flat: true }), { to: g, s: [h * 0.8, h, h * 0.8], p: [x, h / 2 - 1, z], shadow: false }); mesh(G.cone, mat('#ffffff', { flat: true }), { to: g, s: [h * 0.27, h * 0.34, h * 0.27], p: [x, h * 0.835 - 1, z], shadow: false }); }
    if (cfg.mesas) for (let i = 0; i < 6; i++) { const w = rr(8, 16), h = rr(6, 14); mesh(G.cyl, mat(shade(colour('#d18a54'), rr(-0.1, 0.1)), { flat: true }), { to: g, s: [w, h, w * 0.7], p: [-55 + i * 22 + rr(-4, 4), h / 2, rr(-70, -45)], shadow: false }); }
    if (cfg.sea !== undefined) water(g, env, updates, cfg.islandR ? cfg.sea : -0.05, cfg.islandR ? null : cfg.sea, name === 'flood' ? '#6f9fb0' : '#2f9fe0');
    if (has(/pond|lake|river|stream|puddle/) && cfg.sea === undefined) { const w = new THREE.Mesh(G.disc, mat('#49b3ef', { rough: 0.15 })); w.rotation.x = -Math.PI / 2; w.scale.set(5.5, 2.6, 1); w.position.set(-7.5, 0.02, -6); g.add(w); for (let i = 0; i < 7; i++) B.rock.push({ p: [-7.5 + Math.cos(i) * 5.6, 0.1, -6 + Math.sin(i) * 2.7], s: rr(0.25, 0.5), c: colour('#9aa3ad') }); }
    if (cfg.path) { const p = new THREE.Mesh(G.plane, mat('#e2c58f', { rough: 0.95 })); p.rotation.x = -Math.PI / 2; p.scale.set(3.2, 60, 1); p.position.set(6.5, 0.012, -24); p.rotation.z = 0.25; p.receiveShadow = true; g.add(p); }
    if (cfg.road) { const r = new THREE.Mesh(G.plane, mat('#4b525c', { rough: 0.9 })); r.rotation.x = -Math.PI / 2; r.scale.set(240, 4.4, 1); r.position.set(0, 0.012, -4.7); r.receiveShadow = true; g.add(r); for (let i = -14; i <= 14; i++) B.box.push({ p: [i * 3, 0.02, -4.7], s: [1.2, 0.01, 0.12], c: colour('#f5f5f5') }); }
    if (cfg.craters) for (let i = 0; i < cfg.craters; i++) { const [x, z] = spot(-30, 4, 26, 3.5); const d = new THREE.Mesh(G.ring, mat('#8f94a3')); d.rotation.x = -Math.PI / 2; d.scale.set(rr(0.6, 2.2), rr(0.6, 2.2), 2.5); d.position.set(x, 0.02, z); g.add(d); }

    // ---------------------------------------------------------------- plants and things
    const leafBase = cfg.snowy ? '#dfeaf5' : name === 'jungle' ? '#2f9a45' : '#3fa74a';
    const tree = (x, z, k) => { const h = rr(1.6, 2.6) * k; B.trunk.push({ p: [x, h / 2, z], s: [0.16 * k, h, 0.16 * k], c: colour('#8a5a34') }); const lc = shade(colour(leafBase), rr(-0.12, 0.16)); for (let j = 0; j < 3; j++) B.leaf.push({ p: [x + rr(-0.45, 0.45) * k, h + rr(0.1, 0.9) * k, z + rr(-0.4, 0.4) * k], s: rr(0.75, 1.15) * k, c: lc }); };
    const pine = (x, z, k) => { const h = rr(0.5, 0.8) * k; B.trunk.push({ p: [x, h / 2, z], s: [0.13 * k, h, 0.13 * k], c: colour('#7a5030') }); const lc = shade(colour(cfg.snowy ? '#5f9c8a' : '#2f8a4a'), rr(-0.1, 0.12)); for (let j = 0; j < 3; j++) { const s = (1.15 - j * 0.3) * k; B.cone.push({ p: [x, h + 0.55 * k + j * 0.72 * k, z], s: [s, 1.25 * k, s], c: j === 2 && cfg.snowy ? colour('#ffffff') : lc }); } };
    const palm = (x, z, k) => { const h = rr(3, 4.4) * k, lean = rr(-0.18, 0.18); for (let j = 0; j < 5; j++) B.trunk.push({ p: [x + lean * j * 0.5, h * (j + 0.5) / 5, z], s: [0.14 * k, h / 5 + 0.05, 0.14 * k], c: colour('#a57c4a'), r: [0, 0, -lean * 0.5] }); const tx = x + lean * 2.4; for (let j = 0; j < 7; j++) { const a = (j / 7) * 6.28; B.leaf.push({ p: [tx + Math.cos(a) * 0.9 * k, h - 0.12, z + Math.sin(a) * 0.9 * k], s: [1.05 * k, 0.1 * k, 0.3 * k], r: [0, -a, -0.38], c: shade(colour('#3fae4a'), rr(-0.1, 0.1)) }); } };
    for (let i = 0; i < (cfg.trees || 0); i++) { const [x, z] = spot(name === 'forest' || name === 'jungle' ? -30 : -34, 1.5, 30, 5.2); tree(x, z, rr(0.9, 1.5)); }
    for (let i = 0; i < (cfg.pines || 0); i++) { const [x, z] = spot(-34, 1.5, 30, 5.2); pine(x, z, rr(0.9, 1.6)); }
    for (let i = 0; i < (cfg.palms || 0); i++) { const [x, z] = spot(-22, 1, 22, 5); palm(x, z, rr(0.85, 1.2)); }
    if (has(/big tree|large tree|giant tree|old tree|oak|tree house|treehouse/)) { tree(-4.9, -1.4, 2.3); }
    for (let i = 0; i < (cfg.bushes || 0); i++) { const [x, z] = spot(-22, 2, 22, 4.8); const lc = shade(colour(leafBase), rr(-0.05, 0.2)); for (let j = 0; j < 3; j++) B.leaf.push({ p: [x + rr(-0.4, 0.4), rr(0.2, 0.45), z + rr(-0.3, 0.3)], s: rr(0.4, 0.7), c: lc }); }
    for (let i = 0; i < (cfg.rocks || 0); i++) { const [x, z] = spot(-24, 3, 22, 4.6); const s = rr(0.25, 0.9); B.rock.push({ p: [x, s * 0.35, z], s: [s, s * rr(0.6, 0.9), s * rr(0.7, 1)], r: [rr(0, 3), rr(0, 3), 0], c: shade(colour(name === 'cave' ? '#6f6258' : '#9aa3ad'), rr(-0.15, 0.15)) }); }
    const bloomCols = ['#ff6b8b', '#ffd23f', '#ffffff', '#c77dff', '#ff9a3c', '#6ec6ff'];
    for (let i = 0; i < (cfg.flowers || 0) + (has(/flower|blossom|tulip|daisy|rose/) ? 70 : 0); i++) { const x = rr(-16, 16), z = rr(-14, 5.5); if (Math.abs(x) < 3.6 && z > -1.2 && z < 3.2) continue; const h = rr(0.16, 0.34); B.stem.push({ p: [x, h / 2, z], s: [0.014, h, 0.014], c: colour('#3f9a3f') }); B.bloom.push({ p: [x, h + 0.03, z], s: rr(0.055, 0.09), c: colour(bloomCols[Math.floor(R() * bloomCols.length)]) }); }
    for (let i = 0; i < (cfg.tufts || 0); i++) { const x = rr(-18, 18), z = rr(-18, 6); if (cfg.road && z < -2.2 && z > -7.2) continue; B.tuft.push({ p: [x, 0.08, z], s: [0.07, rr(0.14, 0.3), 0.07], c: shade(groundCol, rr(-0.22, -0.05)) }); }
    for (let i = 0; i < (cfg.mushrooms || 0) + (has(/mushroom/) ? 8 : 0); i++) { const [x, z] = spot(-8, 3, 9, 3.8); const s = rr(0.6, 1.3); B.stem.push({ p: [x, 0.11 * s, z], s: [0.05 * s, 0.22 * s, 0.05 * s], c: colour('#fff3df') }); B.bloom.push({ p: [x, 0.22 * s, z], s: [0.17 * s, 0.1 * s, 0.17 * s], c: colour('#e63946') }); }
    for (let i = 0; i < (cfg.cacti || 0); i++) { const [x, z] = spot(-26, 2, 24, 4.8); const h = rr(1, 2.4), c = shade(colour('#4fa55a'), rr(-0.1, 0.1)); B.trunk.push({ p: [x, h / 2, z], s: [0.22, h, 0.22], c }); B.leaf.push({ p: [x, h, z], s: 0.22, c }); B.trunk.push({ p: [x + 0.38, h * 0.55, z], s: [0.12, h * 0.4, 0.12], c }); B.leaf.push({ p: [x + 0.38, h * 0.75, z], s: 0.12, c }); }
    for (let i = 0; i < (cfg.shells || 0); i++) { const x = rr(-9, 9), z = rr(-5, 5); if (Math.abs(x) < 3.5 && z > -1 && z < 3) continue; B.bloom.push({ p: [x, 0.03, z], s: [0.09, 0.04, 0.07], c: colour(['#ffd9c0', '#ffffff', '#ffb3c8'][Math.floor(R() * 3)]) }); }
    for (let i = 0; i < (cfg.seaweed || 0); i++) { const [x, z] = spot(-18, 3, 16, 4.2); const n = 4 + Math.floor(R() * 4), sg = group({ to: g, p: [x, 0, z] }), c = shade(colour('#2fae6a'), rr(-0.15, 0.2)), parts = []; let parent = sg; for (let j = 0; j < n; j++) { const s = group({ to: parent, p: [0, j ? 0.42 : 0, 0] }); ball(c, [0.09, 0.26, 0.05], [0, 0.22, 0], { to: s, shadow: false }); parts.push(s); parent = s; } const ph = R() * 6; updates.push((t) => parts.forEach((s, j) => { s.rotation.z = 0.16 * Math.sin(t * 1.3 + ph + j * 0.6); })); }
    for (let i = 0; i < (cfg.corals || 0); i++) { const [x, z] = spot(-16, 3, 15, 4.4); const c = colour(['#ff7f9c', '#ff9a3c', '#c77dff', '#ffd23f'][Math.floor(R() * 4)]); for (let j = 0; j < 5; j++) B.leaf.push({ p: [x + rr(-0.4, 0.4), rr(0.15, 0.8), z + rr(-0.3, 0.3)], s: rr(0.18, 0.38), c }); }
    for (let i = 0; i < (cfg.crystals || 0); i++) { const [x, z] = spot(-12, 3, 12, 4.2); const c = ['#7df9ff', '#c77dff', '#ff8fc0'][Math.floor(R() * 3)]; mesh(G.gem, mat(c, { glow: 0.9, rough: 0.2 }), { to: g, s: [0.2, rr(0.4, 0.9), 0.2], p: [x, 0.3, z], r: [rr(-0.3, 0.3), R() * 3, rr(-0.3, 0.3)], shadow: false }); }
    if (cfg.cave) { for (let i = 0; i < 26; i++) { const a = Math.PI * (1.02 + 0.96 * (i / 25)), r = rr(11, 15); B.rock.push({ p: [Math.cos(a) * r, rr(1, 7), Math.sin(a) * r * 0.8 - 2], s: rr(3.5, 6), r: [R() * 3, R() * 3, 0], c: shade(colour('#6f6258'), rr(-0.2, 0.1)) }); } for (let i = 0; i < 14; i++) mesh(G.cone, mat('#6f6258', { flat: true }), { to: g, s: [rr(0.3, 0.7), rr(1.2, 3), rr(0.3, 0.7)], p: [rr(-10, 10), 9.5, rr(-9, 1)], r: [Math.PI, 0, 0], shadow: false }); mesh(G.plane, mat('#4a4038', { side: true }), { to: g, s: [60, 30, 1], p: [0, 10.5, -4], r: [Math.PI / 2, 0, 0], shadow: false }); }
    // buildings
    if (cfg.houses || has(/house|home|cottage|hut|cabin/)) { const n = cfg.houses || 1; for (let i = 0; i < n; i++) { const side = i % 2 ? 1 : -1, x = side * (6.2 + Math.floor(i / 2) * 5.6 + rr(-0.6, 0.6)), z = -5.5 - Math.floor(i / 2) * 3 + rr(-1, 1); house(g, x, cfg.submerged ? rr(-1.5, -0.9) : 0, z, rr(0.9, 1.25), R, -side * 0.35); } }
    if (cfg.barn) house(g, -8.5, 0, -8, 1.9, R, 0.3, '#c0392b');
    if (cfg.buildings) buildings(g, R, time === 'night');
    if (cfg.castle || has(/castle|palace/)) castle(g, 0, -26);
    if (cfg.planets) { ball('#e8a15a', 7, [-45, 38, -90], { to: g, shadow: false, m: { rough: 0.9 } }); const ring = mesh(G.ring, mat('#f1d3a2'), { to: g, s: [12, 12, 2], p: [-45, 38, -90], r: [1.25, 0.3, 0], shadow: false }); ring.castShadow = false; ball('#c77dff', 3, [55, 30, -95], { to: g, shadow: false }); }
    if (cfg.fences || has(/fence/)) for (let i = -16; i <= 16; i++) { if (Math.abs(i) < 6) continue; B.box.push({ p: [i * 0.9, 0.35, -3.2], s: [0.1, 0.7, 0.1], c: colour('#f2e6d0') }); B.box.push({ p: [i * 0.9 + 0.45, 0.45, -3.2], s: [0.9, 0.08, 0.05], c: colour('#f2e6d0') }); }
    for (let i = 0; i < (cfg.lamps || 0); i++) { const x = (i - (cfg.lamps - 1) / 2) * 6.5, z = name === 'city' ? -2.4 : -3.6; if (Math.abs(x) < 2) continue; B.trunk.push({ p: [x, 1.5, z], s: [0.05, 3, 0.05], c: colour('#4b525c') }); ball('#fff1b0', 0.2, [x, 3.05, z], { to: g, m: { glow: time === 'night' ? 1.6 : 0.3 }, shadow: false }); }
    for (let i = 0; i < (cfg.benches || 0) + (has(/bench/) ? 1 : 0); i++) { const x = i % 2 ? 5.2 : -5.2, z = -2.4; B.box.push({ p: [x, 0.42, z], s: [1.6, 0.08, 0.5], c: colour('#a8733f') }); B.box.push({ p: [x, 0.78, z - 0.24], s: [1.6, 0.5, 0.07], c: colour('#a8733f') }); for (const s of [-0.7, 0.7]) B.box.push({ p: [x + s, 0.2, z], s: [0.08, 0.42, 0.45], c: colour('#4b525c') }); }
    for (let i = 0; i < (cfg.hay || 0); i++) { const [x, z] = spot(-12, 0, 13, 5.2); mesh(G.cyl, mat('#f0cf62', { rough: 0.95 }), { to: g, s: [0.6, 0.8, 0.6], p: [x, 0.6, z], r: [Math.PI / 2, 0, rr(0, 3)] }); }
    if (cfg.veg) for (let r = 0; r < 3; r++) for (let i = 0; i < 9; i++) { const x = -9.5 + i * 0.55, z = -3.6 - r * 0.8; B.leaf.push({ p: [x, 0.12, z], s: [0.17, 0.13, 0.17], c: colour(r === 1 ? '#ff8c2b' : '#4fb24f') }); }
    for (let i = 0; i < (cfg.debris || 0); i++) { const x = rr(-14, 14), z = rr(-14, 3); if (Math.hypot(x, z) < 5.6) continue; const b = mesh(G.box, mat(['#a8733f', '#c9a36b', '#d9534f', '#f2e6d0'][i % 4]), { to: g, s: [rr(0.5, 1.1), 0.22, rr(0.4, 0.7)], p: [x, -0.2, z], r: [0, R() * 3, 0], shadow: false }); const ph = R() * 6; updates.push((t) => { b.position.y = -0.2 + 0.06 * Math.sin(t * 1.4 + ph); b.rotation.z = 0.08 * Math.sin(t * 1.1 + ph); b.position.x = x + 0.25 * Math.sin(t * 0.3 + ph); }); }

    instanced(g, G.cylLo, WHITE(), B.trunk); instanced(g, G.sphereLo, WHITE(), B.leaf); instanced(g, G.cone, WHITE(), B.cone);
    const rk = lit({ color: '#ffffff', roughness: 0.9, flatShading: true });
    instanced(g, G.rock, rk, B.rock); instanced(g, G.cylLo, WHITE(), B.stem, false); instanced(g, G.sphereLo, WHITE(), B.bloom, false);
    instanced(g, G.cone4, WHITE(), B.tuft, false); instanced(g, G.box, WHITE(), B.box);
    scenery(g, env, updates, has, R, name, cfg);
  }

  // ---------------------------------------------------------------- sky life and weather
  if (!cfg.indoor) {
    const nClouds = (cfg.clouds || 0) + (rainy || /cloud|overcast/.test(weather) ? 9 : 0);
    const cloudCol = rainy ? '#c5cfda' : time === 'sunset' ? '#ffd9c7' : time === 'night' ? '#52609a' : '#ffffff';
    for (let i = 0; i < nClouds; i++) {
      const c = group({ to: g }), x0 = rr(-70, 70), y = rr(15, 30), z = rr(-85, -32), k = rr(1.6, 3.4), sp = rr(0.25, 0.7);
      const m = new THREE.MeshBasicMaterial({ color: cloudCol, fog: false, transparent: true, opacity: 0.93 });
      for (let j = 0; j < 5; j++) { const b = new THREE.Mesh(G.sphereLo, m); b.scale.set(rr(1.6, 2.6) * k, rr(0.9, 1.3) * k, rr(1.2, 1.8) * k); b.position.set((j - 2) * 1.5 * k, rr(-0.3, 0.5) * k, rr(-0.5, 0.5)); c.add(b); }
      far(c);
      updates.push((t) => { c.position.set(((x0 + t * sp + 90) % 180) - 90, y, z); });
    }
    if (has(/butterfl/) || ['meadow', 'garden', 'forest', 'park'].includes(name)) {
      const n = has(/butterfl/) ? 9 : 4;
      for (let i = 0; i < n; i++) {
        const b = group({ to: g }), c = ['#ff8fc0', '#ffd23f', '#7cc4ff', '#c77dff', '#ff9a3c'][i % 5], wings = [];
        for (const s of [-1, 1]) { const w = group({ to: b }); ball(c, [0.11, 0.012, 0.085], [s * 0.1, 0, 0], { to: w, shadow: false }); wings.push([w, s]); }
        ball('#3a2a1c', [0.015, 0.015, 0.07], [0, 0, 0], { to: b, shadow: false });
        const ph = R() * 9, cx = rr(-5, 5), cz = rr(-4, 1.5), ry = rr(0.9, 2.2);
        updates.push((t) => { const a = t * 0.5 + ph; b.position.set(cx + Math.sin(a) * 2.4 + Math.sin(a * 2.7) * 0.5, ry + Math.sin(a * 3.1) * 0.35, cz + Math.cos(a * 1.3) * 1.6); b.rotation.y = Math.cos(a) * 1.2; wings.forEach(([w, s]) => { w.rotation.z = s * (0.25 + 0.75 * Math.abs(Math.sin(t * 14 + ph))); }); });
      }
    }
    if ((has(/bird|seagull|flock/) || ['beach', 'island', 'mountain', 'meadow', 'village'].includes(name)) && time !== 'night' && name !== 'underwater') {
      for (let i = 0; i < 5; i++) {
        const b = group({ to: g }), wings = [], m = new THREE.MeshBasicMaterial({ color: '#44506a', fog: false });
        for (const s of [-1, 1]) { const w = group({ to: b }); const p = new THREE.Mesh(G.box, m); p.scale.set(0.9, 0.05, 0.22); p.position.x = s * 0.45; w.add(p); wings.push([w, s]); }
        const ph = R() * 9, y = rr(11, 19), z = rr(-55, -28), sp = rr(1.2, 2.2);
        updates.push((t) => { b.position.set(((t * sp + ph * 20 + 60) % 120) - 60, y + Math.sin(t + ph) * 0.6, z); wings.forEach(([w, s]) => { w.rotation.z = s * 0.5 * Math.sin(t * 6 + ph); }); });
      }
    }
    if (name === 'underwater' || has(/bubble/)) {
      const n = cfg.bubbles || 40, list = [], im = new THREE.InstancedMesh(G.sphereLo, mat('#dff6ff', { alpha: 0.55, rough: 0.1 }), n), m = new THREE.Matrix4();
      for (let i = 0; i < n; i++) list.push([rr(-12, 12), rr(-10, 3), R() * 12, rr(0.5, 1.2), rr(0.04, 0.11)]);
      im.frustumCulled = false; g.add(im);
      updates.push((t) => { list.forEach(([x, z, ph, sp, s], i) => { const y = (t * sp + ph) % 9; m.makeScale(s, s, s).setPosition(x + 0.2 * Math.sin(t * 2 + ph), y, z); im.setMatrixAt(i, m); }); im.instanceMatrix.needsUpdate = true; });
      for (let i = 0; i < 9; i++) { const f = group({ to: g }), c = ['#ff9a3c', '#ffd23f', '#ff7f9c', '#7cc4ff'][i % 4]; ball(c, [0.3, 0.2, 0.09], [0, 0, 0], { to: f, shadow: false }); mesh(G.cone, mat(c), { to: f, s: [0.16, 0.24, 0.04], p: [-0.36, 0, 0], r: [0, 0, -Math.PI / 2], shadow: false }); const ph = R() * 30, y = rr(1.5, 6), z = rr(-16, -5), sp = rr(0.6, 1.4) * (i % 2 ? 1 : -1); updates.push((t) => { f.position.set((((t * sp + ph) % 44) + 44) % 44 - 22, y + 0.2 * Math.sin(t * 2 + ph), z); f.rotation.y = sp > 0 ? 0 : Math.PI; }); }
    }
    if (rainy) {
      const n = stormy ? 1100 : 800, list = [], im = new THREE.InstancedMesh(G.box, new THREE.MeshBasicMaterial({ color: '#dcecff', transparent: true, opacity: 0.55 }), n), m = new THREE.Matrix4();
      for (let i = 0; i < n; i++) list.push([rr(-16, 16), rr(-18, 10), R() * 14, rr(13, 19)]);
      im.frustumCulled = false; g.add(im);
      updates.push((t) => { list.forEach(([x, z, ph, sp], i) => { const y = 14 - ((t * sp + ph) % 14); m.makeScale(0.014, 0.42, 0.014).setPosition(x + y * 0.06, y, z); im.setMatrixAt(i, m); }); im.instanceMatrix.needsUpdate = true; });
    }
    if (cfg.snowfall || /snow/.test(weather)) {
      const n = 500, list = [], im = new THREE.InstancedMesh(G.sphereLo, new THREE.MeshBasicMaterial({ color: '#ffffff' }), n), m = new THREE.Matrix4();
      for (let i = 0; i < n; i++) list.push([rr(-16, 16), rr(-18, 10), R() * 12, rr(0.8, 1.6), rr(0.025, 0.05)]);
      im.frustumCulled = false; g.add(im);
      updates.push((t) => { list.forEach(([x, z, ph, sp, s], i) => { const y = 12 - ((t * sp + ph) % 12); m.makeScale(s, s, s).setPosition(x + 0.4 * Math.sin(t * 0.9 + ph), y, z); im.setMatrixAt(i, m); }); im.instanceMatrix.needsUpdate = true; });
    }
    env.flash = stormy ? (t) => { const k = Math.floor(t / 3.7), at = k * 3.7 + 1 + hash(k + 3) * 2.2, d = t - at; return d > 0 && d < 0.3 ? (d < 0.08 || (d > 0.14 && d < 0.2) ? 1 : 0.25) : 0; } : null;
    // the rainbow is always built; the show decides when it can be seen
    const rb = group({ to: g, p: [0, -1.5, -42] }), rmats = [];
    ['#ff3b30', '#ff9500', '#ffd60a', '#34c759', '#32ade6', '#5856d6', '#af52de'].forEach((c, i) => { const m = new THREE.MeshBasicMaterial({ color: c, transparent: true, opacity: 0, fog: false, depthWrite: false }); const a = new THREE.Mesh(new THREE.TorusGeometry(15 - i * 0.82, 0.43, 6, 56, Math.PI), m); rb.add(a); rmats.push(m); });
    env.rainbow = (alpha) => { rb.visible = alpha > 0.005; rmats.forEach((m) => { m.opacity = alpha * 0.88; }); rb.scale.setScalar(0.92 + 0.08 * alpha); };
  }
  env.update = (t, st) => { for (const u of updates) u(t, st); if (env.rainbow) env.rainbow(st.rainbow || 0); };
  env.groundY = groundY;
  return env;
}

function water(g, env, updates, level, shoreZ, col) {
  const geo = new THREE.PlaneGeometry(240, shoreZ === null ? 240 : 150, 60, shoreZ === null ? 60 : 38);
  geo.rotateX(-Math.PI / 2);
  const w = new THREE.Mesh(geo, lit({ color: col, roughness: 0.18, metalness: 0.05, transparent: true, opacity: 0.9, flatShading: true }));
  w.position.set(0, level, shoreZ === null ? 0 : shoreZ - 75); w.receiveShadow = true; g.add(w);
  const pos = geo.attributes.position, base = Float32Array.from(pos.array);
  updates.push((t) => { for (let i = 0; i < pos.count; i++) { const x = base[i * 3], z = base[i * 3 + 2]; pos.setY(i, 0.09 * Math.sin(x * 0.45 + t * 1.3) + 0.07 * Math.sin(z * 0.6 + t * 1.7 + x * 0.2)); } pos.needsUpdate = true; geo.computeVertexNormals(); });
  env.water = level;
}

function house(g, x, y, z, k, R, yaw, wallCol) {
  const h = group({ to: g, p: [x, y, z], r: [0, yaw, 0], s: k });
  const walls = ['#ffe9c7', '#ffd6d6', '#d9ecff', '#fff3b0', '#e3f6d5'], roofs = ['#d9534f', '#b5651d', '#5b7db1', '#8e5ea2'];
  mesh(G.box, mat(wallCol || walls[Math.floor(R() * walls.length)]), { to: h, s: [3, 2.2, 2.6], p: [0, 1.1, 0] });
  mesh(G.cone4, mat(wallCol ? '#7a2a22' : roofs[Math.floor(R() * roofs.length)]), { to: h, s: [2.6, 1.5, 2.3], p: [0, 2.95, 0], r: [0, Math.PI / 4, 0] });
  mesh(G.box, mat('#8a5a34'), { to: h, s: [0.6, 1.2, 0.06], p: [0, 0.6, 1.31], shadow: false });
  for (const s of [-1, 1]) { mesh(G.box, mat('#9fd8ff', { glow: 0.25, rough: 0.2 }), { to: h, s: [0.55, 0.55, 0.06], p: [s * 0.95, 1.35, 1.31], shadow: false }); mesh(G.box, mat('#ffffff'), { to: h, s: [0.62, 0.06, 0.08], p: [s * 0.95, 1.35, 1.32], shadow: false }); }
  mesh(G.box, mat('#b5651d'), { to: h, s: [0.35, 0.9, 0.35], p: [0.8, 3.1, -0.3] });
}

function buildings(g, R, night) {
  const tex = (key, lit) => canvasTexture(`win|${key}|${lit}`, 128, 256, (c, w, h) => { c.fillStyle = '#ffffff'; c.fillRect(0, 0, w, h); for (let y = 0; y < 10; y++) for (let x = 0; x < 4; x++) { c.fillStyle = Math.random() < (lit ? 0.6 : 0.15) ? '#ffe9a6' : (lit ? '#2d3a55' : '#7fb6e6'); c.fillRect(10 + x * 29, 10 + y * 24, 20, 15); } });
  const cols = ['#d7dee8', '#f1d9c0', '#c9d6f0', '#e8e2d0', '#bfd5cf', '#f0c9c9'];
  for (let i = 0; i < 16; i++) {
    const w = 3 + R() * 2.5, h = 6 + R() * 13, x = -44 + i * 5.8 + R() * 1.5, z = -11 - R() * 6;
    const m = lit({ color: cols[i % cols.length], map: tex(i % 3, night), roughness: 0.8 });
    if (night) { m.emissive = new THREE.Color('#ffd98a'); m.emissiveMap = m.map; m.emissiveIntensity = 0.35; }
    const b = new THREE.Mesh(G.box, m); b.scale.set(w, h, w); b.position.set(x, h / 2, z); b.castShadow = true; b.receiveShadow = true; outline(b); g.add(b);
  }
}

function castle(g, x, z) {
  const c = group({ to: g, p: [x, 0, z] }), stone = mat('#d9dde6'), roof = mat('#7a5cc7');
  mesh(G.box, stone, { to: c, s: [16, 6, 4], p: [0, 3, 0] });
  for (const tx of [-8, 0, 8]) { const h = tx === 0 ? 12 : 9; mesh(G.cyl, stone, { to: c, s: [1.8, h, 1.8], p: [tx, h / 2, 0.5] }); mesh(G.cone, roof, { to: c, s: [2.3, 3.4, 2.3], p: [tx, h + 1.7, 0.5] }); }
  mesh(G.box, mat('#6b4a2b'), { to: c, s: [2.2, 3.2, 0.2], p: [0, 1.6, 2.05], shadow: false });
  for (let i = -7; i <= 7; i += 2) mesh(G.box, stone, { to: c, s: [0.9, 0.8, 0.6], p: [i, 6.4, 1.8] });
}

// vehicles and other large props a scene can ask for
function scenery(g, env, updates, has, R, name, cfg) {
  const waterY = env.water;
  if (has(/boat|ship|raft|canoe|sail/) || name === 'flood') {
    const b = group({ to: g }), onWater = waterY !== null && waterY !== undefined, x = cfg.islandR ? cfg.islandR + 2.3 : 5.6, z = cfg.islandR ? -1.5 : (cfg.sea !== undefined ? cfg.sea - 3 : -3);
    mesh(G.box, mat(name === 'flood' ? '#ff7a1a' : '#d9534f'), { to: b, s: [2.6, 0.55, 1.1], p: [0, 0.2, 0] });
    mesh(G.cone4, mat(name === 'flood' ? '#ff7a1a' : '#d9534f'), { to: b, s: [0.78, 0.9, 0.5], p: [1.72, 0.2, 0], r: [0, Math.PI / 4, -Math.PI / 2] });
    mesh(G.box, mat('#ffffff'), { to: b, s: [1, 0.6, 0.8], p: [-0.4, 0.75, 0] });
    mesh(G.box, mat('#9fd8ff', { rough: 0.2 }), { to: b, s: [0.7, 0.3, 0.82], p: [-0.3, 0.8, 0], shadow: false });
    if (name !== 'flood') { mesh(G.cylLo, mat('#8a5a34'), { to: b, s: [0.04, 2.2, 0.04], p: [0.4, 1.5, 0] }); mesh(G.cone4, mat('#ffffff', { side: true }), { to: b, s: [0.9, 1.7, 0.03], p: [0.85, 1.6, 0], r: [0, 0, 0] }); }
    const y0 = onWater ? waterY : 0.3;
    updates.push((t) => { b.position.set(x + 0.2 * Math.sin(t * 0.4), y0 + 0.07 * Math.sin(t * 1.5), z); b.rotation.set(0.04 * Math.sin(t * 1.2), -0.5, 0.05 * Math.sin(t * 1.5)); });
  }
  if (has(/helicopter|chopper/)) {
    const h = group({ to: g }), col = name === 'flood' ? '#e63946' : '#ffb020';
    ball(col, [1.3, 0.75, 0.8], [0, 0, 0], { to: h }); ball('#9fd8ff', [0.7, 0.5, 0.7], [0.75, 0.1, 0], { to: h, m: { rough: 0.15 }, shadow: false });
    mesh(G.cylLo, mat(col), { to: h, s: [0.14, 2.2, 0.14], p: [-1.9, 0.15, 0], r: [0, 0, Math.PI / 2] }); mesh(G.box, mat(col), { to: h, s: [0.5, 0.7, 0.06], p: [-2.9, 0.45, 0] });
    for (const s of [-1, 1]) mesh(G.cylLo, mat('#3b4452'), { to: h, s: [0.05, 2, 0.05], p: [0, -0.85, s * 0.55], r: [0, 0, Math.PI / 2] });
    const rotor = group({ to: h, p: [0, 0.85, 0] }); for (const a of [0, Math.PI / 2]) mesh(G.box, mat('#3b4452'), { to: rotor, s: [4.6, 0.04, 0.2], r: [0, a, 0] });
    const tailR = group({ to: h, p: [-2.9, 0.45, 0.1] }); mesh(G.box, mat('#3b4452'), { to: tailR, s: [0.9, 0.12, 0.03] });
    updates.push((t) => { h.position.set(-5.2 + 1.2 * Math.sin(t * 0.35), 4.3 + 0.3 * Math.sin(t * 0.9), -11 + 0.8 * Math.cos(t * 0.3)); h.rotation.set(0, 0.5, 0.06 * Math.sin(t * 0.8)); rotor.rotation.y = t * 26; tailR.rotation.z = t * 30; });
  }
  if (has(/plane|airplane|aeroplane|jet/)) {
    const p = group({ to: g }); ball('#ffffff', [2.4, 0.5, 0.5], [0, 0, 0], { to: p }); mesh(G.box, mat('#e63946'), { to: p, s: [0.9, 0.08, 4.4], p: [0.2, 0, 0] }); mesh(G.box, mat('#e63946'), { to: p, s: [0.5, 0.9, 0.08], p: [-2, 0.45, 0] }); mesh(G.box, mat('#e63946'), { to: p, s: [0.4, 0.06, 1.6], p: [-2, 0.1, 0] });
    updates.push((t) => { p.position.set(((t * 5 + 40) % 120) - 60, 17 + Math.sin(t * 0.5), -40); p.rotation.z = 0.05; });
  }
  if (has(/rocket|spaceship|spacecraft|shuttle/) || name === 'space') {
    const r = group({ to: g, p: [name === 'space' ? 6.2 : 7, 0, -3.5] });
    mesh(G.cyl, mat('#f4f6fb', { rough: 0.3 }), { to: r, s: [0.7, 3, 0.7], p: [0, 2.3, 0] }); mesh(G.cone, mat('#e63946'), { to: r, s: [0.72, 1.3, 0.72], p: [0, 4.45, 0] });
    ball('#7cc4ff', 0.3, [0, 2.9, 0.6], { to: r, m: { rough: 0.15 } });
    for (let i = 0; i < 3; i++) { const a = (i / 3) * 6.28 + 0.5; mesh(G.cone4, mat('#e63946'), { to: r, s: [0.5, 1.3, 0.12], p: [Math.sin(a) * 0.8, 1.2, Math.cos(a) * 0.8], r: [0, a, 0] }); }
  }
  const car = (kind, x, z, col, dir) => {
    const c = group({ to: g, p: [x, 0, z], r: [0, dir > 0 ? 0 : Math.PI, 0] }), L = kind === 'bus' ? 4.4 : kind === 'truck' ? 3.8 : 2.4;
    mesh(G.box, mat(col), { to: c, s: [L, kind === 'bus' ? 1.5 : 0.7, 1.3], p: [0, kind === 'bus' ? 1.1 : 0.65, 0] });
    if (kind === 'car') mesh(G.box, mat(shade(colour(col), 0.2)), { to: c, s: [1.3, 0.6, 1.2], p: [-0.1, 1.25, 0] });
    if (kind === 'truck') { mesh(G.box, mat(col), { to: c, s: [1.1, 1.1, 1.3], p: [1.3, 1.3, 0] }); mesh(G.box, mat('#f4f6fb'), { to: c, s: [2.4, 0.16, 0.5], p: [-0.6, 1.2, 0], r: [0, 0, 0.12] }); }
    mesh(G.box, mat('#9fd8ff', { rough: 0.15 }), { to: c, s: [kind === 'bus' ? L * 0.9 : 0.9, 0.45, 1.32], p: [kind === 'truck' ? 1.35 : 0, kind === 'bus' ? 1.4 : kind === 'truck' ? 1.45 : 1.25, 0], shadow: false });
    for (const wx of [-L * 0.32, L * 0.32]) for (const s of [-1, 1]) mesh(G.cyl, mat('#26282e'), { to: c, s: [0.32, 0.2, 0.32], p: [wx, 0.32, s * 0.62], r: [Math.PI / 2, 0, 0] });
    return c;
  };
  if (has(/fire ?truck|fire engine|truck|lorry|ambulance/)) car('truck', -6.4, -4, has(/ambulance/) ? '#ffffff' : '#e63946', 1);
  if (has(/\bbus\b|school bus/)) car('bus', 6.6, -4.4, '#ffc21a', -1);
  if (has(/\bcar\b|cars|taxi|traffic/) || name === 'city') { const c = car('car', 0, -5.6, name === 'city' ? '#3b82f6' : '#e63946', 1); updates.push((t) => { c.position.x = ((t * 3.2 + 30) % 80) - 40; }); if (name === 'city') { const d = car('car', 0, -3.8, '#ffc21a', -1); updates.push((t) => { d.position.x = 40 - ((t * 2.6 + 55) % 80); }); } }
  if (has(/campfire|bonfire|\bfire\b/)) {
    const f = group({ to: g, p: [3.6, 0, -1.9] }); for (let i = 0; i < 4; i++) mesh(G.cylLo, mat('#6b4a2b'), { to: f, s: [0.07, 0.8, 0.07], p: [0, 0.08, 0], r: [Math.PI / 2, 0, i * 0.8] });
    const fl = [0.36, 0.26, 0.16].map((s, i) => mesh(G.cone, mat(['#ff7a1a', '#ffb020', '#fff1a6'][i], { glow: 1.4 }), { to: f, s: [s, s * 2.4, s], p: [0, 0.2 + s * 1.2, 0], shadow: false }));
    updates.push((t) => fl.forEach((m, i) => { const k = 1 + 0.16 * Math.sin(t * (11 + i * 3) + i); m.scale.y = [0.36, 0.26, 0.16][i] * 2.4 * k; m.position.x = 0.03 * Math.sin(t * 9 + i * 2); }));
  }
  if (has(/tent|camp/)) { mesh(G.cone4, mat('#ff8c2b'), { to: g, s: [2, 2, 1.8], p: [-5.6, 1, -3], r: [0, Math.PI / 4, 0] }); mesh(G.cone4, mat('#3a2a1c'), { to: g, s: [0.7, 1.2, 0.4], p: [-5.2, 0.6, -1.95], r: [0, Math.PI / 4, 0], shadow: false }); }
  if (has(/volcano|lava/)) { mesh(G.cone, mat('#6b5347', { flat: true }), { to: g, s: [20, 22, 20], p: [-18, 10, -62], shadow: false }); ball('#ff5a1f', [5, 1.2, 5], [-18, 20.6, -62], { to: g, m: { glow: 1.5 }, shadow: false }); for (let i = 0; i < 5; i++) { const s = ball('#8f8f96', 2.2 + i * 0.6, [0, 0, 0], { to: g, m: { alpha: 0.7 }, shadow: false }); updates.push((t) => { const u = ((t * 0.18 + i * 0.2) % 1); s.position.set(-18 + u * 6, 23 + u * 22, -62); s.scale.setScalar((2 + i * 0.5) * (0.6 + u)); }); } }
  if (has(/snowman/)) { const s = group({ to: g, p: [-5, 0, -2.6] }); ball('#ffffff', 0.6, [0, 0.55, 0], { to: s }); ball('#ffffff', 0.42, [0, 1.35, 0], { to: s }); ball('#ffffff', 0.3, [0, 1.95, 0], { to: s }); mesh(G.cone, mat('#ff8c2b'), { to: s, s: [0.06, 0.3, 0.06], p: [0, 1.95, 0.38], r: [Math.PI / 2, 0, 0] }); for (const x of [-0.1, 0.1]) ball('#26282e', 0.035, [x, 2.05, 0.27], { to: s }); }
  if (has(/gift|present|christmas/)) for (let i = 0; i < 4; i++) { const c = ['#e63946', '#3b82f6', '#5cc24a', '#ffd23f'][i], s = 0.35 + R() * 0.25, x = 4.2 + i * 0.7, z = -2.4 - (i % 2) * 0.5; mesh(G.box, mat(c), { to: g, s, p: [x, s / 2, z] }); mesh(G.box, mat('#ffffff'), { to: g, s: [s * 1.02, s * 1.02, s * 0.16], p: [x, s / 2, z] }); }
  if (has(/christmas tree|xmas/)) { for (let j = 0; j < 4; j++) mesh(G.cone, mat('#2f8a4a'), { to: g, s: [1.5 - j * 0.3, 1.4, 1.5 - j * 0.3], p: [-5.2, 1 + j * 0.8, -2.8] }); ball('#ffd23f', 0.2, [-5.2, 4.3, -2.8], { to: g, m: { glow: 1.2 } }); }
  if (has(/chest|treasure/)) { mesh(G.box, mat('#8a5a34'), { to: g, s: [0.9, 0.5, 0.6], p: [4.4, 0.25, -1.6] }); mesh(G.cyl, mat('#a8733f'), { to: g, s: [0.3, 0.9, 0.3], p: [4.4, 0.5, -1.6], r: [0, 0, Math.PI / 2] }); ball('#ffd23f', 0.07, [4.4, 0.42, -1.28], { to: g, m: { glow: 0.8 } }); }
  if (has(/balloon/)) for (let i = 0; i < 7; i++) { const c = ['#e63946', '#ffd23f', '#3b82f6', '#5cc24a', '#c77dff', '#ff8c2b', '#ff8fc0'][i], b = group({ to: g }); ball(c, [0.3, 0.38, 0.3], [0, 0, 0], { to: b, m: { rough: 0.25 }, shadow: false }); mesh(G.cylLo, mat('#ffffff'), { to: b, s: [0.006, 0.9, 0.006], p: [0, -0.82, 0], shadow: false }); const x = -7 + i * 2.3 + R(), z = -4 - R() * 4, ph = R() * 8; updates.push((t) => { b.position.set(x + 0.3 * Math.sin(t * 0.7 + ph), 2.4 + ((t * 0.25 + ph) % 6), z); }); }
  if (has(/kite/)) { const k = group({ to: g }); mesh(G.gem, mat('#e63946'), { to: k, s: [0.6, 0.85, 0.04], shadow: false }); updates.push((t) => { k.position.set(-6 + Math.sin(t * 0.6) * 1.5, 8 + Math.sin(t * 0.9) * 0.6, -9); k.rotation.z = 0.3 * Math.sin(t * 0.8); }); }
  if (has(/table|picnic/)) { mesh(G.cyl, mat('#c9955a'), { to: g, s: [0.9, 0.08, 0.9], p: [-4.6, 0.75, -1.8] }); mesh(G.cylLo, mat('#8a5a34'), { to: g, s: [0.1, 0.75, 0.1], p: [-4.6, 0.37, -1.8] }); }
}

function indoor(kind, g, R, env, updates, has) {
  const palette = { room: ['#ffe2b8', '#d9a86c'], bedroom: ['#d9e8ff', '#c9a37a'], kitchen: ['#fff3d6', '#e6d2b0'], classroom: ['#e8f3da', '#d2b48c'], shop: ['#ffe9d6', '#cfcfd6'], hospital: ['#e6f6fb', '#dfe6ea'], lab: ['#e3ecf5', '#c9d1d9'], office: ['#ebe6f5', '#c2a77f'] }[kind] || ['#ffe2b8', '#d9a86c'];
  const wall = mat(palette[0], { rough: 0.95 }), floor = mat(palette[1], { rough: 0.8 });
  const f = new THREE.Mesh(G.plane, floor); f.rotation.x = -Math.PI / 2; f.scale.set(34, 30, 1); f.position.set(0, 0, 3); f.receiveShadow = true; g.add(f);
  mesh(G.box, wall, { to: g, s: [34, 12, 0.3], p: [0, 6, -4.6] });
  for (const s of [-1, 1]) mesh(G.box, mat(shade(colour(palette[0]), -0.07), { rough: 0.95 }), { to: g, s: [0.3, 12, 30], p: [s * 12, 6, 3] });
  mesh(G.box, mat(shade(colour(palette[0]), -0.25)), { to: g, s: [34, 0.25, 0.12], p: [0, 0.12, -4.42], shadow: false });
  // window with daylight
  const wx = kind === 'classroom' ? 7.5 : 4.2;
  mesh(G.box, mat('#ffffff'), { to: g, s: [3.2, 2.6, 0.14], p: [wx, 3.3, -4.42], shadow: false });
  mesh(G.box, mat('#8fd0ff', { glow: 0.7, rough: 0.2 }), { to: g, s: [2.9, 2.3, 0.16], p: [wx, 3.3, -4.41], shadow: false });
  mesh(G.box, mat('#ffffff'), { to: g, s: [0.1, 2.3, 0.18], p: [wx, 3.3, -4.4], shadow: false }); mesh(G.box, mat('#ffffff'), { to: g, s: [2.9, 0.1, 0.18], p: [wx, 3.3, -4.4], shadow: false });
  ball('#ffffff', [0.7, 0.3, 0.05], [wx - 0.5, 3.7, -4.33], { to: g, m: { basic: true }, shadow: false });
  const box = (c, s, p, o = {}) => mesh(G.box, mat(c, o.m), { to: g, s, p, ...o });
  const rug = (c) => { const r = new THREE.Mesh(G.disc, mat(c, { rough: 1 })); r.rotation.x = -Math.PI / 2; r.scale.set(4.6, 2.4, 1); r.position.set(0, 0.012, 0.8); r.receiveShadow = true; g.add(r); };
  const shelf = (x) => { box('#a8733f', [2.2, 3.6, 0.6], [x, 1.8, -4.05]); for (let r = 0; r < 3; r++) for (let i = 0; i < 7; i++) box(['#e63946', '#3b82f6', '#5cc24a', '#ffd23f', '#9b5de5'][(i + r) % 5], [0.2, 0.7, 0.4], [x - 0.8 + i * 0.27, 0.85 + r * 1.1, -3.85], { shadow: false }); };
  const frame = (x, c) => { box('#8a5a34', [1.5, 1.2, 0.08], [x, 3.6, -4.4], { shadow: false }); box(c, [1.3, 1.0, 0.1], [x, 3.6, -4.39], { shadow: false }); };
  const lamp = (x) => { mesh(G.cylLo, mat('#4b525c'), { to: g, s: [0.05, 2.6, 0.05], p: [x, 1.3, -3.6] }); mesh(G.cone, mat('#ffe9a6', { glow: 0.6 }), { to: g, s: [0.5, 0.6, 0.5], p: [x, 2.8, -3.6] }); };
  if (kind === 'room' || kind === 'office' || kind === 'shop') {
    rug(kind === 'room' ? '#e86a6a' : '#6a8fe8');
    box('#5b8bd9', [3.4, 0.7, 1.2], [-4.2, 0.55, -3.6]); box('#4a79c4', [3.4, 1.1, 0.35], [-4.2, 1.1, -4.1]); for (const s of [-1, 1]) box('#4a79c4', [0.35, 0.95, 1.2], [-4.2 + s * 1.7, 0.75, -3.6]);
    frame(-4.2, '#bfe6c8'); shelf(8.3); lamp(-7.3);
    mesh(G.cyl, mat('#c9955a'), { to: g, s: [0.7, 0.08, 0.7], p: [-8.6, 0.7, -2.4] }); mesh(G.cylLo, mat('#8a5a34'), { to: g, s: [0.08, 0.7, 0.08], p: [-8.6, 0.35, -2.4] });
    mesh(G.cylLo, mat('#b5651d'), { to: g, s: [0.3, 0.5, 0.3], p: [10.4, 0.25, -3.4] }); for (let j = 0; j < 3; j++) ball('#3fa74a', 0.5, [10.4 + (j - 1) * 0.3, 1 + j * 0.3, -3.4], { to: g });
  } else if (kind === 'bedroom') {
    rug('#c9a6ff');
    box('#f2f2f2', [2.4, 0.5, 4.2], [-5.2, 0.55, -2.3]); box('#8a5a34', [2.6, 0.3, 4.4], [-5.2, 0.2, -2.3]); box('#8a5a34', [2.6, 1.6, 0.2], [-5.2, 0.9, -4.4]); box('#ff9ecb', [2.4, 0.2, 2.8], [-5.2, 0.85, -1.6]); ball('#ffffff', [0.7, 0.18, 0.4], [-5.2, 0.95, -3.8], { to: g });
    frame(-1.2, '#ffe0a6'); shelf(8.3); lamp(-8);
    for (let i = 0; i < 3; i++) box(['#e63946', '#3b82f6', '#ffd23f'][i], 0.35, [9.8 + (i % 2) * 0.4, 0.18 + i * 0.36, -2.2]);
  } else if (kind === 'kitchen') {
    box('#f4f6fb', [9, 1.0, 1.1], [-5.5, 0.5, -3.9]); box('#c9955a', [9.1, 0.1, 1.2], [-5.5, 1.05, -3.9]); box('#e8eef5', [1.6, 3.6, 1.3], [9.2, 1.8, -3.8]); box('#c9d1d9', [0.08, 1.2, 0.08], [8.55, 2.2, -3.12]);
    for (let i = 0; i < 4; i++) box('#ffe9c7', [2, 1.3, 0.5], [-8.6 + i * 2.2, 4.4, -4.25]);
    ball('#e63946', 0.14, [-6, 1.25, -3.8], { to: g }); ball('#ffd23f', [0.12, 0.12, 0.3], [-5.4, 1.2, -3.8], { to: g }); mesh(G.cyl, mat('#9aa3ad', { rough: 0.3 }), { to: g, s: [0.3, 0.3, 0.3], p: [-3.6, 1.25, -3.8] });
  } else if (kind === 'classroom') {
    box('#6b4a2b', [7.4, 3.1, 0.12], [-1.5, 3.4, -4.42], { shadow: false }); box('#2f6b4f', [7, 2.7, 0.14], [-1.5, 3.4, -4.4], { shadow: false });
    for (const s of [-1, 1]) { box('#c9955a', [1.6, 0.1, 0.9], [s * 6.2, 0.9, -2.2]); for (const lx of [-0.7, 0.7]) box('#4b525c', [0.07, 0.9, 0.07], [s * 6.2 + lx, 0.45, -2.2]); box('#e63946', [0.4, 0.06, 0.3], [s * 6.2, 0.98, -2.2], { shadow: false }); }
    ball('#3b82f6', 0.36, [-9.3, 1.75, -3.3], { to: g }); mesh(G.cylLo, mat('#8a5a34'), { to: g, s: [0.05, 1.4, 0.05], p: [-9.3, 0.7, -3.3] }); mesh(G.cyl, mat('#ffffff'), { to: g, s: [0.5, 0.06, 0.5], p: [7.5, 5.6, -4.38], r: [Math.PI / 2, 0, 0], shadow: false });
  } else {
    rug('#9fd8ff');
    box('#ffffff', [3, 1.0, 1.2], [-5, 0.5, -3.8]); box('#c9d1d9', [3.1, 0.08, 1.3], [-5, 1.04, -3.8]); shelf(8.3); frame(-1, '#d9ecff');
    if (kind === 'hospital') { box('#ffffff', [2.2, 0.5, 4], [5.5, 0.7, -2.5]); box('#e63946', [0.7, 0.2, 0.04], [-1, 3.6, -4.33], { shadow: false }); box('#e63946', [0.2, 0.7, 0.04], [-1, 3.6, -4.33], { shadow: false }); }
    if (kind === 'lab') for (let i = 0; i < 4; i++) { mesh(G.cyl, mat(['#5cc24a', '#c77dff', '#3b82f6', '#ff8c2b'][i], { alpha: 0.8, glow: 0.4 }), { to: g, s: [0.1, 0.4, 0.1], p: [-6 + i * 0.6, 1.3, -3.8], shadow: false }); }
  }
}
