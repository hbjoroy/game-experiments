// Third-person orbit camera: mouse (pointer lock) or right stick to look around, wheel to zoom,
// pulled in when a wall gets between the camera and the player.

import * as THREE from "three";
import type { HeightField } from "./render/terrain";
import { DETAIL_LAYER } from "./render/vegetation";

/** What the camera is looking at: someone out in the town, someone in a room (closer, and with a
 * wider lens, as an interior photographer would), or someone lying down. */
export type Shot = "Open" | "Room" | "Bed";

type Framing = {
  /** The farthest the camera stands back, metres. */
  readonly reach: number;
  readonly fov: number;
  /** Height above the feet it looks at, on a full-size person. */
  readonly height: number;
  /** Air kept between the camera and a wall, and the closest it comes to the player. */
  readonly margin: number;
  readonly closest: number;
};

const FRAMING: Readonly<Record<Shot, Framing>> = {
  Open: { reach: Infinity, fov: 55, height: 1.55, margin: 0.3, closest: 0.6 },
  // In a room at the eyes, not the shoulders: lower down the furniture gets in the way.
  Room: { reach: 2.3, fov: 66, height: 1.66, margin: 0.16, closest: 0.2 },
  Bed: { reach: 2.3, fov: 66, height: 0.35, margin: 0.16, closest: 0.2 },
};

/** Closer than this the player is only a back of a head filling the view: better not drawn. */
const TOO_CLOSE = 0.75;

export type CameraRig = {
  readonly camera: THREE.PerspectiveCamera;
  /** Yaw in core terms: the direction the camera looks, counter-clockwise from east. */
  readonly yaw: () => number;
  readonly look: (dx: number, dy: number) => void;
  /** Point it: yaw as above, pitch down from level, radians. */
  readonly aim: (yaw: number, pitch: number) => void;
  readonly zoom: (delta: number) => void;
  readonly follow: (target: THREE.Vector3, dt: number, solids: readonly THREE.Object3D[], ground: HeightField, shot: Shot) => void;
  /** Whether the camera stands far enough back to show the player. */
  readonly showsPlayer: () => boolean;
  readonly flyby: (centre: THREE.Vector3, time: number) => void;
  readonly resize: (aspect: number) => void;
};

const MIN_PITCH = -0.35;
const MAX_PITCH = 1.2;

/** `bodyScale` is how big people are drawn against life (the core's `body_scale`). */
export const createCameraRig = (initialYaw: number, bodyScale: number): CameraRig => {
  const camera = new THREE.PerspectiveCamera(55, 1, 0.1, 10000);
  camera.layers.enable(DETAIL_LAYER);
  const raycaster = new THREE.Raycaster();
  // The camera is mutable view state by nature; it lives here and only here.
  let yaw = initialYaw;
  let pitch = 0.32;
  let distance = 5.5;
  let shown = distance;
  const focus = new THREE.Vector3();
  let started = false;

  const look = (dx: number, dy: number): void => {
    yaw -= dx;
    pitch = THREE.MathUtils.clamp(pitch + dy, MIN_PITCH, MAX_PITCH);
  };

  const aim = (toYaw: number, toPitch: number): void => {
    yaw = toYaw;
    pitch = THREE.MathUtils.clamp(toPitch, MIN_PITCH, MAX_PITCH);
  };

  const zoom = (delta: number): void => {
    distance = THREE.MathUtils.clamp(distance * Math.exp(delta), 2.2, 16);
  };

  const follow = (target: THREE.Vector3, dt: number, solids: readonly THREE.Object3D[], ground: HeightField, shot: Shot): void => {
    const framing = FRAMING[shot];
    const head = target.clone().add(new THREE.Vector3(0, framing.height * bodyScale, 0));
    if (!started) {
      focus.copy(head);
      shown = Math.min(distance, framing.reach);
      camera.fov = framing.fov;
      started = true;
    }
    // Getting out of bed the view rises with the player instead of snapping up.
    focus.lerp(head, 1 - Math.exp(-dt * (shot === "Open" ? 14 : 5)));
    const wanted = Math.min(distance, framing.reach);
    if (Math.abs(camera.fov - framing.fov) > 0.05) {
      camera.fov += (framing.fov - camera.fov) * (1 - Math.exp(-dt * 4));
      camera.updateProjectionMatrix();
    }
    // Core yaw → three direction (x, -y): the camera sits behind the look direction.
    const forward = new THREE.Vector3(Math.cos(yaw) * Math.cos(pitch), -Math.sin(pitch), -Math.sin(yaw) * Math.cos(pitch));
    const back = forward.clone().negate();
    raycaster.set(focus, back);
    raycaster.far = wanted + framing.margin;
    const hit = raycaster.intersectObjects(solids as THREE.Object3D[], true)[0];
    const allowed = hit ? Math.min(wanted, Math.max(framing.closest, hit.distance - framing.margin)) : wanted;
    // Snap in quickly when blocked, ease out slowly when clear.
    shown = allowed < shown ? allowed : shown + (allowed - shown) * (1 - Math.exp(-dt * 3));
    const pos = focus.clone().addScaledVector(back, shown);
    // Never below the hillside behind the player (three z is core -y).
    pos.y = Math.max(pos.y, focus.y - 1.4, ground(pos.x, -pos.z) + 0.4);
    camera.position.copy(pos);
    camera.lookAt(focus);
  };

  const flyby = (centre: THREE.Vector3, time: number): void => {
    const a = time * 0.04 + 0.45; // start on the sunlit (east-south-east) side
    camera.position.set(centre.x + Math.cos(a) * 260, 110, centre.z + Math.sin(a) * 260);
    camera.lookAt(centre.x, 0, centre.z);
    if (camera.fov !== FRAMING.Open.fov) {
      camera.fov = FRAMING.Open.fov;
      camera.updateProjectionMatrix();
    }
    started = false;
  };

  const resize = (aspect: number): void => {
    camera.aspect = aspect;
    camera.updateProjectionMatrix();
  };

  return { camera, yaw: () => yaw, look, aim, zoom, follow, showsPlayer: () => shown > TOO_CLOSE, flyby, resize };
};
