// Development page (`npm run dev`, then /home.html): the inside of the home alone, without the town,
// for looking at the rooms after a change to home-interior.json or blender_home.py.
// Drag to look, or `__shoot(x, y, eye, yaw, pitch)` in the house's frame for repeatable pictures
// (metres; yaw in degrees from +x towards +y; pitch down, radians). `?water=Empties|Bottled|Filtered`
// puts that on the worktop.

import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import homeText from "../../assets/export/home.json?raw";
import homeUrl from "../../assets/export/models/home.glb?url";
import { buildHome } from "./render/home";
import { homeParts } from "./render/models";
import { toThree } from "./render/town";
import type { HomePlan } from "./types";

declare global {
  interface Window {
    __shoot?: (x: number, y: number, eye: number, yaw: number, pitch: number) => void;
  }
}

const plan = JSON.parse(homeText) as HomePlan;
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
// Brighter than the game (main.ts), which adds the sky's reflections.
renderer.toneMappingExposure = 1.25;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xbfd6e6);
// As outdoors (environment.ts), without the sun: it does not reach these windows in the morning.
scene.add(new THREE.HemisphereLight(0xd6e4f5, 0xe6d2b0, 0.95));
const camera = new THREE.PerspectiveCamera(66, window.innerWidth / window.innerHeight, 0.1, 500);

const shoot = (x: number, y: number, eye: number, yaw: number, pitch: number): void => {
  const { origin, x: ax, y: ay } = plan.frame;
  const world = (hx: number, hy: number, z: number): THREE.Vector3 =>
    toThree(origin[0] + ax[0] * hx + ay[0] * hy, origin[1] + ax[1] * hx + ay[1] * hy, plan.floor + z);
  const a = THREE.MathUtils.degToRad(yaw);
  camera.position.copy(world(x, y, eye));
  camera.lookAt(world(x + Math.cos(a) * Math.cos(pitch), y + Math.sin(a) * Math.cos(pitch), eye - Math.sin(pitch)));
  renderer.render(scene, camera);
};

const main = async (): Promise<void> => {
  const gltf = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).loadAsync(homeUrl);
  const home = buildHome(homeParts(gltf.scene), plan);
  const water = new URLSearchParams(window.location.search).get("water");
  home.water(water === "Empties" || water === "Bottled" || water === "Filtered" ? water : undefined);
  scene.add(home.group);
  let [yaw, pitch] = [-119, 0.3];
  shoot(0.9, 9.4, 1.6, yaw, pitch);
  renderer.domElement.addEventListener("pointermove", (e) => {
    if (e.buttons === 0) return;
    yaw += e.movementX * 0.3;
    pitch += e.movementY * 0.005;
    shoot(0.9, 9.4, 1.6, yaw, pitch);
  });
  window.__shoot = shoot;
};

main().catch((err: unknown) => console.error(err));
