// Procedural people: a jointed body built from smooth primitives and animated with
// hand-tuned gait cycles (walk, jog, sprint, climb, mantle, jump, swim, talk).
//
// This is a stand-in rig. The `Character` interface is what the rest of the client uses, so a
// glTF character (skinned mesh + animation clips) can replace it without touching the game loop.
// See the README for the plan towards photo-realistic people.

import * as THREE from "three";
import type { Build, Look } from "../types";

/** What the body is doing, as far as animation cares. Mirrors core `Motion` + activity. */
export type Pose =
  | { readonly kind: "Lie" }
  /** Out of bed: sitting up, legs over the edge, standing (t from 0 to 1). */
  | { readonly kind: "Rise"; readonly t: number }
  | { readonly kind: "Idle" }
  | { readonly kind: "Move"; readonly speed: number }
  | { readonly kind: "Air"; readonly rising: boolean }
  | { readonly kind: "Climb"; readonly rate: number }
  | { readonly kind: "Mantle"; readonly t: number }
  | { readonly kind: "Swim"; readonly speed: number }
  | { readonly kind: "Talk"; readonly speaking: boolean };

/** Whether something heavy hangs from the right hand: that arm then stays straight down. */
export type Hands = "Free" | "Laden";

export type Character = {
  readonly object: THREE.Group;
  /** The palm of the right hand. */
  readonly hand: THREE.Object3D;
  /** Advance the animation (cosmetic only) and apply the pose. */
  readonly update: (pose: Pose, hands: Hands, dt: number) => void;
};

type Joints = {
  readonly body: THREE.Object3D;
  readonly hips: THREE.Object3D;
  readonly spine: THREE.Object3D;
  readonly neck: THREE.Object3D;
  readonly shoulderL: THREE.Object3D;
  readonly shoulderR: THREE.Object3D;
  readonly elbowL: THREE.Object3D;
  readonly elbowR: THREE.Object3D;
  readonly thighL: THREE.Object3D;
  readonly thighR: THREE.Object3D;
  readonly kneeL: THREE.Object3D;
  readonly kneeR: THREE.Object3D;
};

/** Target joint angles (radians) and offsets for one frame. */
export type Target = {
  readonly bodyPitch: number;
  readonly bodyLift: number;
  readonly hipsBob: number;
  readonly spinePitch: number;
  readonly spineTwist: number;
  readonly headPitch: number;
  readonly shoulderL: number;
  readonly shoulderR: number;
  readonly spreadL: number;
  readonly spreadR: number;
  readonly elbowL: number;
  readonly elbowR: number;
  readonly thighL: number;
  readonly thighR: number;
  readonly kneeL: number;
  readonly kneeR: number;
};

const NEUTRAL: Target = {
  bodyPitch: 0,
  bodyLift: 0,
  hipsBob: 0,
  spinePitch: 0,
  spineTwist: 0,
  headPitch: 0,
  shoulderL: 0,
  shoulderR: 0,
  spreadL: 0.08,
  spreadR: 0.08,
  elbowL: 0.12,
  elbowR: 0.12,
  thighL: 0,
  thighR: 0,
  kneeL: 0.05,
  kneeR: 0.05,
};

const BUILD_WIDTH: Record<Build, number> = { Slight: 0.9, Lean: 0.95, Stocky: 1.15 };

const skinMaterial = (colour: string): THREE.MeshPhysicalMaterial =>
  new THREE.MeshPhysicalMaterial({
    color: colour,
    roughness: 0.48,
    // A warm sheen fakes the light bleeding through skin at grazing angles.
    sheen: 0.7,
    sheenRoughness: 0.45,
    sheenColor: new THREE.Color("#ff8f6b"),
    clearcoat: 0.05,
  });

const clothMaterial = (colour: string): THREE.MeshPhysicalMaterial =>
  new THREE.MeshPhysicalMaterial({
    color: colour,
    roughness: 0.88,
    sheen: 1,
    sheenRoughness: 0.8,
    sheenColor: new THREE.Color(colour).lerp(new THREE.Color("#ffffff"), 0.35),
  });

/** A capsule hanging down from its joint (top at the origin). */
const limb = (radiusTop: number, length: number, material: THREE.Material, radiusBottom = radiusTop * 0.8): THREE.Mesh => {
  const profile = [
    new THREE.Vector2(0, 0.0),
    ...Array.from({ length: 7 }, (_, i) => {
      const a = (i / 6) * (Math.PI / 2);
      return new THREE.Vector2(Math.sin(a) * radiusTop, -radiusTop + Math.cos(a) * radiusTop * 0.9);
    }).reverse(),
    new THREE.Vector2(radiusTop * 0.98, -length * 0.35),
    new THREE.Vector2(radiusBottom, -length + radiusBottom),
    ...Array.from({ length: 6 }, (_, i) => {
      const a = ((i + 1) / 6) * (Math.PI / 2);
      return new THREE.Vector2(Math.cos(a) * radiusBottom, -length + radiusBottom - Math.sin(a) * radiusBottom);
    }),
  ];
  const mesh = new THREE.Mesh(new THREE.LatheGeometry(profile, 20), material);
  mesh.castShadow = true;
  return mesh;
};

const joint = (parent: THREE.Object3D, x: number, y: number, z: number): THREE.Object3D => {
  const j = new THREE.Object3D();
  j.position.set(x, y, z);
  parent.add(j);
  return j;
};

const build = (look: Look): { readonly root: THREE.Group; readonly joints: Joints; readonly hand: THREE.Object3D; readonly hipHeight: number } => {
  const s = look.height / 1.75;
  const w = BUILD_WIDTH[look.build] * s;
  const skin = skinMaterial(look.skin);
  const top = clothMaterial(look.top);
  const bottom = clothMaterial(look.bottom);
  const hair = new THREE.MeshStandardMaterial({ color: look.hair, roughness: 0.75 });
  const shoes = new THREE.MeshStandardMaterial({ color: "#3b2a1e", roughness: 0.6 });

  const root = new THREE.Group();
  const hipHeight = 0.93 * s;
  const body = joint(root, 0, 0, 0);
  const hips = joint(body, 0, hipHeight, 0);

  // Pelvis and torso: lathe profiles, flattened front-to-back.
  const pelvis = new THREE.Mesh(
    new THREE.LatheGeometry(
      [
        [0, -0.1],
        [0.13, -0.09],
        [0.165, -0.03],
        [0.16, 0.06],
        [0.145, 0.1],
      ].map(([r = 0, y = 0]) => new THREE.Vector2(r * w, y * s)),
      24,
    ),
    bottom,
  );
  pelvis.scale.z = 0.7;
  pelvis.castShadow = true;
  hips.add(pelvis);

  const spine = joint(hips, 0, 0.08 * s, 0);
  const torso = new THREE.Mesh(
    new THREE.LatheGeometry(
      [
        [0.14, 0.0],
        [0.135, 0.08],
        [0.15, 0.2],
        [0.175, 0.32],
        [0.17, 0.4],
        [0.12, 0.45],
        [0.055, 0.47],
      ].map(([r = 0, y = 0]) => new THREE.Vector2(r * w, y * s)),
      24,
    ),
    top,
  );
  torso.scale.z = 0.62;
  torso.castShadow = true;
  spine.add(torso);

  const neck = joint(spine, 0, 0.47 * s, 0);
  const neckMesh = limb(0.045 * s, 0.09 * s, skin, 0.05 * s);
  neckMesh.rotation.x = Math.PI;
  neckMesh.position.y = -0.02 * s;
  neck.add(neckMesh);
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.1 * s, 32, 24), skin);
  head.scale.set(0.88, 1.12, 1.0);
  head.position.set(0, 0.16 * s, 0.01 * s);
  head.castShadow = true;
  const hairCap = new THREE.Mesh(new THREE.SphereGeometry(0.106 * s, 32, 16, 0, Math.PI * 2, 0, Math.PI * 0.58), hair);
  hairCap.rotation.x = -0.35;
  hairCap.scale.set(0.9, 1.1, 1.04);
  hairCap.position.set(0, 0.17 * s, -0.005 * s);
  const nose = new THREE.Mesh(new THREE.ConeGeometry(0.014 * s, 0.04 * s, 12), skin);
  nose.rotation.x = Math.PI / 2;
  nose.position.set(0, 0.15 * s, 0.1 * s);
  const eyeMat = new THREE.MeshStandardMaterial({ color: "#1d1611", roughness: 0.2 });
  const eyes = [-1, 1].map((side) => {
    const e = new THREE.Mesh(new THREE.SphereGeometry(0.011 * s, 12, 8), eyeMat);
    e.position.set(side * 0.032 * s, 0.175 * s, 0.083 * s);
    return e;
  });
  const ears = [-1, 1].map((side) => {
    const e = new THREE.Mesh(new THREE.SphereGeometry(0.022 * s, 12, 8), skin);
    e.scale.set(0.45, 1, 0.8);
    e.position.set(side * 0.088 * s, 0.155 * s, 0);
    return e;
  });
  neck.add(head, hairCap, nose, ...eyes, ...ears);

  const arm = (side: number): readonly [THREE.Object3D, THREE.Object3D, THREE.Object3D] => {
    const shoulder = joint(spine, side * 0.19 * w, 0.4 * s, 0);
    shoulder.add(limb(0.05 * w, 0.29 * s, top, 0.042 * w));
    const elbow = joint(shoulder, 0, -0.29 * s, 0);
    elbow.add(limb(0.04 * w, 0.25 * s, skin, 0.032 * w));
    const hand = new THREE.Mesh(new THREE.SphereGeometry(0.045 * s, 16, 12), skin);
    hand.scale.set(0.7, 1.1, 0.45);
    hand.position.y = -0.29 * s;
    hand.castShadow = true;
    elbow.add(hand);
    return [shoulder, elbow, hand];
  };
  const leg = (side: number): readonly [THREE.Object3D, THREE.Object3D] => {
    const thigh = joint(hips, side * 0.09 * w, -0.04 * s, 0);
    thigh.add(limb(0.075 * w, 0.44 * s, bottom, 0.055 * w));
    const knee = joint(thigh, 0, -0.44 * s, 0);
    knee.add(limb(0.055 * w, 0.42 * s, bottom, 0.04 * w));
    const foot = new THREE.Mesh(new THREE.BoxGeometry(0.09 * s, 0.07 * s, 0.25 * s), shoes);
    foot.position.set(0, -0.44 * s, 0.05 * s);
    foot.castShadow = true;
    knee.add(foot);
    return [thigh, knee];
  };
  const [shoulderL, elbowL] = arm(1);
  const [shoulderR, elbowR, hand] = arm(-1);
  const [thighL, kneeL] = leg(1);
  const [thighR, kneeR] = leg(-1);
  return {
    root,
    joints: { body, hips, spine, neck, shoulderL, shoulderR, elbowL, elbowR, thighL, thighR, kneeL, kneeR },
    hand,
    hipHeight,
  };
};

// --- poses -------------------------------------------------------------------------------------

const gaitTarget = (speed: number, phase: number): Target => {
  // Blend walk (≈1.6 m/s) → jog (≈3.9) → sprint (≈6.6).
  const run = THREE.MathUtils.smoothstep(speed, 2.0, 3.6);
  const sprint = THREE.MathUtils.smoothstep(speed, 4.5, 6.4);
  const swing = 0.42 + run * 0.28 + sprint * 0.25;
  const s = Math.sin(phase);
  const c = Math.cos(phase);
  const lift = (x: number): number => Math.max(0, x);
  return {
    ...NEUTRAL,
    bodyLift: run * (lift(Math.sin(phase * 2)) * 0.06),
    hipsBob: -Math.abs(s) * (0.02 + run * 0.02),
    spinePitch: 0.04 + run * 0.1 + sprint * 0.18,
    spineTwist: s * (0.08 + run * 0.06),
    headPitch: -(run * 0.08 + sprint * 0.12),
    thighL: -s * swing,
    thighR: s * swing,
    kneeL: 0.08 + lift(c) * (0.5 + run * 0.9 + sprint * 0.3),
    kneeR: 0.08 + lift(-c) * (0.5 + run * 0.9 + sprint * 0.3),
    shoulderL: s * (0.35 + run * 0.35 + sprint * 0.3),
    shoulderR: -s * (0.35 + run * 0.35 + sprint * 0.3),
    elbowL: 0.2 + run * 1.1,
    elbowR: 0.2 + run * 1.1,
    spreadL: 0.06,
    spreadR: 0.06,
  };
};

/** On one's back, pivoting about the heels as the whole body does (`bodyPitch`), arms by the sides. */
const LYING: Target = {
  ...NEUTRAL,
  bodyPitch: -Math.PI / 2,
  bodyLift: 0.07,
  headPitch: 0.3,
  spreadL: 0.16,
  spreadR: 0.16,
  kneeR: 0.12,
  thighR: -0.1,
};
/** Sitting up in bed, legs still along it. */
const SITTING_UP: Target = { ...LYING, spinePitch: 1.2, headPitch: 0.1, shoulderL: 0.5, shoulderR: 0.5, elbowL: 0.3, elbowR: 0.3 };

const between = (a: Target, b: Target, k: number): Target =>
  Object.fromEntries((Object.keys(a) as (keyof Target)[]).map((key) => [key, a[key] + (b[key] - a[key]) * k])) as Target;

const rising = (t: number, hip: number): Target => {
  // On the edge of the bed, feet on the floor.
  const edge: Target = { ...NEUTRAL, bodyLift: -hip * 0.42, spinePitch: 0.25, thighL: -1.45, thighR: -1.45, kneeL: 1.45, kneeR: 1.45, shoulderL: 0.2, shoulderR: 0.2 };
  const s = THREE.MathUtils.smoothstep;
  return between(between(between(LYING, SITTING_UP, s(t, 0, 0.28)), edge, s(t, 0.28, 0.62)), NEUTRAL, s(t, 0.7, 1));
};

const targetFor = (pose: Pose, phase: number, time: number, hip: number): Target => {
  switch (pose.kind) {
    case "Lie":
      return { ...LYING, spinePitch: Math.sin(time * 1.1) * 0.012 };
    case "Rise":
      return rising(pose.t, hip);
    case "Idle":
      return { ...NEUTRAL, spinePitch: Math.sin(time * 1.3) * 0.015, headPitch: Math.sin(time * 0.4) * 0.05 };
    case "Move":
      return gaitTarget(pose.speed, phase);
    case "Air":
      return {
        ...NEUTRAL,
        spinePitch: 0.15,
        thighL: pose.rising ? -1.0 : -0.5,
        thighR: pose.rising ? -0.2 : 0.2,
        kneeL: pose.rising ? 1.4 : 0.6,
        kneeR: pose.rising ? 0.9 : 0.4,
        shoulderL: -0.8,
        shoulderR: -0.3,
        spreadL: 0.7,
        spreadR: 0.7,
        elbowL: 0.6,
        elbowR: 0.6,
      };
    case "Climb": {
      const s = Math.sin(phase);
      return {
        ...NEUTRAL,
        spinePitch: -0.05,
        headPitch: -0.35,
        shoulderL: -2.7 + s * 0.35,
        shoulderR: -2.7 - s * 0.35,
        spreadL: 0.25,
        spreadR: 0.25,
        elbowL: 0.4 - s * 0.35,
        elbowR: 0.4 + s * 0.35,
        thighL: -0.9 - s * 0.45,
        thighR: -0.9 + s * 0.45,
        kneeL: 1.4 + s * 0.3,
        kneeR: 1.4 - s * 0.3,
      };
    }
    case "Mantle": {
      const t = pose.t;
      const push = THREE.MathUtils.smoothstep(t, 0.2, 0.8);
      return {
        ...NEUTRAL,
        spinePitch: 0.5 * Math.sin(Math.PI * t),
        shoulderL: -2.4 + push * 2.2,
        shoulderR: -2.4 + push * 2.2,
        elbowL: 1.2 - push * 1.0,
        elbowR: 1.2 - push * 1.0,
        thighL: -1.6 * Math.sin(Math.PI * Math.min(1, t * 1.3)),
        kneeL: 1.8 * Math.sin(Math.PI * Math.min(1, t * 1.3)),
        thighR: -0.3,
        kneeR: 0.5,
      };
    }
    case "Swim": {
      const s = Math.sin(time * 9);
      return {
        ...NEUTRAL,
        bodyPitch: 1.3,
        bodyLift: hip * 0.85,
        headPitch: -0.9,
        shoulderL: -phase % (Math.PI * 2),
        shoulderR: -(phase + Math.PI) % (Math.PI * 2),
        spreadL: 0.15,
        spreadR: 0.15,
        elbowL: 0.3,
        elbowR: 0.3,
        thighL: s * 0.25 * Math.min(1, pose.speed + 0.3),
        thighR: -s * 0.25 * Math.min(1, pose.speed + 0.3),
        kneeL: 0.2,
        kneeR: 0.2,
      };
    }
    case "Talk":
      return {
        ...NEUTRAL,
        headPitch: pose.speaking ? Math.sin(time * 3.1) * 0.06 : 0.04,
        shoulderR: pose.speaking ? -0.45 + Math.sin(time * 2.3) * 0.25 : 0,
        spreadR: pose.speaking ? 0.25 : 0.08,
        elbowR: pose.speaking ? 1.3 + Math.sin(time * 3.7) * 0.2 : 0.12,
        shoulderL: pose.speaking ? Math.sin(time * 1.7) * 0.1 : 0,
        elbowL: pose.speaking ? 0.4 : 0.12,
      };
  }
};

/** The arm that carries: held a little away from the leg, hardly swinging. Climbing takes both hands,
 * laden or not. */
const laden = (pose: Pose, t: Target): Target => {
  switch (pose.kind) {
    case "Idle":
    case "Move":
    case "Talk":
    case "Air":
      return { ...t, shoulderR: t.shoulderR * 0.12, spreadR: 0.2, elbowR: 0.08, spreadL: t.spreadL + 0.08 };
    case "Lie":
    case "Rise":
    case "Climb":
    case "Mantle":
    case "Swim":
      return t;
  }
};

/** How fast the cycle phase advances for a pose (radians per second), on legs `leg` times as long as
 * those of someone 1.75 m tall. */
const phaseRate = (pose: Pose, leg: number): number => {
  switch (pose.kind) {
    case "Move":
      // One full cycle = two steps; step length grows with speed.
      return (pose.speed / ((0.65 + pose.speed * 0.12) * leg)) * Math.PI;
    case "Climb":
      return Math.abs(pose.rate) * 5;
    case "Swim":
      return 4.5;
    case "Lie":
    case "Rise":
    case "Idle":
    case "Air":
    case "Mantle":
    case "Talk":
      return 0;
  }
};

/** Turns poses into joint targets over time: the gait cycle, and easing from one pose to the next.
 * Its state is cosmetic and local to one character. Shared by the stand-in figure below and the
 * modelled people (people.ts). */
export type Animator = (pose: Pose, hands: Hands, dt: number) => Target;

export const createAnimator = (hipHeight: number): Animator => {
  let phase = Math.random() * Math.PI * 2;
  let time = Math.random() * 100;
  let current: Target = NEUTRAL;
  return (pose, hands, dt) => {
    phase += phaseRate(pose, hipHeight / 0.93) * dt;
    time += dt;
    const free = targetFor(pose, phase, time, hipHeight);
    const target = hands === "Laden" ? laden(pose, free) : free;
    const k = 1 - Math.exp(-dt * (pose.kind === "Move" || pose.kind === "Swim" ? 18 : 10));
    // Nobody falls into the bed: the first frame lies in it already.
    if (pose.kind === "Lie" && current === NEUTRAL) current = target;
    const blend = (a: number, b: number): number => a + (b - a) * k;
    // A swimmer's arms go round and round: easing towards the angle would unwind them.
    const whole = (key: keyof Target): boolean => pose.kind === "Swim" && (key === "shoulderL" || key === "shoulderR");
    current = Object.fromEntries(
      (Object.keys(target) as (keyof Target)[]).map((key) => [key, whole(key) ? target[key] : blend(current[key], target[key])]),
    ) as Target;
    return current;
  };
};

export const createCharacter = (look: Look): Character => {
  const { root, joints, hand, hipHeight } = build(look);
  const animate = createAnimator(hipHeight);

  const update = (pose: Pose, hands: Hands, dt: number): void => {
    const current = animate(pose, hands, dt);
    const j = joints;
    j.body.rotation.x = current.bodyPitch;
    j.body.position.y = current.bodyLift;
    j.hips.position.y = hipHeight + current.hipsBob;
    j.spine.rotation.set(current.spinePitch, current.spineTwist, 0);
    j.hips.rotation.y = -current.spineTwist * 0.5;
    j.neck.rotation.x = current.headPitch;
    j.shoulderL.rotation.set(current.shoulderL, 0, current.spreadL);
    j.shoulderR.rotation.set(current.shoulderR, 0, -current.spreadR);
    j.elbowL.rotation.x = -current.elbowL;
    j.elbowR.rotation.x = -current.elbowR;
    j.thighL.rotation.x = current.thighL;
    j.thighR.rotation.x = current.thighR;
    j.kneeL.rotation.x = current.kneeL;
    j.kneeR.rotation.x = current.kneeR;
  };

  return { object: root, hand, update };
};
