// The miner and the guardians: same characters and colours as the pixel sprites, now with volume.
import * as T from "three";
import { across, type Look as GuardianLook, type Scene } from "../types";
import { clamp, ease, loose, noise3, worldX, worldY, worldZ } from "./kit";
import { COLOR, type Look } from "./look";

const group = (parent: T.Object3D, x = 0, y = 0, z = 0): T.Group => {
  const g = new T.Group();
  g.position.set(x, y, z);
  parent.add(g);
  return g;
};
const part = (parent: T.Object3D, shape: T.BufferGeometry, material: T.Material, x = 0, y = 0, z = 0): T.Mesh => {
  const m = new T.Mesh(shape, material);
  m.position.set(x, y, z);
  m.castShadow = true;
  parent.add(m);
  return m;
};

// ── Miner ───────────────────────────────────────────────────────────────────

const limb = (r: number, length: number): T.BufferGeometry => new T.CapsuleGeometry(r, length, 6, 12).translate(0, -length / 2, 0);

export type MinerMood = "Working" | "Dying" | "Leaving";

export const createMiner = (parent: T.Object3D, look: Look) => {
  const cloth = (color: number) => look.standard({ color, roughness: 0.85 });
  const [shirt, overalls, skin, leather, dark] = [cloth(0x3a7bd5), cloth(0x2b3a55), cloth(0xf2c094), cloth(0x6b4424), cloth(0x181414)];
  const helmetPaint = look.standard({ color: 0xffd23f, roughness: 0.32, metalness: 0.1 });

  const root = group(parent);
  const body = group(root);
  const hips = group(body, 0, 0.74);
  const [legL, legR] = [group(hips, -0.15, 0), group(hips, 0.15, 0)];
  [legL, legR].forEach((leg) => {
    part(leg, limb(0.135, 0.42), overalls);
    part(leg, new T.BoxGeometry(0.23, 0.2, 0.36).translate(0, 0, 0.05), leather, 0, -0.64);
  });
  const chest = group(hips, 0, 0.06);
  part(chest, new T.CapsuleGeometry(0.27, 0.24, 8, 18).scale(1.12, 1, 0.86), shirt, 0, 0.3);
  part(chest, new T.CapsuleGeometry(0.28, 0.06, 8, 18).scale(1.12, 1, 0.88), overalls, 0, 0.13);
  part(chest, new T.BoxGeometry(0.3, 0.26, 0.1), overalls, 0, 0.36, 0.2);
  part(chest, new T.TorusGeometry(0.29, 0.035, 8, 24).rotateX(Math.PI / 2).scale(1.12, 1, 0.9), leather, 0, 0.06);
  // The air tank on the back. Its gauge shows how much is left.
  const gauge = look.light(0x40e0ff, 3);
  part(chest, new T.CapsuleGeometry(0.13, 0.34, 6, 14), look.metal(0x5fb0b8, 0.3, 0.8), 0, 0.34, -0.33);
  part(chest, new T.CylinderGeometry(0.135, 0.135, 0.06, 14), gauge, 0, 0.42, -0.33);
  part(chest, new T.TorusGeometry(0.2, 0.03, 8, 16, Math.PI).rotateY(Math.PI / 2), dark, 0.16, 0.52, -0.14);

  const [armL, armR] = [group(chest, -0.35, 0.46), group(chest, 0.35, 0.46)];
  [armL, armR].forEach((arm) => {
    part(arm, limb(0.1, 0.34), shirt);
    part(arm, new T.SphereGeometry(0.125, 12, 10), leather, 0, -0.47);
  });

  const head = group(chest, 0, 0.78);
  part(head, new T.SphereGeometry(0.27, 20, 16).scale(1, 0.95, 0.95), skin);
  part(head, new T.SphereGeometry(0.065, 10, 8), skin, 0, -0.02, 0.27);
  part(head, new T.CapsuleGeometry(0.05, 0.17, 4, 8).rotateZ(Math.PI / 2), leather, 0, -0.105, 0.235);
  [-0.095, 0.095].forEach((x) => part(head, new T.SphereGeometry(0.032, 8, 8), dark, x, 0.045, 0.245));
  const helmet = group(head, 0, 0.09);
  part(helmet, new T.SphereGeometry(0.33, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2), helmetPaint);
  part(helmet, new T.CylinderGeometry(0.4, 0.42, 0.045, 24).scale(1, 1, 1.08), helmetPaint, 0, 0, 0.03);
  part(helmet, new T.BoxGeometry(0.07, 0.07, 0.56), helmetPaint, 0, 0.29, 0);
  part(helmet, new T.CylinderGeometry(0.1, 0.12, 0.12, 14).rotateX(Math.PI / 2), dark, 0, 0.14, 0.32);
  part(helmet, new T.CircleGeometry(0.09, 16), look.light(COLOR.lamp, 7), 0, 0.14, 0.385);
  const halo = new T.Sprite(look.halo(0xffe9b8, 0.75));
  halo.scale.setScalar(1.3);
  halo.position.set(0, 0.14, 0.45);
  helmet.add(halo);
  const beam = new T.SpotLight(0xffe6b0, 0, 11, 0.5, 0.7, 1.1);
  // Ahead of the brim, or the helmet would catch the full force of it.
  beam.position.set(0, 0.2, 0.75);
  beam.target.position.set(0, -0.5, 4);
  helmet.add(beam, beam.target);

  // A little light of their own, so the miner stands out against the rock.
  const own = new T.PointLight(0xfff0d8, 0, 4.5, 1.4);
  own.position.set(0.3, 1.7, 1.5);
  root.add(own);

  // Dynamite in hand, while carrying it.
  const load = group(chest, 0, 0.16, 0.42);
  load.add(dynamite(look));
  load.visible = false;

  const pose = { heading: 1.1, stride: 0, lean: 0, squash: 0, leg: 0, arm: 0, spread: 0, fallen: 0 };
  let last = { x: 0, y: 0, depth: 0 };

  return {
    root,
    /** Where the head is, for things that should follow the miner. */
    update: (s: Scene, mood: MinerMood, dt: number, time: number): void => {
      const p = s.player;
      const [dx, dy, dz] = [p.x - last.x, p.y - last.y, p.depth - last.depth];
      last = p;
      const far = Math.abs(dx) > 16 || Math.abs(dy) > 24;
      const air = p.pose === "Air";
      const walking = p.pose === "Walk" && dx !== 0 && !far;
      root.position.set(worldX(p.x) + 0.5, worldY(p.y + 16), worldZ(p.depth));

      // Three-quarter view, turning into the screen on the way in and out of it on the way out.
      const side = p.facing === "Right" ? 1 : -1;
      const inward = far ? 0 : clamp(dz, -1, 1);
      pose.heading = ease(pose.heading, side * (1.08 + inward * 0.75), far ? 1000 : 13, dt);
      pose.stride += walking ? Math.abs(dx) * 0.29 : 0;
      const swing = walking ? Math.sin(pose.stride) : 0;
      const landing = !air && dy > 1 && !far;
      pose.squash = landing ? 1 : ease(pose.squash, 0, 9, dt);
      const rising = air && dy < 0;
      pose.leg = ease(pose.leg, air ? (rising ? 0.75 : 0.35) : swing * 0.85, 22, dt);
      pose.arm = ease(pose.arm, air ? (rising ? -2.5 : -2.0) : -swing * 0.7, 18, dt);
      pose.spread = ease(pose.spread, air && !rising ? 0.85 : 0.12, 12, dt);
      pose.lean = ease(pose.lean, walking ? 0.14 : 0, 10, dt);
      pose.fallen = ease(pose.fallen, mood === "Dying" ? 1 : 0, mood === "Dying" ? 7 : 1000, dt);

      body.rotation.set(0, pose.heading, 0);
      const breath = Math.sin(time * 2.4) * (walking || air ? 0 : 0.012);
      const bob = walking ? Math.abs(Math.cos(pose.stride)) * 0.05 : 0;
      hips.position.y = 0.74 + bob - pose.squash * 0.16;
      hips.scale.set(1 + pose.squash * 0.12, 1 - pose.squash * 0.14, 1 + pose.squash * 0.12);
      chest.rotation.x = pose.lean;
      chest.scale.setScalar(1 + breath);
      head.rotation.x = -pose.lean + (air ? (rising ? -0.25 : 0.25) : Math.sin(time * 0.9) * 0.03);
      legL.rotation.x = -pose.leg;
      legR.rotation.x = air ? pose.leg * 0.7 : pose.leg;

      const carrying = s.charges.some((c) => c.kind === "Carried");
      load.visible = carrying;
      armL.rotation.set(carrying ? -1.15 : pose.arm, 0, carrying ? 0.35 : -pose.spread);
      armR.rotation.set(carrying ? -1.15 : air ? pose.arm * 0.92 : -pose.arm, 0, carrying ? -0.35 : pose.spread);

      root.rotation.z = -side * pose.fallen * 1.45;
      root.position.y += pose.fallen * 0.22;
      root.visible = mood !== "Dying" || pose.fallen < 0.9 || Math.floor(time * 14) % 2 === 0;

      const frac = s.airMax > 0 ? s.air / s.airMax : 0;
      gauge.emissive.setHex(frac < 0.2 ? 0xff4040 : frac < 0.5 ? 0xffb040 : 0x40e0ff);
      beam.intensity = mood === "Dying" ? 0 : 30;
      own.intensity = 9;
    },
  };
};
export type Miner = ReturnType<typeof createMiner>;

/** Three sticks, tape and a fuse. */
export const dynamite = (look: Look): T.Group => {
  const g = new T.Group();
  const red = look.standard({ color: 0xd8261c, roughness: 0.55, emissive: 0xd8261c, emissiveIntensity: 0.28 });
  ([[-0.12, 0], [0.12, 0], [0, 0.19]] as const).forEach(([x, y]) => part(g, new T.CylinderGeometry(0.105, 0.105, 0.62, 12).rotateX(Math.PI / 2), red, x, y));
  part(g, new T.BoxGeometry(0.5, 0.13, 0.13), look.standard({ color: 0x1b1714, roughness: 0.6 }), 0, 0.02);
  part(g, new T.TorusGeometry(0.13, 0.018, 6, 12, 2.4), look.standard({ color: 0xe8d9b0 }), 0.05, 0.3, 0.16);
  g.scale.setScalar(0.82);
  return g;
};

// ── Guardians ───────────────────────────────────────────────────────────────

type Guardian = Scene["guardians"][number];
type Puppet = { readonly root: T.Group; readonly update: (g: Guardian, time: number, dt: number) => void };

const rockling = (parent: T.Object3D, look: Look): Puppet => {
  const root = group(parent);
  const body = group(root, 0, 0.42);
  const stone = look.standard({ color: 0x9c7e66, roughness: 0.95, flatShading: true });
  const shell = loose(new T.IcosahedronGeometry(0.44, 2));
  const p = shell.getAttribute("position");
  for (let i = 0; i < p.count; i++) {
    const v = new T.Vector3().fromBufferAttribute(p, i);
    v.multiplyScalar(0.86 + noise3(v.x * 4 + 5, v.y * 4, v.z * 4) * 0.34);
    p.setXYZ(i, v.x, v.y * 0.86, v.z);
  }
  shell.computeVertexNormals();
  part(body, shell, stone);
  part(body, new T.BoxGeometry(0.5, 0.09, 0.2), stone, 0, 0.16, 0.36).rotation.x = 0.4;
  [-0.13, 0.13].forEach((x) => part(body, new T.SphereGeometry(0.07, 10, 8), look.light(0xff2a1a, 3), x, 0.04, 0.4));
  const feet = [-0.26, 0.26].flatMap((x) => [-0.2, 0.2].map((z) => part(root, new T.CylinderGeometry(0.1, 0.13, 0.24, 7), stone, x, 0.12, z)));
  let heading = 0;
  return {
    root,
    update: (g, time, dt) => {
      heading = ease(heading, g.facing === "Right" ? 1.05 : -1.05, 8, dt);
      root.rotation.y = heading;
      body.position.y = 0.44 + Math.abs(Math.sin(g.x * 0.55)) * 0.07;
      body.rotation.z = Math.sin(g.x * 0.55) * 0.12;
      feet.forEach((f, i) => (f.position.y = 0.12 + Math.max(0, Math.sin(g.x * 0.55 + (i % 3 === 0 ? 0 : Math.PI))) * 0.12));
    },
  };
};

const drillbot = (parent: T.Object3D, look: Look): Puppet => {
  const root = group(parent);
  const [armour, joint] = [look.metal(0xb9c8da, 0.42, 0.4), look.dark];
  const trunk = group(root, 0, 0.62);
  part(trunk, new T.CapsuleGeometry(0.33, 0.26, 6, 18).scale(1.1, 1, 0.9), armour, 0, 0.36);
  part(trunk, new T.TorusGeometry(0.35, 0.05, 8, 22).rotateX(Math.PI / 2), look.hazard, 0, 0.18);
  [-1, 1].forEach((s) => {
    part(trunk, new T.SphereGeometry(0.13, 12, 10), joint, s * 0.42, 0.52);
    part(trunk, new T.CapsuleGeometry(0.09, 0.3, 4, 10), armour, s * 0.47, 0.24, 0.06);
  });
  const head = group(trunk, 0, 0.92);
  part(head, new T.BoxGeometry(0.62, 0.36, 0.46), armour);
  part(head, new T.BoxGeometry(0.5, 0.13, 0.06), look.light(0x3fe8ff, 2.4), 0, 0.02, 0.22);
  part(head, new T.CylinderGeometry(0.018, 0.018, 0.2, 6), joint, 0, 0.26);
  const bulb = look.light(0xff4d6d, 3);
  part(head, new T.SphereGeometry(0.055, 10, 8), bulb, 0, 0.38);
  const drill = group(root, 0, 0.42);
  part(drill, new T.ConeGeometry(0.3, 0.62, 18).rotateX(Math.PI), look.steel, 0, -0.08);
  // A screw thread around the cone.
  const thread = new T.CatmullRomCurve3([...Array(40).keys()].map((i) => {
    const [t, a] = [i / 39, i * 0.55];
    return new T.Vector3(Math.cos(a) * 0.31 * (1 - t), 0.22 - t * 0.6, Math.sin(a) * 0.31 * (1 - t));
  }));
  part(drill, new T.TubeGeometry(thread, 90, 0.03, 5), joint);
  let heading = 0;
  return {
    root,
    update: (g, time, dt) => {
      heading = ease(heading, g.facing === "Right" ? 0.95 : -0.95, 6, dt);
      trunk.rotation.y = heading;
      trunk.position.y = 0.62 + Math.sin(time * 9) * 0.018;
      head.rotation.y = Math.sin(time * 1.3) * 0.22;
      drill.rotation.y = -time * 13;
      bulb.emissiveIntensity = Math.sin(time * 7) > 0 ? 3.5 : 0.6;
    },
  };
};

const lampmoth = (parent: T.Object3D, look: Look): Puppet => {
  const root = group(parent);
  const body = group(root, 0, 0.5);
  part(body, new T.CapsuleGeometry(0.1, 0.24, 6, 12), look.light(0xffd84a, 3.4));
  part(body, new T.SphereGeometry(0.11, 12, 10), look.standard({ color: 0x5a4a7a, roughness: 0.8 }), 0, 0.24);
  [-1, 1].forEach((s) => {
    const feeler = part(body, new T.CylinderGeometry(0.01, 0.01, 0.22, 5), look.dark, s * 0.07, 0.39);
    feeler.rotation.z = -s * 0.5;
  });
  const wing = new T.Shape();
  wing.moveTo(0, 0.1).bezierCurveTo(0.2, 0.55, 0.62, 0.5, 0.56, 0.12).bezierCurveTo(0.54, -0.02, 0.4, -0.04, 0.34, -0.06).bezierCurveTo(0.5, -0.3, 0.2, -0.46, 0, -0.1);
  const silk = look.standard({ color: 0xd9c7ff, emissive: 0xb090ff, emissiveIntensity: 0.55, transparent: true, opacity: 0.85, side: T.DoubleSide, roughness: 0.5 });
  const wings = [-1, 1].map((s) => {
    const hinge = group(body, s * 0.07, 0.02);
    part(hinge, new T.ShapeGeometry(wing, 10).scale(s, 1, 1), silk);
    return { hinge, s };
  });
  const halo = new T.Sprite(look.halo(0xffc850, 0.55));
  halo.scale.setScalar(2.6);
  body.add(halo);
  body.add(new T.PointLight(0xffc860, 7, 5, 1.6));
  return {
    root,
    update: (_g, time) => {
      const flap = Math.sin(time * 26) * 0.95;
      wings.forEach(({ hinge, s }) => (hinge.rotation.y = s * flap));
      body.position.x = Math.sin(time * 2.1) * 0.07;
      body.rotation.z = Math.sin(time * 1.7) * 0.12;
    },
  };
};

/** An ore cart full of green stone. It rolls to the left, lamp first. */
const cart = (parent: T.Object3D, look: Look): Puppet => {
  const root = group(parent);
  const copper = look.metal(0xd8834a, 0.35, 0.8);
  const tub = group(root);
  part(tub, new T.CylinderGeometry(1.12, 0.82, 0.52, 4, 1).rotateY(Math.PI / 4).scale(1, 1, 0.72), look.standard({ color: 0xa85c34, roughness: 0.6, metalness: 0.2, emissive: 0x3a1408, emissiveIntensity: 0.7, flatShading: true }), 0, 0.52);
  part(tub, new T.BoxGeometry(1.7, 0.08, 1.24), copper, 0, 0.78);
  const wheels = [-0.46, 0.46].map((x) => {
    const axle = group(root, x, 0.19);
    [-0.42, 0.42].forEach((z) => part(axle, new T.CylinderGeometry(0.19, 0.19, 0.07, 14).rotateX(Math.PI / 2), look.steel, 0, 0, z));
    part(axle, new T.BoxGeometry(0.3, 0.05, 0.92), look.dark);
    return axle;
  });
  const ore = look.standard({ color: 0x1fe08a, emissive: 0x18c070, emissiveIntensity: 0.5, roughness: 0.1, flatShading: true });
  ([[-0.45, 0.2, 0.16], [0, 0.26, -0.1], [0.42, 0.18, 0.12], [-0.2, 0.17, -0.22], [0.24, 0.16, 0.24]] as const).forEach(([x, r, z]) => part(tub, new T.IcosahedronGeometry(r, 0), ore, x, 0.86, z));
  part(tub, new T.SphereGeometry(0.15, 12, 10), look.light(0xfff0c0, 7), -0.9, 0.62);
  const halo = new T.Sprite(look.halo(0xffe0a0, 1.1));
  halo.scale.setScalar(2.6);
  halo.position.set(-1, 0.62, 0);
  tub.add(halo);
  const lamp = new T.PointLight(0xffd890, 26, 9, 1.4);
  lamp.position.set(-1.9, 1, 0.6);
  root.add(lamp);
  return {
    root,
    update: (g, time) => {
      wheels.forEach((axle) => (axle.rotation.z = -g.x / 8 / 0.19));
      tub.position.y = Math.abs(Math.sin(time * 21)) * 0.02;
      tub.rotation.z = Math.sin(time * 13) * 0.008;
    },
  };
};

/** How big a guardian is, in pixels. */
const SIZE: Readonly<Record<GuardianLook, readonly [w: number, h: number]>> = { Rockling: [8, 8], Drillbot: [8, 16], Lampmoth: [8, 8], Cart: [16, 8] };

const PUPPETS: Readonly<Record<GuardianLook, (parent: T.Object3D, look: Look) => Puppet>> = {
  Rockling: rockling,
  Drillbot: drillbot,
  Lampmoth: lampmoth,
  Cart: cart,
};

type Known = { readonly id: number; readonly g: Guardian };
/** Which guardian is which. A blast takes some out of the list, and a new try puts all of them back. */
const recognise = (before: readonly Known[], s: Scene, all: number): readonly Known[] => {
  if (s.guardians.length === all) return s.guardians.map((g, id) => ({ id, g }));
  // The list keeps its order, and nobody gets far between two pictures.
  const same = (a: Guardian, b: Guardian): boolean => a.look === b.look && Math.abs(across(s, a.x, b.x)) + Math.abs(a.y - b.y) < 24;
  return s.guardians.reduce<readonly Known[]>((found, g) => {
    const from = found.at(-1)?.id ?? -1;
    const known = before.find((b) => b.id > from && same(b.g, g));
    return known ? [...found, { id: known.id, g }] : found;
  }, []);
};

/** One puppet per guardian. */
export const createGuardians = (parent: T.Object3D, look: Look, s: Scene) => {
  const puppets = s.guardians.map((g) => PUPPETS[g.look](parent, look));
  let known: readonly Known[] = [];
  return {
    update: (now: Scene, time: number, dt: number): void => {
      known = recognise(known, now, puppets.length);
      puppets.forEach(({ root, update }, id) => {
        const g = known.find((k) => k.id === id)?.g;
        // Out of sight rather than switched off: with a lamp less, every shader would have to be made anew.
        if (!g) return void root.position.setY(-500);
        const [w, h] = SIZE[g.look];
        root.position.set(worldX(g.x) + w / 16, worldY(g.y + h), worldZ(g.depth));
        update(g, time, dt);
      });
    },
  };
};
export type Guardians = ReturnType<typeof createGuardians>;
