// Third-person orbit camera: mouse (pointer lock) or right stick to look around, wheel to zoom,
// pulled in when a wall gets between the camera and the player.

import * as THREE from "three";
import type { HeightField } from "./render/terrain";
import { DETAIL_LAYER } from "./render/vegetation";

export type CameraRig = {
  readonly camera: THREE.PerspectiveCamera;
  /** Yaw in core terms: the direction the camera looks, counter-clockwise from east. */
  readonly yaw: () => number;
  readonly look: (dx: number, dy: number) => void;
  readonly zoom: (delta: number) => void;
  readonly follow: (target: THREE.Vector3, dt: number, solids: readonly THREE.Object3D[], ground: HeightField) => void;
  readonly flyby: (centre: THREE.Vector3, time: number) => void;
  readonly resize: (aspect: number) => void;
};

const MIN_PITCH = -0.35;
const MAX_PITCH = 1.2;

export const createCameraRig = (initialYaw: number): CameraRig => {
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

  const zoom = (delta: number): void => {
    distance = THREE.MathUtils.clamp(distance * Math.exp(delta), 2.2, 16);
  };

  const follow = (target: THREE.Vector3, dt: number, solids: readonly THREE.Object3D[], ground: HeightField): void => {
    const head = target.clone().add(new THREE.Vector3(0, 1.55, 0));
    if (!started) {
      focus.copy(head);
      started = true;
    }
    focus.lerp(head, 1 - Math.exp(-dt * 14));
    // Core yaw → three direction (x, -y): the camera sits behind the look direction.
    const forward = new THREE.Vector3(Math.cos(yaw) * Math.cos(pitch), -Math.sin(pitch), -Math.sin(yaw) * Math.cos(pitch));
    const back = forward.clone().negate();
    raycaster.set(focus, back);
    raycaster.far = distance;
    const hit = raycaster.intersectObjects(solids as THREE.Object3D[], true)[0];
    const allowed = hit ? Math.max(0.6, hit.distance - 0.3) : distance;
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
    started = false;
  };

  const resize = (aspect: number): void => {
    camera.aspect = aspect;
    camera.updateProjectionMatrix();
  };

  return { camera, yaw: () => yaw, look, zoom, follow, flyby, resize };
};
