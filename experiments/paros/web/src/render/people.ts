// Modelled people: the characters built by assets/scripts/blender_people.py (a MakeHuman body,
// hair and clothes on one shared skeleton), animated by the same poses as the stand-in figure.
//
// A person starts as the stand-in (character.ts) and becomes the model once it has loaded, which
// happens the first time they are attended to from nearby: a model is a few hundred kB, and most
// of the town's people are far away. A person with no model stays a stand-in.
//
// The models have no animation clips. The animator's joint angles (hips, spine, neck, shoulders,
// elbows, thighs, knees) are applied straight to the bones, see `bind`.

import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import type { Look } from "../types";
import { createAnimator, createCharacter, type Character, type Hands, type Pose, type Target } from "./character";
import { GRIP } from "./water";

export type Person = {
  readonly object: THREE.Group;
  /** Advance the animation (cosmetic only) and apply the pose. */
  readonly update: (pose: Pose, dt: number) => void;
  /** Hang something from the right hand by its handle, or let go of it. */
  readonly carry: (load: THREE.Object3D | undefined) => void;
  /** Tell the person how far away the viewer is (metres): loads the model when near, hides the
   * person when too far to see. */
  readonly attend: (distance: number) => void;
  /** Free the person's geometry and textures (after removing them from the scene). */
  readonly dispose: () => void;
};

/** Model URLs by person id (the file name). */
const MODELS: ReadonlyMap<string, string> = new Map(
  Object.entries(
    import.meta.glob<string>("../../../assets/export/models/people/*.glb", { query: "?url", import: "default", eager: true }),
  ).map(([path, url]) => [path.slice(path.lastIndexOf("/") + 1, -".glb".length), url]),
);

export const hasModel = (id: string): boolean => MODELS.has(id);

export const modelIds = (): readonly string[] => [...MODELS.keys()].sort();

const LOAD_WITHIN = 120;
const SHOW_WITHIN = 260;

/** Frees what an object holds on the GPU. */
const release = (object: THREE.Object3D): void =>
  object.traverse((o) => {
    if (!(o instanceof THREE.Mesh)) return;
    o.geometry.dispose();
    (Array.isArray(o.material) ? o.material : [o.material]).forEach((m: THREE.Material) => {
      Object.values(m).forEach((value) => {
        if (value instanceof THREE.Texture) value.dispose();
      });
      m.dispose();
    });
  });

const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);

const DOWN = new THREE.Vector3(0, -1, 0);
const IDENTITY = new THREE.Quaternion();

/** One driven bone: its rotation is `before · angle · after`, the angle being the animator's. */
type Driven = { readonly bone: THREE.Object3D; readonly before: THREE.Quaternion; readonly after: THREE.Quaternion };

/**
 * Ties the animator's joints to the model's bones.
 *
 * The animator thinks of a figure standing with arms and legs hanging straight down, every joint's
 * axes lined up with the body's (x to its left, y up, z forward), each joint turning inside its
 * parent. The model rests in an A-pose with bones pointing every which way. For a bone with rest
 * orientation R (in the model's frame), `straighten` S the turn that takes it from the rest pose to
 * hanging straight down, and a joint angle A, the bone's rotation in its parent is
 *
 *     inverse(R_parent) · inverse(S_ancestor) · A · S · R
 *
 * where the ancestor is the driven bone above it (S is the identity for the trunk). Bones that are
 * not driven (hands, feet, fingers, collar bones) keep their rest rotation and follow along.
 */
const bind = (model: THREE.Object3D): ((target: Target) => void) => {
  model.updateMatrixWorld(true);
  const bone = (name: string): THREE.Object3D => {
    const b = model.getObjectByName(name);
    if (!b) throw new Error(`person model has no bone ${name}`);
    return b;
  };
  const rest = (b: THREE.Object3D): THREE.Quaternion => b.getWorldQuaternion(new THREE.Quaternion());
  const head = (b: THREE.Object3D): THREE.Vector3 => b.getWorldPosition(new THREE.Vector3());
  /** The turn that points the bone (towards `child`) straight down. */
  const straighten = (b: THREE.Object3D, child: THREE.Object3D): THREE.Quaternion =>
    new THREE.Quaternion().setFromUnitVectors(head(child).sub(head(b)).normalize(), DOWN);
  const driven = (b: THREE.Object3D, s: THREE.Quaternion, ancestor: THREE.Quaternion): Driven => {
    if (!b.parent) throw new Error(`bone ${b.name} has no parent`);
    return { bone: b, before: rest(b.parent).invert().multiply(ancestor.clone().invert()), after: s.clone().multiply(rest(b)) };
  };
  const trunk = (name: string): Driven => driven(bone(name), IDENTITY, IDENTITY);
  const limb = (upper: string, lower: string, end: string): readonly [Driven, Driven] => {
    const [u, l, e] = [bone(upper), bone(lower), bone(end)];
    const su = straighten(u, l);
    return [driven(u, su, IDENTITY), driven(l, straighten(l, e), su)];
  };

  const pelvis = trunk("pelvis");
  const spine = ["spine_01", "spine_02", "spine_03"].map(trunk);
  const neck = ["neck_01", "head"].map(trunk);
  const [shoulderL, elbowL] = limb("upperarm_l", "lowerarm_l", "hand_l");
  const [shoulderR, elbowR] = limb("upperarm_r", "lowerarm_r", "hand_r");
  const [thighL, kneeL] = limb("thigh_l", "calf_l", "foot_l");
  const [thighR, kneeR] = limb("thigh_r", "calf_r", "foot_r");

  // Fingers rest flat and splayed: curl them a little, once, into a relaxed hand.
  for (const side of ["l", "r"] as const) {
    const palm = head(bone(`middle_01_${side}`)).sub(head(bone(`hand_${side}`))).normalize();
    for (const finger of ["index", "middle", "ring", "pinky"]) {
      for (const [joint, curl] of [["01", 0.35], ["02", 0.45], ["03", 0.3]] as const) {
        const b = bone(`${finger}_${joint}_${side}`);
        // Curl towards the palm side: about the axis across the hand.
        const axis = new THREE.Vector3().crossVectors(palm, DOWN).normalize();
        const r = rest(b);
        b.quaternion.multiply(r.clone().invert().multiply(new THREE.Quaternion().setFromAxisAngle(axis, -curl)).multiply(r));
      }
    }
  }

  const angle = new THREE.Quaternion();
  const euler = new THREE.Euler();
  const set = (d: Driven, x: number, y: number, z: number): void => {
    angle.setFromEuler(euler.set(x, y, z));
    d.bone.quaternion.copy(d.before).multiply(angle).multiply(d.after);
  };

  return (t) => {
    set(pelvis, 0, -t.spineTwist * 0.5, 0);
    // The stand-in bends at one spine joint and one neck joint: share each bend along the chain.
    spine.forEach((d) => set(d, t.spinePitch / spine.length, t.spineTwist / spine.length, 0));
    neck.forEach((d) => set(d, t.headPitch / neck.length, 0, 0));
    set(shoulderL, t.shoulderL, 0, t.spreadL);
    set(shoulderR, t.shoulderR, 0, -t.spreadR);
    set(elbowL, -t.elbowL, 0, 0);
    set(elbowR, -t.elbowR, 0, 0);
    set(thighL, t.thighL, 0, 0);
    set(thighR, t.thighR, 0, 0);
    set(kneeL, t.kneeL, 0, 0);
    set(kneeR, t.kneeR, 0, 0);
  };
};

/** The model as a character of the look's height, feet at the origin, facing +z. */
const modelled = (model: THREE.Object3D, look: Look): Character => {
  const apply = bind(model);
  const meshes: THREE.Mesh[] = [];
  model.traverse((o) => {
    if (o instanceof THREE.Mesh) meshes.push(o);
  });
  const skin = meshes.find((m) => !Array.isArray(m.material) && m.material.name === "Skin") ?? meshes[0];
  const top = skin ? new THREE.Box3().setFromObject(skin).max.y : look.height;
  model.scale.setScalar(look.height / Math.max(top, 0.1));
  meshes.forEach((m) => {
    m.castShadow = true;
    // A skinned mesh's bounds are those of its rest pose; the person is hidden by distance instead.
    m.frustumCulled = false;
  });

  // Whole-body pitch and lift (swimming, the bounce of a run) turn about the feet, as on the stand-in.
  const body = new THREE.Group();
  body.add(model);
  const object = new THREE.Group();
  object.add(body);
  const hipHeight = look.height * 0.53;
  const animate = createAnimator(hipHeight);
  const hand = model.getObjectByName("middle_01_r");
  if (!hand) throw new Error("person model has no right hand");
  const update = (pose: Pose, hands: Hands, dt: number): void => {
    const t = animate(pose, hands, dt);
    body.rotation.x = t.bodyPitch;
    body.position.y = t.bodyLift + t.hipsBob;
    apply(t);
  };
  return { object, hand, update };
};

const palm = new THREE.Vector3();

export const createPerson = (id: string, look: Look): Person => {
  const object = new THREE.Group();
  const url = MODELS.get(id);
  let shown: Character = createCharacter(look);
  let requested = false;
  let disposed = false;
  let load: THREE.Object3D | undefined;
  object.add(shown.object);

  /** Hanging things hang: they follow the palm, not its turning. */
  const hang = (thing: THREE.Object3D, pose: Pose): void => {
    thing.visible = pose.kind !== "Lie" && pose.kind !== "Rise" && pose.kind !== "Swim";
    // Climbing takes both hands: then it hangs at the hip.
    if (pose.kind === "Climb" || pose.kind === "Mantle") palm.set(-0.25, look.height * 0.5, -0.12);
    else object.worldToLocal(shown.hand.getWorldPosition(palm));
    // Long side along the way you walk, clear of the leg.
    thing.position.set(palm.x - 0.05, palm.y - GRIP, palm.z);
    thing.rotation.y = Math.PI / 2;
  };

  const fetchModel = (from: string): void => {
    requested = true;
    loader
      .loadAsync(from)
      .then((gltf) => {
        if (disposed) {
          release(gltf.scene);
          return;
        }
        const next = modelled(gltf.scene, look);
        next.update({ kind: "Idle" }, "Free", 0);
        object.remove(shown.object);
        release(shown.object);
        object.add(next.object);
        shown = next;
      })
      .catch((err: unknown) => console.warn(`person ${id}: keeping the stand-in`, err));
  };

  return {
    object,
    update: (pose, dt) => {
      shown.update(pose, load ? "Laden" : "Free", dt);
      if (load) hang(load, pose);
    },
    carry: (thing) => {
      if (thing === load) return;
      if (load) object.remove(load);
      if (thing) object.add(thing);
      load = thing;
    },
    attend: (distance) => {
      object.visible = distance < SHOW_WITHIN;
      if (url && !requested && distance < LOAD_WITHIN) fetchModel(url);
    },
    dispose: () => {
      disposed = true;
      release(shown.object);
    },
  };
};
