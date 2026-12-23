// Cartoon characters built from simple shapes. One description (kind, colours, extras) always gives the
// same character, so it looks identical in every shot. Each character has a small rig: body bounce,
// head, eyes that blink and look, brows, a mouth that opens for speech, arms, legs, tail, ears, wings.
import { THREE, clamp, lerp, smooth, bell, hash, env, colour, shade, mat, G, capsule, mesh, group, ball } from './util.js';

const BASE = {
  body: [0.34, 0.38, 0.30], head: [0.37, 0.33, 0.34], leg: 0.20, arm: 0.28, eye: 0.092, eyeYaw: 0.40, eyePitch: 0.13,
  ears: 'none', snout: 'muzzle', tail: 'none', arms: 'normal', extras: [], col: '#c98f5a', col2: null, fly: false, size: 1,
};
const SPECIES = {
  critter: {},
  dinosaur: { body: [0.36, 0.42, 0.36], head: [0.36, 0.31, 0.35], snout: 'jaw', tail: 'thick', arms: 'tiny', extras: ['spikes'],
              col: '#6cc24a', col2: '#f6efb5', leg: 0.18, eyeYaw: 0.5, eyePitch: 0.36, eye: 0.1 },
  dragon: { base: 'dinosaur', extras: ['spikes', 'wings', 'horns'], col: '#e2483d', col2: '#ffd27a' },
  crocodile: { base: 'dinosaur', col: '#4f9d4f', col2: '#e9f2b3', extras: ['spikes', 'teeth'] },
  bunny: { ears: 'long', tail: 'puff', col: '#f2f2f2', col2: '#ffffff', extras: ['teeth'] },
  cat: { ears: 'cat', tail: 'long', col: '#f4a742', col2: '#fff3df', extras: ['whiskers'] },
  dog: { ears: 'floppy', tail: 'wag', col: '#c8925a', col2: '#f6e4c8', snout: 'muzzleBig' },
  fox: { ears: 'cat', tail: 'bushy', col: '#f07a2e', col2: '#ffffff', snout: 'muzzleBig' },
  wolf: { base: 'fox', col: '#8b8f98', col2: '#e8e8ec' },
  bear: { ears: 'round', tail: 'puff', col: '#9a6a3c', col2: '#e2c49a', body: [0.40, 0.42, 0.36] },
  panda: { base: 'bear', col: '#fbfbfb', col2: '#ffffff', limb: '#26282e', earCol: '#26282e', extras: ['pandaPatches'] },
  koala: { base: 'bear', col: '#a3a7ad', col2: '#eeeeee', ears: 'roundBig' },
  mouse: { ears: 'roundBig', tail: 'thin', col: '#b8b8c0', col2: '#f3e6e6', size: 0.8, extras: ['whiskers'] },
  hamster: { base: 'mouse', col: '#f0b46a', col2: '#fff3df', ears: 'round', tail: 'none' },
  hedgehog: { ears: 'round', col: '#b98a5e', col2: '#f6e4c8', extras: ['spikes'], size: 0.8 },
  squirrel: { ears: 'cat', tail: 'bushy', col: '#c9773a', col2: '#f7e3c4', size: 0.85 },
  monkey: { ears: 'side', tail: 'long', col: '#9b6b43', col2: '#f1cfa5', snout: 'muzzleBig' },
  lion: { ears: 'round', tail: 'tuft', col: '#f0b445', col2: '#fbe6b0', extras: ['mane'] },
  tiger: { ears: 'round', tail: 'long', col: '#f58a1f', col2: '#fff1d6', extras: ['stripes', 'whiskers'] },
  elephant: { ears: 'elephant', tail: 'thin', col: '#9fb4c7', col2: '#c9d6e2', snout: 'trunk', body: [0.44, 0.44, 0.40], head: [0.40, 0.36, 0.36] },
  hippo: { ears: 'round', tail: 'thin', col: '#a78fb8', col2: '#d9c9e6', snout: 'muzzleBig', body: [0.46, 0.42, 0.40] },
  pig: { ears: 'cat', tail: 'curl', col: '#f7a8b8', col2: '#fbd0d9', snout: 'pig' },
  cow: { ears: 'side', tail: 'tuft', col: '#fbfbfb', col2: '#f6c9c0', snout: 'muzzleBig', extras: ['horns', 'spots'] },
  sheep: { ears: 'side', tail: 'puff', col: '#f4ede4', col2: '#f4ede4', extras: ['wool'] },
  goat: { ears: 'side', tail: 'puff', col: '#e8e2d6', col2: '#ffffff', snout: 'muzzleBig', extras: ['horns'] },
  horse: { ears: 'cat', tail: 'hair', col: '#b0703c', col2: '#e9c9a3', snout: 'long', extras: ['maneBack'] },
  unicorn: { base: 'horse', col: '#ffffff', col2: '#ffe3f1', extras: ['maneBack', 'horn'], hair: '#c77dff' },
  zebra: { base: 'horse', col: '#ffffff', col2: '#f3f3f3', extras: ['maneBack', 'stripes'], hair: '#26282e' },
  giraffe: { base: 'horse', col: '#f5c55a', col2: '#fff0c2', extras: ['spots', 'horns'], hair: '#a86b2d' },
  deer: { ears: 'side', tail: 'puff', col: '#c58a55', col2: '#f6e4c8', snout: 'muzzleBig', extras: ['antlers'] },
  kangaroo: { ears: 'long', tail: 'thick', col: '#c98f5a', col2: '#f3ddc0', snout: 'muzzleBig' },
  frog: { col: '#5fc34a', col2: '#eaf7b5', snout: 'none', eyePitch: 0.75, eyeYaw: 0.45, eye: 0.11, wideMouth: 1.7, extras: ['eyeBumps'] },
  turtle: { col: '#69b85a', col2: '#f3e9a6', extras: ['shell'], snout: 'none', tail: 'thin' },
  penguin: { col: '#2b2f3a', col2: '#ffffff', snout: 'beak', arms: 'wing', beak: '#ffb020', feet: '#ffb020', headCol2: '#ffffff' },
  bird: { snout: 'beak', arms: 'wing', tail: 'feather', fly: true, col: '#3b82f6', col2: '#dbeafe', beak: '#ffc21a', feet: '#ffb020',
          leg: 0.09, size: 0.62, extras: ['crest'], body: [0.30, 0.32, 0.28], head: [0.33, 0.30, 0.31] },
  owl: { base: 'bird', col: '#9a6a3c', col2: '#ead2a8', extras: ['earTufts'], eye: 0.12, size: 0.75 },
  parrot: { base: 'bird', col: '#e63946', col2: '#ffd166' },
  duck: { base: 'bird', col: '#ffd84a', col2: '#fff3b0', snout: 'bill', beak: '#ff9a1f', fly: false, size: 0.75, extras: [] },
  chicken: { base: 'bird', col: '#ffffff', col2: '#fff7e0', extras: ['comb'], fly: false, size: 0.75 },
  bee: { col: '#ffd23f', col2: '#ffd23f', extras: ['insectWings', 'antennae', 'bands'], fly: true, size: 0.55, snout: 'none', arms: 'tiny', leg: 0.08 },
  butterfly: { base: 'bee', col: '#c77dff', col2: '#f0d9ff', extras: ['butterflyWings', 'antennae'] },
  ladybug: { base: 'bee', col: '#e63946', col2: '#2b2d33', extras: ['antennae', 'spots'], fly: false },
  fish: { one: true, col: '#ff8c2b', col2: '#ffe0b8', snout: 'none', arms: 'fin', tail: 'fish', leg: 0, fly: true, extras: ['dorsal'] },
  shark: { base: 'fish', col: '#7d8fa3', col2: '#f1f5f9', extras: ['dorsal', 'teeth'] },
  whale: { base: 'fish', col: '#3b6fb5', col2: '#dbeafe', size: 1.3 },
  dolphin: { base: 'fish', col: '#6fa8dc', col2: '#eaf3fb' },
  octopus: { one: true, col: '#e86aa6', col2: '#ffd0e4', snout: 'none', arms: 'normal', leg: 0.1, extras: ['tentacles'] },
  blob: { one: true, col: '#7cc4ff', col2: null, snout: 'none', leg: 0.1 },
  ghost: { one: true, col: '#f5f7fb', col2: null, snout: 'none', leg: 0, fly: true },
  star: { one: true, col: '#ffd23f', col2: null, snout: 'none', leg: 0.1, extras: ['starPoints'] },
  sun: { one: true, col: '#ffc832', col2: null, snout: 'none', leg: 0.1, extras: ['rays'], fly: true },
  cloud: { one: true, col: '#ffffff', col2: null, snout: 'none', leg: 0, extras: ['puffs'], fly: true },
  drop: { one: true, col: '#4aa8ff', col2: null, snout: 'none', leg: 0.1, extras: ['dropTip'] },
  alien: { col: '#7ee081', col2: '#c9f7c9', extras: ['antennae'], snout: 'none', eye: 0.115 },
  monster: { col: '#8b5cf6', col2: '#ddd6fe', extras: ['horns', 'teeth'], snout: 'none', body: [0.40, 0.42, 0.36] },
  snowman: { col: '#ffffff', col2: null, snout: 'carrot', arms: 'stick', leg: 0.02 },
  robot: { robot: true, col: '#9fb4c7', col2: '#4fd1ff', snout: 'none', ears: 'none' },
  // people
  kid: { human: true, size: 1.0 },
  boy: { human: true, size: 1.0, hairStyle: 'short' },
  girl: { human: true, size: 1.0, hairStyle: 'pigtails', dress: true },
  baby: { human: true, size: 0.7, hairStyle: 'tuft' },
  man: { human: true, size: 1.3, adult: true, hairStyle: 'short' },
  woman: { human: true, size: 1.25, adult: true, hairStyle: 'long' },
  grandpa: { human: true, size: 1.25, adult: true, hairStyle: 'bald', hair: '#d9d9d9', wear: ['glasses'] },
  grandma: { human: true, size: 1.2, adult: true, hairStyle: 'bun', hair: '#d9d9d9', wear: ['glasses'], dress: true },
};
const ALIASES = {
  dino: 'dinosaur', 't-rex': 'dinosaur', trex: 'dinosaur', tyrannosaurus: 'dinosaur', triceratops: 'dinosaur', stegosaurus: 'dinosaur',
  lizard: 'crocodile', alligator: 'crocodile', gecko: 'crocodile', chameleon: 'crocodile',
  rabbit: 'bunny', hare: 'bunny', kitten: 'cat', kitty: 'cat', puppy: 'dog', teddy: 'bear', cub: 'bear',
  rat: 'mouse', chipmunk: 'squirrel', ape: 'monkey', gorilla: 'monkey', chimp: 'monkey', leopard: 'tiger', cheetah: 'tiger',
  piglet: 'pig', calf: 'cow', bull: 'cow', ox: 'cow', lamb: 'sheep', pony: 'horse', donkey: 'horse', foal: 'horse',
  fawn: 'deer', reindeer: 'deer', moose: 'deer', toad: 'frog', tortoise: 'turtle', rhino: 'hippo',
  sparrow: 'bird', robin: 'bird', bluebird: 'bird', chick: 'duck', duckling: 'duck', hen: 'chicken', rooster: 'chicken',
  eagle: 'owl', crow: 'bird', pigeon: 'bird', dove: 'bird', swan: 'duck', goose: 'duck', flamingo: 'bird', toucan: 'parrot',
  insect: 'bee', bug: 'ladybug', fly: 'bee', ant: 'ladybug', caterpillar: 'ladybug', worm: 'blob', snail: 'blob', spider: 'ladybug',
  goldfish: 'fish', clownfish: 'fish', seahorse: 'fish', crab: 'octopus', jellyfish: 'octopus', squid: 'octopus', seal: 'dolphin',
  raindrop: 'drop', droplet: 'drop', moon: 'star', planet: 'blob', ball: 'blob', egg: 'blob', fruit: 'blob', apple: 'blob',
  slime: 'blob', jelly: 'blob', fairy: 'girl', princess: 'girl', prince: 'boy', child: 'kid', children: 'kid', toddler: 'baby',
  human: 'man', person: 'man', father: 'man', dad: 'man', mother: 'woman', mom: 'woman', mum: 'woman', teacher: 'woman',
  farmer: 'man', doctor: 'man', nurse: 'woman', king: 'man', queen: 'woman', pirate: 'man', wizard: 'grandpa', witch: 'grandma',
  grandfather: 'grandpa', grandmother: 'grandma', granny: 'grandma', firefighter: 'man', rescuer: 'man', pilot: 'man',
  police: 'man', officer: 'man', scientist: 'man', astronaut: 'man', chef: 'man', boyfriend: 'man', girlfriend: 'woman',
  android: 'robot', bot: 'robot', machine: 'robot', ogre: 'monster', troll: 'monster', yeti: 'monster', creature: 'monster',
  animal: 'critter', pet: 'dog',
};
export function resolveKind(kind) {
  const words = String(kind || 'critter').toLowerCase().replace(/[^a-z\- ]/g, ' ').split(/\s+/).filter(Boolean);
  for (let i = words.length - 1; i >= 0; i--) {
    const w = words[i], single = w.endsWith('s') ? w.slice(0, -1) : w;
    for (const k of [w, single]) {
      if (SPECIES[k]) return k;
      if (ALIASES[k]) return ALIASES[k];
    }
  }
  return 'critter';
}
export const KNOWN_KINDS = [...Object.keys(SPECIES), ...Object.keys(ALIASES)];
function species(name) {
  const s = SPECIES[name] || {};
  return s.base ? { ...species(s.base), ...s } : { ...s };
}

const SKIN = ['#f6cfa9', '#e8b48a', '#c98f62', '#8d5a3b', '#fbd9bd'];
const HAIR = ['#3b2a20', '#1f1f24', '#7a4a21', '#d9a441', '#a33d1e'];
const SHIRT = ['#3b82f6', '#e63946', '#2bb3a3', '#ff8c2b', '#9b5de5', '#5cc24a', '#ffd23f'];
const DARK = '#2a2622';

export class Character {
  constructor(spec, index = 0) {
    this.spec = spec;
    this.id = spec.id;
    this.kind = resolveKind(spec.kind);
    const sp = this.sp = { ...BASE, ...species(this.kind) };
    const extras = new Set([...(sp.extras || []), ...((spec.extras || []).map((e) => String(e)))]);
    const wear = [...(sp.wear || []), ...(spec.wear || [])].map((w) => String(w).toLowerCase());
    this.size = clamp((sp.size || 1) * (Number(spec.size) || 1), 0.4, 1.9);
    this.fly = spec.fly !== undefined ? !!spec.fly : !!sp.fly;
    this.seed = hash(index * 7.3 + (spec.name || '').length * 1.7 + 3);
    const col = colour(spec.color, sp.col);
    const col2 = spec.color2 ? colour(spec.color2) : (sp.col2 ? (spec.color ? shade(col, 0.62) : colour(sp.col2)) : null);
    const eyeCol = colour(spec.eye, '#3a2a1c');
    this.root = group(); this.root.name = spec.name || 'character';
    this.hip = group({ to: this.root });
    this.parts = { arms: [], legs: [], tail: [], ears: [], wings: [], eyes: [], brows: [], extra: [] };
    if (sp.robot) this._robot(col, colour(spec.color2, sp.col2), eyeCol);
    else if (sp.human) this._human(spec, sp, index, eyeCol);
    else this._critter(sp, col, col2, eyeCol, extras);
    this._wear(wear);
    // height of the top of the head and of the face, in world units
    this.root.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(this.root);
    this.height = box.max.y * this.size;
    this.faceY = (this.hipY + this.neck.position.y + this.head.position.y) * this.size;
    this.width = (box.max.x - box.min.x) * this.size;
  }

  // ------------------------------------------------------------------ animals and friends
  _critter(sp, col, col2, eyeCol, extras) {
    const one = !!sp.one;
    let [bx, by, bz] = sp.body, [hx, hy, hz] = sp.head;
    if (one) { bx = 0.16; by = 0.1; bz = 0.16; hx = 0.44; hy = 0.42; hz = 0.4; }
    const leg = sp.leg, limb = sp.limb ? colour(sp.limb) : col, light = col2 || shade(col, 0.5);
    this.hipY = leg + (leg > 0.03 ? 0.05 : 0.02);
    this.hip.position.y = this.hipY;
    const bodyC = by * 0.92;
    if (!one) {
      ball(col, [bx, by, bz], [0, bodyC, 0], { to: this.hip, hi: true });
      if (col2) ball(col2, [bx * 0.72, by * 0.74, bz * 0.62], [0, bodyC - by * 0.06, bz * 0.46], { to: this.hip });
    }
    this.neck = group({ to: this.hip, p: [0, one ? 0.02 : bodyC + by * 0.74, 0] });
    this.head = group({ to: this.neck, p: [0, one ? hy * 0.95 : hy * 0.74, one ? 0 : 0.03] });
    const head = this.head;
    const headBall = ball(col, [hx, hy, hz], [0, 0, 0], { to: head, hi: true });
    if (this.kind === 'ghost') { headBall.scale.set(hx, hy * 1.15, hz); ball(col, [hx * 0.98, hy * 0.5, hz * 0.98], [0, -hy * 0.75, 0], { to: head }); }
    if (sp.headCol2) ball(sp.headCol2, [hx * 0.74, hy * 0.72, hz * 0.5], [0, -hy * 0.12, hz * 0.6], { to: head });
    if (one && col2) ball(col2, [hx * 0.62, hy * 0.5, hz * 0.4], [0, -hy * 0.42, hz * 0.68], { to: head });
    const onHead = (yaw, pitch, k = 1) => [hx * Math.sin(yaw) * Math.cos(pitch) * k, hy * Math.sin(pitch) * k, hz * Math.cos(yaw) * Math.cos(pitch) * k];

    // legs
    if (leg > 0.03) {
      for (const s of [-1, 1]) {
        const lg = group({ to: this.hip, p: [s * (one ? hx * 0.4 : bx * 0.46), 0.05, 0] });
        mesh(capsule(one ? 0.06 : 0.085, leg), mat(limb), { to: lg });
        ball(sp.feet || limb, [0.1, 0.055, 0.15], [0, -leg - 0.012, 0.05], { to: lg });
        this.parts.legs.push({ g: lg, s });
      }
    }
    // arms / wings / fins
    const armHost = one ? this.head : this.hip;
    const armY = one ? -hy * 0.1 : bodyC + by * 0.4, armX = one ? hx * 0.93 : bx * 0.86;
    for (const s of [-1, 1]) {
      if (sp.arms === 'none') break;
      const sh = group({ to: armHost, p: [s * armX, armY, sp.arms === 'tiny' ? bz * 0.5 : 0] });
      const part = { g: sh, s, rest: 0.3, restFwd: 0 };
      if (sp.arms === 'wing' || sp.arms === 'fin') {
        const k = sp.arms === 'fin' ? 0.7 : 1;
        ball(shade(col, -0.12), [0.15 * k, 0.26 * k, 0.05 * k], [s * 0.05, -0.2 * k, 0], { to: sh });
        ball(shade(col, -0.25), [0.09 * k, 0.16 * k, 0.04 * k], [s * 0.09, -0.36 * k, -0.01], { to: sh });
        part.rest = 0.22; part.wing = true;
      } else if (sp.arms === 'stick') {
        mesh(G.cylLo, mat('#6b4a2b'), { to: sh, s: [0.018, 0.36, 0.018], p: [0, -0.18, 0] });
        part.rest = 1.2;
      } else {
        const tiny = sp.arms === 'tiny', len = tiny ? 0.12 : sp.arm, r = tiny ? 0.045 : 0.06;
        mesh(capsule(r, len), mat(limb), { to: sh });
        ball(limb, r * 1.4, [0, -len - r * 0.35, 0], { to: sh });
        if (tiny) { part.restFwd = -0.9; part.rest = 0.15; }
      }
      this.parts.arms.push(part);
    }
    // tail
    const tailAt = group({ to: this.hip, p: one ? [0, hy * 0.75, -hz * 0.85] : [0, bodyC - by * 0.5, -bz * 0.82] });
    this._tail(sp.tail, tailAt, col, light);
    // ears
    this._ears(sp.ears, head, [hx, hy, hz], sp.earCol ? colour(sp.earCol) : col, col2 ? shade(light, 0) : shade(col, 0.45));
    // face
    this._snout(sp, head, [hx, hy, hz], col, light, extras);
    this._eyes(head, onHead, sp.eye, sp.eyeYaw, sp.eyePitch, eyeCol, extras.has('eyeBumps') ? col : null);
    if (extras.has('pandaPatches')) for (const s of [-1, 1]) ball('#26282e', [0.12, 0.14, 0.05], onHead(s * sp.eyeYaw, sp.eyePitch - 0.03, 0.9), { to: head, r: [0, s * 0.3, s * 0.35] });
    for (const s of [-1, 1]) ball('#ff9bb0', [0.055, 0.035, 0.02], onHead(s * 0.72, -0.2, 0.97), { to: head, m: { alpha: 0.55 }, shadow: false, r: [0, s * 0.7, 0] });
    this._extras(extras, sp, col, light, [bx, by, bz], bodyC, [hx, hy, hz], onHead);
  }

  _tail(type, at, col, light) {
    const chain = (n, r0, r1, step, rise, c, tipCol) => {
      let parent = at;
      for (let i = 0; i < n; i++) {
        const k = i / Math.max(1, n - 1), r = lerp(r0, r1, k);
        const g = group({ to: parent, p: i ? [0, rise * step, -step] : [0, 0, 0] });
        ball(i === n - 1 && tipCol ? tipCol : c, [r, r, r * 1.25], [0, 0, 0], { to: g });
        this.parts.tail.push(g); parent = g;
      }
    };
    if (type === 'puff') ball(light, 0.1, [0, 0.03, -0.04], { to: at });
    else if (type === 'thick') chain(6, 0.17, 0.035, 0.13, 0.12, col);
    else if (type === 'long') chain(8, 0.04, 0.03, 0.085, 0.55, col);
    else if (type === 'wag') chain(4, 0.045, 0.03, 0.08, 0.8, col);
    else if (type === 'thin') chain(6, 0.022, 0.016, 0.07, 0.3, col);
    else if (type === 'tuft') chain(6, 0.024, 0.02, 0.075, 0.45, col, shade(col, -0.45));
    else if (type === 'bushy') chain(5, 0.1, 0.13, 0.12, 0.75, col, light);
    else if (type === 'hair') chain(4, 0.07, 0.05, 0.1, -0.9, colour(this.sp.hair || this.spec.hair, '#3b2a20'));
    else if (type === 'curl') mesh(G.torus, mat(col), { to: at, s: 0.05, p: [0, 0.04, -0.05], r: [0, Math.PI / 2, 0] });
    else if (type === 'feather') for (const a of [-0.35, 0, 0.35]) ball(shade(col, -0.15), [0.05, 0.03, 0.16], [Math.sin(a) * 0.08, 0.06, -0.12], { to: at, r: [-0.5, a, 0] });
    else if (type === 'fish') {
      const g = group({ to: at }); this.parts.tail.push(g);
      for (const a of [-0.6, 0.6]) ball(shade(col, -0.1), [0.04, 0.2, 0.13], [0, Math.sin(a) * 0.12, -0.14], { to: g, r: [a, 0, 0] });
    }
  }

  _ears(type, head, [hx, hy, hz], col, inner) {
    const add = (g, s) => { this.parts.ears.push({ g, s, base: g.rotation.clone() }); return g; };
    for (const s of [-1, 1]) {
      if (type === 'long') {
        const g = add(group({ to: head, p: [s * hx * 0.42, hy * 0.82, -0.02], r: [-0.08, 0, -s * 0.16] }), s);
        ball(col, [0.085, 0.3, 0.05], [0, 0.27, 0], { to: g });
        ball('#ffb3c8', [0.045, 0.22, 0.02], [0, 0.27, 0.04], { to: g, shadow: false });
      } else if (type === 'cat') {
        const g = add(group({ to: head, p: [s * hx * 0.6, hy * 0.72, 0], r: [0, 0, -s * 0.35] }), s);
        mesh(G.cone, mat(col), { to: g, s: [0.13, 0.24, 0.1], p: [0, 0.09, 0] });
        mesh(G.cone, mat(inner), { to: g, s: [0.075, 0.15, 0.05], p: [0, 0.07, 0.045], shadow: false });
      } else if (type === 'round' || type === 'roundBig') {
        const r = type === 'round' ? 0.115 : 0.19;
        const g = add(group({ to: head, p: [s * hx * (type === 'round' ? 0.7 : 0.86), hy * (type === 'round' ? 0.74 : 0.62), -0.02] }), s);
        ball(col, [r, r, r * 0.55], [0, 0, 0], { to: g });
        ball(inner, [r * 0.6, r * 0.6, r * 0.3], [0, 0, r * 0.38], { to: g, shadow: false });
      } else if (type === 'floppy') {
        const g = add(group({ to: head, p: [s * hx * 0.9, hy * 0.42, 0], r: [0, 0, s * 0.2] }), s);
        ball(shade(col, -0.25), [0.075, 0.21, 0.12], [0, -0.17, 0], { to: g });
      } else if (type === 'side') {
        const g = add(group({ to: head, p: [s * hx * 0.98, hy * 0.3, 0], r: [0, 0, s * 0.25] }), s);
        ball(col, [0.13, 0.075, 0.045], [s * 0.08, 0, 0], { to: g });
        ball(inner, [0.08, 0.045, 0.02], [s * 0.08, 0, 0.035], { to: g, shadow: false });
      } else if (type === 'elephant') {
        const g = add(group({ to: head, p: [s * hx * 0.92, hy * 0.1, -0.04], r: [0, -s * 0.45, 0] }), s);
        ball(col, [0.27, 0.31, 0.05], [s * 0.2, 0, 0], { to: g });
        ball(inner, [0.19, 0.23, 0.02], [s * 0.2, 0, 0.045], { to: g, shadow: false });
      }
    }
  }

  _mouthFace(host, p, w = 1, teeth = false) {
    const g = group({ to: host, p });
    const line = mesh(G.arc, mat(DARK), { to: g, s: [0.075 * w, 0.03, 0.06], shadow: false });
    const cav = ball('#6b1d2a', [0.07 * w, 0.01, 0.022], [0, 0, 0.004], { to: g, shadow: false });
    const tongue = ball('#ff7f9c', [0.042 * w, 0.02, 0.014], [0, -0.03, 0.016], { to: g, shadow: false });
    const top = teeth ? mesh(G.box, mat('#ffffff'), { to: g, s: [0.085 * w, 0.02, 0.012], p: [0, 0, 0.02], shadow: false }) : null;
    this.mouth = { type: 'face', g, line, cav, tongue, top, w };
  }

  _snout(sp, head, [hx, hy, hz], col, light, extras) {
    const t = sp.snout, wide = sp.wideMouth || 1;
    if (t === 'jaw') {                       // dinosaurs: a snout whose lower jaw opens
      ball(col, [hx * 0.64, hy * 0.44, hz * 0.62], [0, -hy * 0.1, hz * 0.78], { to: head, hi: true });
      for (const s of [-1, 1]) ball(DARK, 0.018, [s * hx * 0.22, hy * 0.12, hz * 1.3], { to: head, shadow: false });
      ball('#7a2233', [hx * 0.5, hy * 0.1, hz * 0.52], [0, -hy * 0.3, hz * 0.76], { to: head, shadow: false });
      const jaw = group({ to: head, p: [0, -hy * 0.3, hz * 0.3] });
      ball(light, [hx * 0.56, hy * 0.2, hz * 0.56], [0, -hy * 0.1, hz * 0.46], { to: jaw });
      ball('#ff7f9c', [hx * 0.3, hy * 0.06, hz * 0.36], [0, hy * 0.06, hz * 0.5], { to: jaw, shadow: false });
      for (const s of [-1, 1]) mesh(G.cone, mat('#ffffff'), { to: head, s: [0.022, 0.05, 0.022], p: [s * hx * 0.3, -hy * 0.36, hz * 1.2], r: [Math.PI, 0, 0], shadow: false });
      this.mouth = { type: 'jaw', jaw, k: 0.5 };
      return;
    }
    if (t === 'beak' || t === 'bill') {
      const c = colour(sp.beak, '#ffb020'), bill = t === 'bill';
      const up = group({ to: head, p: [0, -hy * 0.1, hz * 0.9] }), lo = group({ to: head, p: [0, -hy * 0.14, hz * 0.9] });
      if (bill) {
        ball(c, [0.13, 0.04, 0.16], [0, 0.01, 0.1], { to: up });
        ball(shade(c, -0.12), [0.11, 0.03, 0.13], [0, -0.02, 0.08], { to: lo });
      } else {
        mesh(G.cone, mat(c), { to: up, s: [0.085, 0.2, 0.06], p: [0, 0.012, 0.08], r: [Math.PI / 2, 0, 0] });
        mesh(G.cone, mat(shade(c, -0.15)), { to: lo, s: [0.07, 0.15, 0.04], p: [0, -0.014, 0.06], r: [Math.PI / 2, 0, 0] });
      }
      this.mouth = { type: 'beak', up, lo };
      return;
    }
    let mp = [0, -hy * 0.42, hz * 0.9];
    if (t === 'muzzle') {
      ball(light, [hx * 0.44, hy * 0.34, hz * 0.3], [0, -hy * 0.26, hz * 0.8], { to: head });
      ball(DARK, [0.045, 0.034, 0.03], [0, -hy * 0.1, hz * 1.06], { to: head, m: { rough: 0.25 } });
      mp = [0, -hy * 0.36, hz * 1.07];
    } else if (t === 'muzzleBig') {
      ball(light, [hx * 0.46, hy * 0.38, hz * 0.5], [0, -hy * 0.24, hz * 0.82], { to: head });
      ball(DARK, [0.055, 0.04, 0.035], [0, -hy * 0.06, hz * 1.28], { to: head, m: { rough: 0.25 } });
      mp = [0, -hy * 0.4, hz * 1.26];
    } else if (t === 'long') {
      ball(light, [hx * 0.42, hy * 0.5, hz * 0.52], [0, -hy * 0.42, hz * 0.72], { to: head });
      for (const s of [-1, 1]) ball(DARK, 0.02, [s * 0.07, -hy * 0.42, hz * 1.22], { to: head, shadow: false });
      mp = [0, -hy * 0.72, hz * 1.12];
    } else if (t === 'pig') {
      mesh(G.cyl, mat(shade(col, -0.08)), { to: head, s: [0.11, 0.07, 0.09], p: [0, -hy * 0.12, hz * 1.0], r: [Math.PI / 2, 0, 0] });
      for (const s of [-1, 1]) ball('#b0566a', 0.022, [s * 0.04, -hy * 0.12, hz * 1.04 + 0.035], { to: head, shadow: false });
      mp = [0, -hy * 0.5, hz * 0.93];
    } else if (t === 'trunk') {
      let parent = group({ to: head, p: [0, -hy * 0.1, hz * 0.9] });
      this.trunk = [];
      for (let i = 0; i < 6; i++) {
        const r = lerp(0.1, 0.05, i / 5);
        const g = group({ to: parent, p: i ? [0, -0.075, 0.012] : [0, 0, 0], r: [i ? 0.16 : 0.5, 0, 0] });
        ball(col, [r, r * 1.1, r], [0, 0, 0], { to: g });
        this.trunk.push(g); parent = g;
      }
      mp = [0, -hy * 0.62, hz * 0.7];
    } else if (t === 'carrot') {
      mesh(G.cone, mat('#ff8c2b'), { to: head, s: [0.04, 0.2, 0.04], p: [0, -hy * 0.05, hz * 1.05], r: [Math.PI / 2, 0, 0] });
      mp = [0, -hy * 0.4, hz * 0.93];
    }
    this._mouthFace(head, mp, wide, extras.has('teeth') && sp.snout === 'none');
    if (extras.has('teeth') && sp.snout !== 'none') for (const s of [-1, 1]) mesh(G.box, mat('#ffffff'), { to: head, s: [0.03, 0.05, 0.015], p: [mp[0] + s * 0.018, mp[1] - 0.03, mp[2] + 0.006], shadow: false });
    if (extras.has('whiskers')) for (const s of [-1, 1]) for (const a of [-0.18, 0.12]) mesh(G.cylLo, mat('#ffffff'), { to: head, s: [0.004, 0.17, 0.004], p: [s * (hx * 0.5 + 0.07), -hy * 0.24 + a * 0.2, hz * 0.86], r: [0, 0, Math.PI / 2 + s * a], shadow: false });
  }

  _eyes(head, onHead, e, yaw, pitch, eyeCol, bump) {
    for (const s of [-1, 1]) {
      if (bump) ball(bump, e * 1.25, onHead(s * yaw, pitch, 0.86), { to: head });
      const g = group({ to: head, p: onHead(s * yaw, pitch, bump ? 1.02 : 0.9), r: [-pitch * 0.6, s * yaw * 0.72, 0] });
      ball('#ffffff', [e, e * 1.12, e * 0.6], [0, 0, 0], { to: g, hi: true, m: { rough: 0.25 }, shadow: false });
      const look = group({ to: g });
      ball(eyeCol, [e * 0.62, e * 0.68, e * 0.2], [0, 0, e * 0.47], { to: look, m: { rough: 0.3 }, shadow: false });
      ball('#141416', [e * 0.36, e * 0.42, e * 0.14], [0, 0, e * 0.58], { to: look, m: { rough: 0.2 }, shadow: false });
      ball('#ffffff', e * 0.14, [e * 0.2, e * 0.24, e * 0.66], { to: look, m: { basic: true }, shadow: false });
      this.parts.eyes.push({ g, look, s, e });
      const bp = group({ to: head, p: g.position.toArray(), r: [g.rotation.x, g.rotation.y, 0] });
      const b = group({ to: bp, p: [0, e * 1.42, e * 0.18] });
      ball(DARK, [e * 0.5, e * 0.085, e * 0.085], [0, 0, 0], { to: b, shadow: false });
      this.parts.brows.push({ g: b, s, y: e * 1.42 });
    }
  }

  _extras(extras, sp, col, light, [bx, by, bz], bodyC, [hx, hy, hz], onHead) {
    const head = this.head, hip = this.hip, dark = shade(col, -0.3);
    const hsl = {}; col.getHSL(hsl);
    const spikeCol = this.spec.color3 ? colour(this.spec.color3) : new THREE.Color().setHSL((hsl.h + 0.94) % 1, Math.min(1, hsl.s * 1.05 + 0.1), Math.max(0.3, hsl.l * 0.8));
    if (extras.has('spikes')) {
      for (let i = 0; i < 3; i++) { const a = 0.25 + i * 0.42; mesh(G.cone, mat(spikeCol), { to: head, s: [0.075, 0.17, 0.075], p: [0, hy * Math.cos(a) * 0.98, -hz * Math.sin(a) * 0.98], r: [-a, 0, 0] }); }
      if (!sp.one) for (let i = 0; i < 4; i++) { const a = 0.9 + i * 0.45; mesh(G.cone, mat(spikeCol), { to: hip, s: [0.09, 0.19, 0.09], p: [0, bodyC + by * Math.cos(a), -bz * Math.sin(a) * 0.98], r: [-a, 0, 0] }); }
    }
    if (extras.has('horns')) for (const s of [-1, 1]) mesh(G.cone, mat('#fff3d6'), { to: head, s: [0.05, 0.17, 0.05], p: [s * hx * 0.45, hy * 0.92, 0], r: [0, 0, -s * 0.35] });
    if (extras.has('horn')) mesh(G.cone, mat('#f5c33b', { rough: 0.3 }), { to: head, s: [0.05, 0.3, 0.05], p: [0, hy * 1.0, hz * 0.35], r: [0.35, 0, 0] });
    if (extras.has('antlers')) for (const s of [-1, 1]) {
      const g = group({ to: head, p: [s * hx * 0.4, hy * 0.9, 0], r: [0, 0, -s * 0.3] });
      mesh(G.cylLo, mat('#8a6238'), { to: g, s: [0.022, 0.26, 0.022], p: [0, 0.13, 0] });
      mesh(G.cylLo, mat('#8a6238'), { to: g, s: [0.018, 0.14, 0.018], p: [s * 0.05, 0.2, 0], r: [0, 0, -s * 0.9] });
    }
    if (extras.has('antennae')) for (const s of [-1, 1]) {
      const g = group({ to: head, p: [s * hx * 0.3, hy * 0.95, 0], r: [0, 0, -s * 0.25] });
      mesh(G.cylLo, mat(DARK), { to: g, s: [0.012, 0.2, 0.012], p: [0, 0.1, 0] });
      ball(light, 0.04, [0, 0.21, 0], { to: g });
    }
    if (extras.has('mane')) for (let i = 0; i < 11; i++) { const a = (i / 11) * Math.PI * 2; ball(shade(col, -0.42), 0.15, [Math.sin(a) * hx * 1.02, Math.cos(a) * hy * 1.02, -hz * 0.3], { to: head }); }
    if (extras.has('maneBack')) { const c = colour(sp.hair || this.spec.hair, '#3b2a20'); for (let i = 0; i < 5; i++) { const a = -0.3 + i * 0.5; ball(c, 0.09, [0, hy * Math.cos(a) * 1.02, -hz * Math.sin(a) * 1.02], { to: head }); } }
    if (extras.has('crest')) for (const a of [-0.3, 0, 0.3]) ball(shade(col, 0.25), [0.03, 0.1, 0.03], [Math.sin(a) * 0.05, hy * 1.05, -0.02], { to: head, r: [0, 0, -a] });
    if (extras.has('comb')) for (let i = 0; i < 3; i++) ball('#e63946', 0.055, [0, hy * 1.02, hz * (0.25 - i * 0.25)], { to: head });
    if (extras.has('earTufts')) for (const s of [-1, 1]) mesh(G.cone, mat(dark), { to: head, s: [0.05, 0.15, 0.05], p: [s * hx * 0.6, hy * 0.85, 0], r: [0, 0, -s * 0.5] });
    if (extras.has('shell')) { ball('#8a6238', [bx * 1.12, by * 0.95, bz * 0.8], [0, bodyC, -bz * 0.5], { to: hip }); ball('#a57c4a', [bx * 0.8, by * 0.7, bz * 0.5], [0, bodyC, -bz * 0.95], { to: hip }); }
    if (extras.has('stripes')) for (let i = 0; i < 3; i++) ball(DARK, [bx * 0.9, 0.028, bz * 0.72], [0, bodyC + by * (0.45 - i * 0.38), -bz * 0.34], { to: hip, shadow: false });
    if (extras.has('bands')) for (let i = 0; i < 2; i++) mesh(G.torus, mat(DARK), { to: hip, s: [bx * 0.86, bz * 0.86, 0.2], p: [0, bodyC + by * (0.25 - i * 0.5), 0], r: [Math.PI / 2, 0, 0], shadow: false });
    if (extras.has('spots')) { const r = (n) => hash(n + this.seed * 9); for (let i = 0; i < 7; i++) { const a = r(i) * 6.28, b = (r(i + 9) - 0.3) * 1.2; ball(dark, [0.07, 0.06, 0.03], [bx * Math.sin(a) * Math.cos(b) * 0.97, bodyC + by * Math.sin(b) * 0.97, -Math.abs(bz * Math.cos(a) * Math.cos(b)) * 0.97], { to: hip, shadow: false, r: [0, a, 0] }); } }
    if (extras.has('wool')) { const r = (n) => hash(n + 2.2); for (let i = 0; i < 16; i++) { const a = r(i) * 6.28, b = (r(i + 20) - 0.5) * 2.4; ball('#ffffff', 0.13, [bx * Math.sin(a) * Math.cos(b), bodyC + by * Math.sin(b), bz * Math.cos(a) * Math.cos(b)], { to: hip }); } for (let i = 0; i < 5; i++) ball('#ffffff', 0.11, [(i - 2) * 0.1, hy * 0.92, -0.03], { to: head }); }
    const wing = (s, shape, c, alpha, y, k) => {
      const g = group({ to: hip, p: [s * 0.06, y, -bz * 0.7] });
      ball(c, shape, [s * shape[0] * 0.9, shape[1] * 0.3, 0], { to: g, m: alpha < 1 ? { alpha, side: true } : {}, shadow: alpha >= 1 });
      this.parts.wings.push({ g, s, k });
    };
    if (extras.has('wings')) for (const s of [-1, 1]) wing(s, [0.34, 0.26, 0.03], shade(col, -0.2), 1, bodyC + by * 0.4, 0.5);
    if (extras.has('insectWings')) for (const s of [-1, 1]) wing(s, [0.22, 0.14, 0.012], colour('#e6f6ff'), 0.6, bodyC + by * 0.5, 3);
    if (extras.has('butterflyWings')) for (const s of [-1, 1]) { wing(s, [0.3, 0.26, 0.015], shade(col, 0.1), 1, bodyC + by * 0.55, 1); wing(s, [0.22, 0.18, 0.015], light, 1, bodyC, 1); }
    if (extras.has('dorsal')) mesh(G.cone, mat(shade(col, -0.15)), { to: head, s: [0.05, 0.22, 0.14], p: [0, hy * 0.98, -hz * 0.15], r: [-0.3, 0, 0] });
    if (extras.has('tentacles')) for (let i = 0; i < 6; i++) { const a = (i / 6) * 6.28; ball(col, [0.07, 0.16, 0.07], [Math.sin(a) * hx * 0.7, -hy * 0.78, Math.cos(a) * hz * 0.7], { to: head, r: [Math.cos(a) * 0.5, 0, -Math.sin(a) * 0.5] }); }
    if (extras.has('starPoints')) for (let i = 0; i < 5; i++) { const a = (i / 5) * 6.28; mesh(G.cone, mat(col), { to: head, s: [0.2, 0.34, 0.14], p: [Math.sin(a) * hx * 1.02, Math.cos(a) * hy * 1.02, -0.04], r: [0, 0, -a] }); }
    if (extras.has('rays')) for (let i = 0; i < 10; i++) { const a = (i / 10) * 6.28; mesh(G.cone, mat('#ffa81f', { glow: 0.4 }), { to: head, s: [0.09, 0.22, 0.06], p: [Math.sin(a) * hx * 1.2, Math.cos(a) * hy * 1.2, -0.08], r: [0, 0, -a] }); }
    if (extras.has('puffs')) for (const [x, y, r] of [[-0.42, -0.08, 0.3], [0.42, -0.08, 0.3], [-0.2, 0.26, 0.27], [0.24, 0.24, 0.26]]) ball(col, r, [x, y, -0.06], { to: head });
    if (extras.has('dropTip')) mesh(G.cone, mat(col), { to: head, s: [0.3, 0.5, 0.28], p: [0, hy * 1.02, 0] });
  }

  // ------------------------------------------------------------------ people
  _human(spec, sp, index, eyeCol) {
    const pick = (list, k) => list[Math.floor(hash(index * 3.1 + k + (spec.name || '').length) * list.length) % list.length];
    const skin = colour(spec.skin, pick(SKIN, 1)), hair = colour(spec.hair || sp.hair, pick(HAIR, 2));
    const shirt = colour(spec.color, pick(SHIRT, 3 + index)), pants = colour(spec.color2, sp.dress ? shirt.getStyle() : '#3a4a6b');
    const adult = !!sp.adult;
    const bx = adult ? 0.25 : 0.25, by = adult ? 0.34 : 0.27, bz = 0.19, leg = adult ? 0.4 : 0.24;
    const hx = adult ? 0.27 : 0.33, hy = adult ? 0.27 : 0.32, hz = adult ? 0.26 : 0.31;
    this.hipY = leg + 0.06; this.hip.position.y = this.hipY;
    const bodyC = by * 0.95;
    ball(shirt, [bx, by, bz], [0, bodyC, 0], { to: this.hip, hi: true });
    if (sp.dress || spec.dress) mesh(G.cone, mat(pants), { to: this.hip, s: [bx * 1.5, by * 1.3, bz * 1.6], p: [0, by * 0.42, 0] });
    for (const s of [-1, 1]) {
      const lg = group({ to: this.hip, p: [s * bx * 0.45, 0.06, 0] });
      mesh(capsule(0.075, leg), mat(sp.dress ? skin : pants), { to: lg });
      ball('#3b3b45', [0.09, 0.055, 0.14], [0, -leg - 0.01, 0.045], { to: lg });
      this.parts.legs.push({ g: lg, s });
      const sh = group({ to: this.hip, p: [s * bx * 0.92, bodyC + by * 0.55, 0] });
      const len = adult ? 0.36 : 0.26;
      mesh(capsule(0.055, len), mat(shirt), { to: sh });
      ball(skin, 0.07, [0, -len - 0.03, 0], { to: sh });
      this.parts.arms.push({ g: sh, s, rest: 0.22, restFwd: 0 });
    }
    this.neck = group({ to: this.hip, p: [0, bodyC + by * 0.82, 0] });
    this.head = group({ to: this.neck, p: [0, hy * 0.8, 0.01] });
    const head = this.head;
    ball(skin, [hx, hy, hz], [0, 0, 0], { to: head, hi: true });
    const onHead = (yaw, pitch, k = 1) => [hx * Math.sin(yaw) * Math.cos(pitch) * k, hy * Math.sin(pitch) * k, hz * Math.cos(yaw) * Math.cos(pitch) * k];
    for (const s of [-1, 1]) ball(skin, [0.04, 0.06, 0.04], [s * hx * 0.98, -hy * 0.05, 0], { to: head });
    ball(shade(skin, -0.1), [0.035, 0.03, 0.03], [0, -hy * 0.12, hz * 1.0], { to: head });
    this._mouthFace(head, [0, -hy * 0.44, hz * 0.9], 0.95, true);
    this._eyes(head, onHead, adult ? 0.062 : 0.085, 0.4, 0.1, eyeCol, null);
    for (const s of [-1, 1]) ball('#ff9bb0', [0.05, 0.032, 0.02], onHead(s * 0.72, -0.25, 0.97), { to: head, m: { alpha: 0.5 }, shadow: false, r: [0, s * 0.7, 0] });
    // hair
    const style = String(spec.hairStyle || sp.hairStyle || (adult ? 'short' : 'short')).toLowerCase();
    const hm = mat(hair, { rough: 0.8 });
    if (style !== 'bald') {
      mesh(G.half, hm, { to: head, s: [hx * 1.07, hy * 1.12, hz * 1.08], p: [0, hy * 0.02, -hz * 0.03], r: [-0.42, 0, 0] });
      if (style !== 'tuft') ball(hm, [hx * 0.5, hy * 0.2, hz * 0.3], [hx * 0.2, hy * 0.72, hz * 0.62], { to: head, r: [0.5, 0, -0.2] });
    } else for (const s of [-1, 1]) ball(hm, [0.07, 0.1, 0.12], [s * hx * 0.92, hy * 0.2, -hz * 0.3], { to: head });
    if (style === 'long') ball(hm, [hx * 1.0, hy * 1.2, hz * 0.55], [0, -hy * 0.42, -hz * 0.58], { to: head });
    if (style === 'ponytail') { ball(hm, 0.11, [0, hy * 0.3, -hz * 1.1], { to: head }); ball(hm, [0.08, 0.2, 0.08], [0, -hy * 0.2, -hz * 1.25], { to: head }); }
    if (style === 'pigtails') for (const s of [-1, 1]) { ball(hm, 0.12, [s * hx * 1.1, hy * 0.1, -hz * 0.25], { to: head }); ball(hm, [0.08, 0.14, 0.08], [s * hx * 1.18, -hy * 0.4, -hz * 0.25], { to: head }); }
    if (style === 'bun') ball(hm, 0.13, [0, hy * 1.08, -hz * 0.35], { to: head });
    if (style === 'tuft') ball(hm, [0.05, 0.1, 0.05], [0, hy * 1.08, 0], { to: head });
    if (style === 'curly') for (let i = 0; i < 12; i++) { const a = hash(i + 1) * 6.28, b = 0.35 + hash(i + 30) * 1.1; ball(hm, 0.11, [hx * Math.sin(a) * Math.cos(b), hy * Math.sin(b) * 1.02, -Math.abs(hz * Math.cos(a) * Math.cos(b)) * 0.9 + 0.05], { to: head }); }
    this.dims = { bx, by, bz, bodyC, hx, hy, hz };
  }

  // ------------------------------------------------------------------ robot
  _robot(col, glow, eyeCol) {
    const metal = mat(col, { rough: 0.35 }), dark = mat('#3b4452', { rough: 0.4 });
    this.hipY = 0.2; this.hip.position.y = this.hipY;
    mesh(G.cyl, metal, { to: this.hip, s: [0.3, 0.46, 0.26], p: [0, 0.3, 0] });
    ball(glow, 0.06, [0, 0.36, 0.25], { to: this.hip, m: { glow: 1.2 }, shadow: false });
    for (const s of [-1, 1]) {
      const lg = group({ to: this.hip, p: [s * 0.14, 0.08, 0] });
      mesh(G.cyl, dark, { to: lg, s: [0.06, 0.2, 0.06], p: [0, -0.08, 0] });
      ball(col, [0.11, 0.05, 0.15], [0, -0.17, 0.03], { to: lg });
      this.parts.legs.push({ g: lg, s });
      const sh = group({ to: this.hip, p: [s * 0.34, 0.44, 0] });
      mesh(G.cyl, dark, { to: sh, s: [0.045, 0.3, 0.045], p: [0, -0.15, 0] });
      ball(col, 0.075, [0, -0.32, 0], { to: sh });
      this.parts.arms.push({ g: sh, s, rest: 0.25, restFwd: 0 });
    }
    this.neck = group({ to: this.hip, p: [0, 0.56, 0] });
    this.head = group({ to: this.neck, p: [0, 0.24, 0] });
    const head = this.head;
    mesh(G.box, metal, { to: head, s: [0.56, 0.42, 0.42] });
    mesh(G.box, mat('#1c2330', { rough: 0.2 }), { to: head, s: [0.46, 0.3, 0.02], p: [0, 0, 0.215], shadow: false });
    mesh(G.cylLo, dark, { to: head, s: [0.015, 0.16, 0.015], p: [0, 0.29, 0] });
    ball(glow, 0.045, [0, 0.38, 0], { to: head, m: { glow: 1.4 } });
    for (const s of [-1, 1]) {
      mesh(G.cyl, dark, { to: head, s: [0.06, 0.05, 0.06], p: [s * 0.3, 0, 0], r: [0, 0, Math.PI / 2] });
      const g = group({ to: head, p: [s * 0.11, 0.035, 0.23] });
      const look = group({ to: g });
      ball(glow, [0.06, 0.06, 0.012], [0, 0, 0], { to: look, m: { glow: 1.3 }, shadow: false });
      this.parts.eyes.push({ g, look, s, e: 0.06 });
      const b = group({ to: head, p: [s * 0.11, 0.12, 0.23] });
      this.parts.brows.push({ g: b, s, y: 0.12 });
    }
    const g = group({ to: head, p: [0, -0.08, 0.23] });
    const bar = mesh(G.box, mat(glow, { glow: 1.3 }), { to: g, s: [0.16, 0.02, 0.01], shadow: false });
    this.mouth = { type: 'led', g, bar };
  }

  // ------------------------------------------------------------------ hats, glasses, capes...
  _wear(list) {
    const head = this.head;
    // the skull is the first shape added to the head: hats sit on it, not on ears or hair
    const skull = head.children.find((c) => c.isMesh) || head;
    const hx = Math.min(0.5, skull.scale.x || 0.35), hz = Math.min(0.45, skull.scale.z || 0.33), topY = Math.min(0.45, skull.scale.y || 0.33);
    const d = this.dims || { bx: this.sp.body[0], by: this.sp.body[1], bz: this.sp.body[2], bodyC: this.sp.body[1] * 0.92 };
    for (const raw of list) {
      const words = raw.split(/\s+/), item = words[words.length - 1], c = words.length > 1 ? colour(words.slice(0, -1).join(' '), '#e63946') : null;
      if (item === 'cap' || item === 'hat') {
        const col = c || colour('#e63946');
        mesh(G.half, mat(col), { to: head, s: [hx * 1.03, topY * 0.75, hz * 1.03], p: [0, topY * 0.38, 0] });
        mesh(G.cyl, mat(shade(col, -0.2)), { to: head, s: [hx * 0.72, 0.02, 0.22], p: [0, topY * 0.42, hz * 0.95] });
      } else if (item === 'helmet') {
        const col = c || colour('#ffd23f');
        mesh(G.half, mat(col, { rough: 0.3 }), { to: head, s: [hx * 1.1, topY * 0.85, hz * 1.1], p: [0, topY * 0.3, 0] });
        mesh(G.torus, mat(shade(col, -0.15)), { to: head, s: [hx * 1.08, hz * 1.08, 0.1], p: [0, topY * 0.32, 0], r: [Math.PI / 2, 0, 0] });
      } else if (item === 'crown') {
        mesh(G.cyl, mat('#f5c33b', { rough: 0.3 }), { to: head, s: [0.17, 0.09, 0.17], p: [0, topY + 0.02, 0] });
        for (let i = 0; i < 6; i++) { const a = (i / 6) * 6.28; mesh(G.cone, mat('#f5c33b', { rough: 0.3 }), { to: head, s: [0.04, 0.1, 0.04], p: [Math.sin(a) * 0.15, topY + 0.11, Math.cos(a) * 0.15] }); }
      } else if (item === 'tophat') {
        mesh(G.cyl, mat('#26282e'), { to: head, s: [0.26, 0.02, 0.26], p: [0, topY - 0.02, 0] });
        mesh(G.cyl, mat('#26282e'), { to: head, s: [0.16, 0.26, 0.16], p: [0, topY + 0.12, 0] });
      } else if (item === 'partyhat') {
        mesh(G.cone, mat(c || '#9b5de5'), { to: head, s: [0.14, 0.32, 0.14], p: [0, topY + 0.12, 0] });
        ball('#ffd23f', 0.04, [0, topY + 0.29, 0], { to: head });
      } else if (item === 'bow' || item === 'ribbon') {
        const col = c || colour('#ff5fa2'), g = group({ to: head, p: [hx * 0.45, topY - 0.02, hz * 0.2], r: [0, 0, -0.3] });
        for (const s of [-1, 1]) mesh(G.cone, mat(col), { to: g, s: [0.07, 0.13, 0.05], p: [s * 0.07, 0, 0], r: [0, 0, s * Math.PI / 2] });
        ball(col, 0.035, [0, 0, 0], { to: g });
      } else if (item === 'flower') {
        const g = group({ to: head, p: [hx * 0.5, topY - 0.05, hz * 0.25] });
        for (let i = 0; i < 5; i++) { const a = (i / 5) * 6.28; ball(c || '#ff8fc0', 0.035, [Math.sin(a) * 0.045, Math.cos(a) * 0.045, 0], { to: g }); }
        ball('#ffd23f', 0.03, [0, 0, 0.015], { to: g });
      } else if (item === 'glasses' || item === 'sunglasses') {
        const e = this.parts.eyes;
        for (const eye of e) { const r = mesh(G.ring, mat(c || '#26282e'), { to: eye.g.parent, s: eye.e * 1.45 }); r.position.copy(eye.g.position); r.rotation.copy(eye.g.rotation); r.translateZ(eye.e * 0.55); r.castShadow = false; }
      } else if (item === 'scarf') {
        const col = c || colour('#e63946');
        mesh(G.torus, mat(col), { to: this.neck, s: [0.2, 0.2, 0.3], p: [0, 0.02, 0], r: [Math.PI / 2, 0, 0] });
        ball(col, [0.05, 0.14, 0.03], [0.1, -0.12, 0.17], { to: this.neck });
      } else if (item === 'cape') {
        mesh(G.cone, mat(c || '#e63946', { side: true }), { to: this.hip, s: [d.bx * 1.25, d.by * 2.0, 0.05], p: [0, d.bodyC - d.by * 0.1, -d.bz * 0.95], r: [-0.15, 0, 0] });
      } else if (item === 'backpack' || item === 'bag') {
        mesh(G.box, mat(c || '#ff8c2b'), { to: this.hip, s: [d.bx * 1.1, d.by * 1.0, 0.16], p: [0, d.bodyC, -d.bz - 0.05] });
      } else if (item === 'vest' || item === 'jacket' || item === 'lifejacket') {
        ball(c || colour('#ff7a1a'), [d.bx * 1.07, d.by * 0.7, d.bz * 1.08], [0, d.bodyC + d.by * 0.08, 0], { to: this.hip });
      }
    }
  }

  // ------------------------------------------------------------------ pose
  apply(P) {
    this.root.visible = !!P.visible;
    if (!P.visible) return;
    this.root.position.set(P.x, P.y, P.z);
    this.root.rotation.y = P.yaw;
    this.root.scale.setScalar(this.size * P.scale);
    const sq = clamp(P.squash, 0.6, 1.5), side = 1 / Math.sqrt(sq);
    this.hip.position.y = this.hipY + P.bounce;
    this.hip.scale.set(side, sq, side);
    this.hip.rotation.set(P.lean, P.twist, P.sway);
    this.neck.rotation.set(P.headPitch, P.headYaw, P.headRoll);
    for (const a of this.parts.arms) {
      const [fwd, out] = a.s > 0 ? P.armR : P.armL;
      if (a.wing) a.g.rotation.set(fwd * 0.5, 0, a.s * (a.rest + Math.max(0, out) + P.flap * 1.1));
      else a.g.rotation.set(a.restFwd + fwd, 0, a.s * (a.rest + out));
    }
    for (const l of this.parts.legs) l.g.rotation.x = P.legSwing * l.s + P.legTuck;
    this.parts.tail.forEach((g, i) => { g.rotation.y = P.tail * (0.25 + i * 0.04) * Math.sin(P.t * 3.2 - i * 0.55 + this.seed * 6); });
    for (const e of this.parts.ears) { e.g.rotation.x = e.base.x + P.earLag; e.g.rotation.z = e.base.z + e.s * P.earOut; }
    for (const w of this.parts.wings) w.g.rotation.y = -w.s * (0.25 + 0.6 * (0.5 + 0.5 * Math.sin(P.t * 9 * w.k + this.seed * 5)) * (0.4 + 0.6 * P.wingAmp));
    if (this.trunk) this.trunk.forEach((g, i) => { if (i) g.rotation.x = 0.16 + 0.05 * Math.sin(P.t * 1.7 + i * 0.6) - P.mouthOpen * 0.05; });
    const closed = clamp(P.blink);
    for (const e of this.parts.eyes) {
      e.g.scale.set(P.eyeScale, P.eyeScale * lerp(1, 0.08, closed), 1);
      e.look.position.set(clamp(P.pupilX, -1, 1) * e.e * 0.3, clamp(P.pupilY, -1, 1) * e.e * 0.3, 0);
    }
    for (const b of this.parts.brows) { b.g.position.y = b.y + P.browRaise * 0.035; b.g.rotation.z = -b.s * P.browTilt * 0.5; }
    const m = this.mouth, open = clamp(P.mouthOpen), wide = clamp(P.mouthWide, -1, 1);
    if (!m) return;
    if (m.type === 'face') {
      const w = 1 + 0.25 * wide;
      m.line.visible = open < 0.09;
      m.line.scale.set(0.075 * m.w * w, -0.05 * P.smile || 0.004, 0.06);
      m.cav.visible = open >= 0.09;
      m.cav.scale.set(0.068 * m.w * w, 0.012 + 0.075 * open * (wide < 0 ? 1.15 : 1), 0.022);
      m.cav.position.y = -0.012 - 0.03 * open;
      m.tongue.visible = open > 0.3;
      m.tongue.position.y = -0.03 - 0.07 * open;
      if (m.top) { m.top.visible = open > 0.22; m.top.position.y = 0.045 * open - 0.008; }
    } else if (m.type === 'jaw') m.jaw.rotation.x = open * m.k + 0.03;
    else if (m.type === 'beak') { m.lo.rotation.x = open * 0.6; m.up.rotation.x = -open * 0.14; }
    else if (m.type === 'led') m.bar.scale.set(0.16 * (1 + 0.3 * wide), 0.02 + 0.09 * open, 0.01);
  }
}

// ---------------------------------------------------------------------- animation
const EMO = {
  neutral: { smile: 0.5, brow: 0, tilt: 0, eye: 1, open: 0 },
  happy: { smile: 1, brow: 0.35, tilt: 0, eye: 1, open: 0 },
  excited: { smile: 1, brow: 0.7, tilt: 0, eye: 1.08, open: 0.22 },
  proud: { smile: 0.9, brow: 0.2, tilt: -0.1, eye: 0.95, open: 0 },
  love: { smile: 1, brow: 0.4, tilt: 0.2, eye: 1.05, open: 0 },
  laughing: { smile: 1, brow: 0.5, tilt: 0, eye: 0.4, open: 0.55 },
  sad: { smile: -0.9, brow: -0.2, tilt: 0.6, eye: 0.95, open: 0 },
  worried: { smile: -0.5, brow: 0.3, tilt: 0.55, eye: 1.05, open: 0.08 },
  surprised: { smile: 0, brow: 1, tilt: 0, eye: 1.22, open: 0.45 },
  scared: { smile: -0.5, brow: 0.7, tilt: 0.6, eye: 1.2, open: 0.3 },
  angry: { smile: -0.6, brow: -0.5, tilt: -0.75, eye: 0.95, open: 0 },
  curious: { smile: 0.3, brow: 0.6, tilt: 0, eye: 1.08, open: 0 },
  thinking: { smile: 0.1, brow: 0.4, tilt: 0.2, eye: 1, open: 0 },
  sleepy: { smile: 0.2, brow: -0.3, tilt: 0.2, eye: 0.55, open: 0 },
  brave: { smile: 0.7, brow: -0.1, tilt: -0.35, eye: 1, open: 0 },
};
export const EMOTIONS = Object.keys(EMO);
export const ACTIONS = ['jump', 'hop', 'cheer', 'wave', 'dance', 'nod', 'shake', 'look_up', 'look_down', 'look_around', 'point',
  'point_up', 'think', 'sad', 'scared', 'laugh', 'surprised', 'spin', 'clap', 'bow', 'wiggle', 'run', 'shiver', 'hold',
  'eat', 'push', 'swim', 'dig', 'sleep', 'fly_loop', 'stomp', 'sing'];

export function posAt(tracks, t) {
  const k = tracks.pos || [];
  if (!k.length) return { x: 0, z: 0, air: 0, vx: 0, vz: 0, dist: 0, moving: 0 };
  if (t <= k[0].t) return { x: k[0].x, z: k[0].z, air: k[0].air || 0, vx: 0, vz: 0, dist: 0, moving: 0 };
  let dist = 0;
  for (let i = 0; i < k.length - 1; i++) {
    const a = k[i], b = k[i + 1], seg = Math.hypot(b.x - a.x, b.z - a.z);
    if (t < b.t) {
      if (b.cut) return { x: a.x, z: a.z, air: a.air || 0, vx: 0, vz: 0, dist, moving: 0 };
      const u = (t - a.t) / Math.max(1e-3, b.t - a.t), e = smooth(u);
      return { x: lerp(a.x, b.x, e), z: lerp(a.z, b.z, e), air: lerp(a.air || 0, b.air || 0, e) + (seg > 2 && (a.air || b.air) ? bell(u) * 0.5 : 0),
               vx: b.x - a.x, vz: b.z - a.z, dist: dist + seg * e, moving: seg > 0.05 ? Math.min(1, bell(u) * 2.2) : 0 };
    }
    if (!b.cut) dist += seg;
  }
  const l = k[k.length - 1];
  return { x: l.x, z: l.z, air: l.air || 0, vx: 0, vz: 0, dist, moving: 0 };
}
const active = (spans, t) => { for (const s of spans || []) if (t >= s.t0 && t < s.t1) return s; return null; };
const angDiff = (a, b) => { let d = a - b; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI; return d; };

// The whole pose of one character at time t. Nothing is remembered between frames, so any frame
// can be drawn on its own (several workers draw different parts of the video at the same time).
export function poseAt(ch, tracks, t, ctx) {
  const seed = ch.seed, ph = seed * 6.28;
  const P = { t, visible: !!active(tracks.on, t), x: 0, y: 0, z: 0, yaw: 0, scale: 1, bounce: 0, squash: 1, lean: 0, twist: 0, sway: 0,
    headPitch: 0, headYaw: 0, headRoll: 0, armL: [0, 0], armR: [0, 0], legSwing: 0, legTuck: 0, tail: 0.6, flap: 0, wingAmp: 0.3,
    earLag: 0, earOut: 0, blink: 0, pupilX: 0, pupilY: 0, eyeScale: 1, browRaise: 0, browTilt: 0, mouthOpen: 0, mouthWide: 0, smile: 0.5 };
  if (!P.visible) return P;
  const p = posAt(tracks, t);
  P.x = p.x; P.z = p.z;
  const flying = ch.fly || p.air > 0.05 || ctx.float;
  let air = p.air + (ctx.float ? 0.35 + (ch.fly ? 0.3 : 0) : 0);
  // facing: the audience, turned a little toward the middle of the stage; the way it walks while moving
  let yaw = clamp(-p.x * 0.11, -0.38, 0.38);
  if (p.moving > 0) yaw = lerp(yaw, Math.atan2(p.vx, p.vz + 0.0001) * 0.82, p.moving);
  // appear / leave with a little pop
  const on = active(tracks.on, t);
  P.scale = on.pop ? clamp(Math.min((t - on.t0) / 0.3, 1)) * (1 + 0.12 * bell(clamp((t - on.t0) / 0.45))) : 1;
  // breathing, weight shift
  P.squash = 1 + 0.014 * Math.sin(t * 2.3 + ph);
  P.sway = 0.012 * Math.sin(t * 1.1 + ph);
  P.headRoll = 0.02 * Math.sin(t * 0.9 + ph * 2);
  // blinking
  const period = 2.7 + 2.1 * seed, bp = (t + 9 * seed) % period;
  P.blink = bp < 0.15 ? bell(bp / 0.15) : 0;
  // walking / flying
  if (p.moving > 0 && !flying) {
    const w = p.moving, c = p.dist * 9.5;
    P.legSwing = Math.sin(c) * 0.75 * w;
    P.bounce += Math.abs(Math.sin(c)) * 0.05 * w;
    P.armL[0] += Math.sin(c) * 0.6 * w; P.armR[0] -= Math.sin(c) * 0.6 * w;
    P.sway += Math.sin(c) * 0.05 * w; P.lean += 0.08 * w;
  }
  if (flying) {
    P.flap = Math.sin(t * 22 + ph); P.wingAmp = 1;
    air += 0.07 * Math.sin(t * 3.1 + ph);
    P.legTuck = 0.7; P.lean += 0.12 + 0.3 * p.moving;
    if (!ch.parts.arms.some((a) => a.wing) && !ch.parts.wings.length) { P.armL[1] += 0.5 + 0.25 * Math.sin(t * 3.2 + ph); P.armR[1] += 0.5 - 0.25 * Math.sin(t * 3.2 + ph); P.legSwing = 0.35 * Math.sin(t * 3.4); P.legTuck = 0.2; }
  }
  // feelings
  const E = { ...EMO.neutral };
  for (const s of tracks.emo || []) {
    const w = env(t, s.t0 - 0.12, s.t1 + 0.12, 0.25), e = EMO[s.name];
    if (w > 0 && e) for (const k in E) E[k] += (e[k] - EMO.neutral[k]) * w;
    if (w > 0 && (s.name === 'scared' || s.name === 'worried')) P.x += Math.sin(t * 46) * 0.008 * w;
    if (w > 0 && s.name === 'sad') { P.headPitch += 0.22 * w; P.earLag += 0.25 * w; P.tail *= 1 - 0.8 * w; }
    if (w > 0 && (s.name === 'excited' || s.name === 'happy')) { P.tail += 1.2 * w; P.bounce += 0.012 * w * Math.abs(Math.sin(t * 5 + ph)); }
  }
  P.smile = E.smile; P.browRaise = E.brow; P.browTilt = E.tilt; P.eyeScale = E.eye; P.mouthOpen = E.open * 0.6;
  if (E.open > 0.3) P.mouthWide = -0.6;
  // looking
  const look = active(tracks.look, t);
  let target = null;
  if (look && look.to === 'up') { P.headPitch -= 0.42; P.pupilY += 0.6; }
  else if (look && look.to === 'down') { P.headPitch += 0.3; P.pupilY -= 0.5; }
  else if (look && ctx.where[look.to]) target = ctx.where[look.to];
  if (target) {
    const want = Math.atan2(target.x - p.x, (target.z - p.z) + 0.6);     // a little toward the audience, never a full profile
    const d = clamp(angDiff(want, yaw), -1.1, 1.1), w = env(t, look.t0 - 0.1, look.t1 + 0.1, 0.3);
    yaw += d * 0.24 * w; P.headYaw += d * 0.36 * w; P.pupilX += clamp(d, -1, 1) * 0.7 * w;
  }
  // speaking: the mouth follows the voice; head and hands move with the loudness
  const talk = active(tracks.talk, t);
  if (talk && ctx.mouth) {
    const f = t * ctx.fps, i = Math.floor(f), u = f - i, M = ctx.mouth;
    const at = (arr) => lerp(arr[Math.min(i, arr.length - 1)] || 0, arr[Math.min(i + 1, arr.length - 1)] || 0, u);
    const open = at(M.open), e = at(M.energy), w = env(t, talk.t0, talk.t1, 0.12);
    P.mouthOpen = Math.max(P.mouthOpen * (1 - w), open); P.mouthWide = at(M.wide);
    P.headPitch += (-0.05 * e + 0.035 * Math.sin(t * 5.3 + ph)) * w;
    P.headRoll += 0.035 * Math.sin(t * 2.1 + ph) * w;
    P.bounce += 0.012 * e * w; P.browRaise += 0.25 * e * w;
    const g = Math.floor(hash(talk.t0 * 3.7 + seed * 11) * 4), beat = 0.5 + 0.5 * Math.sin(t * 3.4 + ph);
    if (g === 0 || g === 1) { P.armR[1] += (0.35 + 0.45 * beat * e) * w; P.armR[0] += (-0.55 - 0.3 * e) * w; }
    if (g === 1 || g === 2) { P.armL[1] += (0.35 + 0.45 * (1 - beat) * e) * w; P.armL[0] += (-0.55 - 0.3 * e) * w; }
    if (g === 3) { P.twist += 0.06 * Math.sin(t * 2.6) * w; P.armR[0] += -0.25 * e * w; P.armL[0] += -0.25 * e * w; }
  }
  // actions
  for (const a of tracks.acts || []) {
    if (t < a.t0 || t > a.t1) continue;
    const u = (t - a.t0) / Math.max(1e-3, a.t1 - a.t0), w = env(t, a.t0, a.t1, 0.22), dur = a.t1 - a.t0;
    const both = (fwd, out) => { P.armL[0] += fwd; P.armR[0] += fwd; P.armL[1] += out; P.armR[1] += out; };
    const hops = (h, every) => { const n = Math.max(1, Math.round(dur / every)), v = (u * n) % 1; air += h * 4 * v * (1 - v) * w; P.squash *= 1 + 0.07 * (0.5 - Math.abs(v - 0.5)) * w - 0.05 * (v < 0.12 || v > 0.88 ? w : 0); };
    switch (a.name) {
      case 'jump': {
        const A = 0.2, B = 0.84;
        if (u < A) P.squash *= 1 - 0.22 * bell(u / A);
        else if (u < B) { const v = (u - A) / (B - A); air += 0.6 * 4 * v * (1 - v); P.squash *= 1 + 0.1 * bell(v); both(0, 1.5 * bell(v)); P.legTuck += 0.4 * bell(v); }
        else P.squash *= 1 - 0.2 * bell((u - B) / (1 - B));
        break; }
      case 'hop': hops(0.2, 0.42); break;
      case 'cheer': hops(0.16, 0.45); both(-0.15 * w, 2.25 * w); P.headPitch -= 0.14 * w; P.smile = lerp(P.smile, 1, w); break;
      case 'wave': P.armR[1] += (2.15 + 0.32 * Math.sin(t * 10.5)) * w; P.armR[0] -= 0.1 * w; P.headRoll += 0.08 * w; break;
      case 'sing':
      case 'dance': { const s = Math.sin(t * 6.3); P.sway += 0.15 * s * w; P.bounce += 0.06 * Math.abs(s) * w; P.twist += 0.28 * Math.sin(t * 3.15) * w; P.armL[1] += (1.0 + 0.8 * s) * w; P.armR[1] += (1.0 - 0.8 * s) * w; P.headRoll += 0.1 * s * w; break; }
      case 'nod': P.headPitch += 0.24 * Math.sin(u * Math.PI * 2 * Math.max(2, Math.round(dur * 1.6))) * w; break;
      case 'shake': P.headYaw += 0.45 * Math.sin(u * Math.PI * 2 * Math.max(2, Math.round(dur * 1.8))) * w; break;
      case 'look_up': P.headPitch -= 0.3 * w; P.pupilY += 0.75 * w; break;
      case 'look_down': P.headPitch += 0.38 * w; P.pupilY -= 0.5 * w; break;
      case 'look_around': P.headYaw += 0.7 * Math.sin(u * Math.PI * 2) * w; P.pupilX += 0.6 * Math.sin(u * Math.PI * 2) * w; break;
      case 'point': P.armR[0] -= 1.35 * w; P.armR[1] += 0.2 * w; P.lean += 0.05 * w; break;
      case 'point_up': P.armR[1] += 2.5 * w; P.armR[0] -= 0.2 * w; P.headPitch -= 0.3 * w; P.pupilY += 0.5 * w; break;
      case 'hold': P.armR[1] += 1.35 * w; P.armR[0] -= 0.5 * w; break;
      case 'think': P.armR[0] -= 2.1 * w; P.armR[1] -= 0.28 * w; P.headRoll += 0.14 * w; P.pupilY += 0.5 * w; P.pupilX += 0.4 * w; break;
      case 'sad': P.headPitch += 0.36 * w; P.lean += 0.13 * w; P.squash *= 1 - 0.04 * w; both(0.15 * w, -0.12 * w); break;
      case 'shiver': P.x += Math.sin(t * 48) * 0.012 * w; both(-1.2 * w, -0.3 * w); break;
      case 'scared': P.x += Math.sin(t * 48) * 0.012 * w; both(-1.9 * w, 0.45 * w); P.lean -= 0.12 * w; break;
      case 'laugh': P.bounce += Math.sin(t * 15) * 0.024 * w; P.headPitch -= 0.2 * w; P.blink = Math.max(P.blink, 0.75 * w); P.mouthOpen = Math.max(P.mouthOpen, 0.55 * w); P.smile = 1; break;
      case 'surprised': if (u < 0.3) air += 0.14 * bell(u / 0.3); both(0, 0.95 * w); P.lean -= 0.1 * w; break;
      case 'spin': yaw += smooth(u) * Math.PI * 2; break;
      case 'clap': both(-1.25 * w, (-0.32 + 0.4 * Math.abs(Math.sin(t * 11))) * w); break;
      case 'bow': P.lean += 0.7 * bell(u); P.headPitch += 0.2 * bell(u); break;
      case 'wiggle': P.twist += Math.sin(t * 12) * 0.18 * w; P.tail += 2 * w; break;
      case 'stomp': P.legSwing += Math.sin(t * 9) * 0.5 * w; P.bounce += Math.abs(Math.sin(t * 9)) * 0.03 * w; break;
      case 'run': P.legSwing += Math.sin(t * 15) * 0.8 * w; P.bounce += Math.abs(Math.sin(t * 15)) * 0.05 * w; P.armL[0] += Math.sin(t * 15) * 0.7 * w; P.armR[0] -= Math.sin(t * 15) * 0.7 * w; P.lean += 0.14 * w; break;
      case 'eat': P.armR[0] -= (1.9 + 0.2 * Math.sin(t * 8)) * w; P.armR[1] -= 0.3 * w; P.headPitch += 0.1 * Math.sin(t * 8) * w; P.mouthOpen = Math.max(P.mouthOpen, (0.3 + 0.3 * Math.sin(t * 8)) * w); break;
      case 'push': both(-1.3 * w, -0.1 * w); P.lean += 0.2 * w; break;
      case 'swim': P.armL[0] += (-1.0 + Math.sin(t * 5)) * w; P.armR[0] += (-1.0 - Math.sin(t * 5)) * w; P.lean += 0.25 * w; break;
      case 'dig': both((-1.0 + 0.5 * Math.sin(t * 9)) * w, 0); P.lean += 0.3 * w; break;
      case 'sleep': P.headPitch += 0.4 * w; P.blink = Math.max(P.blink, w); P.squash *= 1 + 0.03 * Math.sin(t * 1.5) * w; break;
      case 'fly_loop': air += (0.35 * Math.sin(u * Math.PI * 2) + 0.35) * w; P.x += 0.5 * Math.sin(u * Math.PI * 2) * w; P.z += 0.3 * (Math.cos(u * Math.PI * 2) - 1) * w; break;
    }
  }
  // ears and tail follow the head a moment later
  P.earLag += 0.1 * Math.sin((t - 0.09) * 5.3 + ph) * (talk ? 0.6 : 0.15) + P.bounce * 1.5;
  P.y = Math.max(0, air) + (ctx.groundY || 0);
  P.yaw = yaw;
  return P;
}
