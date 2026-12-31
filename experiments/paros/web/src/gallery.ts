// Development page (people.html, not part of the game build): every modelled person side by side,
// in any pose, to check a new recipe or a change to the animation.
//   ?pose=Idle|Walk|Jog|Sprint|Air|Climb|Mantle|Swim|Talk   ?only=<id>,<id>   ?yaw=<radians>
//   ?carry=Empties|Bottled|Filtered   what hangs from the right hand
//   ?d=<camera distance>   ?cy=<height the camera looks at>   (a portrait: ?only=<id>&d=1.5&cy=1.52)

import * as THREE from "three";
import type { Look } from "./types";
import type { Pose } from "./render/character";
import { createPerson, modelIds } from "./render/people";
import { createSupplies } from "./render/water";

const POSES: Readonly<Record<string, Pose>> = {
  Idle: { kind: "Idle" },
  Walk: { kind: "Move", speed: 1.6 },
  Jog: { kind: "Move", speed: 3.9 },
  Sprint: { kind: "Move", speed: 6.6 },
  Air: { kind: "Air", rising: true },
  Climb: { kind: "Climb", rate: 1 },
  Mantle: { kind: "Mantle", t: 0.5 },
  Swim: { kind: "Swim", speed: 1 },
  Talk: { kind: "Talk", speaking: true },
};

const LOOK: Look = { skin: "#e2bfa3", hair: "#6b4a2f", top: "#f1ece0", bottom: "#8a7d68", build: "Lean", height: 1.72 };

const params = new URLSearchParams(window.location.search);
const carry = params.get("carry");
const only = params.get("only")?.split(",");
const ids = modelIds().filter((id) => !only || only.includes(id));
let pose: Pose = POSES[params.get("pose") ?? "Idle"] ?? { kind: "Idle" };

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.shadowMap.enabled = true;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color("#a9c3d6");
scene.add(new THREE.HemisphereLight("#dfeaff", "#b8a48a", 1.3));
const sun = new THREE.DirectionalLight("#fff2dd", 3.2);
sun.position.set(3, 6, 4);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -8, right: 8, top: 4, bottom: -2 });
scene.add(sun);
const ground = new THREE.Mesh(new THREE.PlaneGeometry(60, 60), new THREE.MeshStandardMaterial({ color: "#d8d2c4" }));
ground.rotation.x = -Math.PI / 2;
ground.receiveShadow = true;
scene.add(ground);

const spacing = 1.15;
const people = ids.map((id, i) => {
  const person = createPerson(id, LOOK);
  person.object.position.x = (i - (ids.length - 1) / 2) * spacing;
  person.object.rotation.y = Number(params.get("yaw") ?? 0.4);
  person.attend(0);
  if (carry === "Empties" || carry === "Bottled" || carry === "Filtered") {
    const load = createSupplies();
    load.show(carry);
    person.carry(load.object);
  }
  scene.add(person.object);
  return person;
});

const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 100);
const resize = (): void => {
  renderer.setSize(window.innerWidth, window.innerHeight);
  camera.aspect = window.innerWidth / window.innerHeight;
  const distance = Number(params.get("d") ?? Math.max(4.2, (ids.length * spacing * 1.05) / camera.aspect / Math.tan(THREE.MathUtils.degToRad(15)) / 2));
  const aim = Number(params.get("cy") ?? 0.9);
  camera.position.set(0, aim + 0.15, distance);
  camera.lookAt(0, aim, 0);
  camera.updateProjectionMatrix();
};
window.addEventListener("resize", resize);
resize();

const bar = document.getElementById("bar");
if (params.has("bare")) bar?.remove();
Object.entries(POSES).forEach(([name, p]) => {
  const button = document.createElement("button");
  button.textContent = name;
  button.onclick = () => {
    pose = p;
    bar?.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b === button));
  };
  button.classList.toggle("on", p === pose);
  bar?.appendChild(button);
});

let last = performance.now();
let elapsed = 0;
const frame = (now: number): void => {
  const dt = Math.min((now - last) / 1000, 0.1);
  last = now;
  elapsed += dt;
  people.forEach((p) => p.update(pose, dt));
  renderer.render(scene, camera);
  // For screenshots: the title says when the models have had time to load and settle.
  if (elapsed > Number(params.get("settle") ?? 3)) document.title = "paros: people (ready)";
  requestAnimationFrame(frame);
};
requestAnimationFrame(frame);
