import * as THREE from "three";
import { assertNever, type Phase, type Vec2 } from "./types";

export type View = {
  readonly render: (phase: Phase) => void;
  readonly resize: () => void;
};

// Core uses a 2D plane (x, y); three.js is y-up, so core y maps to -z.
const toWorld = ([x, y]: Vec2, height: number): THREE.Vector3 => new THREE.Vector3(x, height, -y);

export const createView = (container: HTMLElement, arenaHalfSize: number, hud: HTMLElement, message: HTMLElement): View => {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(window.devicePixelRatio);
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x12141c);
  const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 200);
  camera.position.set(0, arenaHalfSize * 1.8, arenaHalfSize * 1.6);
  camera.lookAt(0, 0, 0);

  scene.add(new THREE.HemisphereLight(0xffffff, 0x334455, 1.5));
  const sun = new THREE.DirectionalLight(0xffffff, 2);
  sun.position.set(5, 10, 3);
  scene.add(sun);

  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(arenaHalfSize * 2, arenaHalfSize * 2),
    new THREE.MeshStandardMaterial({ color: 0x2a2f3d }),
  );
  floor.rotation.x = -Math.PI / 2;
  scene.add(floor);

  const player = new THREE.Mesh(new THREE.SphereGeometry(0.5, 32, 16), new THREE.MeshStandardMaterial({ color: 0x66ccff }));
  const pickup = new THREE.Mesh(new THREE.TorusGeometry(0.5, 0.18, 16, 32), new THREE.MeshStandardMaterial({ color: 0xffcc33 }));
  scene.add(player, pickup);

  const resize = (): void => {
    const { clientWidth: w, clientHeight: h } = container;
    renderer.setSize(w, h);
    camera.aspect = w / Math.max(h, 1);
    camera.updateProjectionMatrix();
  };

  const render = (phase: Phase): void => {
    const playing = phase.kind === "Playing";
    player.visible = playing;
    pickup.visible = playing;
    switch (phase.kind) {
      case "Title":
        hud.textContent = "";
        message.textContent = "Press SPACE to start";
        break;
      case "Playing":
        player.position.copy(toWorld(phase.player, 0.5));
        pickup.position.copy(toWorld(phase.pickup, 0.5));
        pickup.rotation.y += 0.03; // cosmetic only — never feeds back into the core
        hud.textContent = `Score ${phase.score}   Time ${Math.ceil(phase.timeLeft)}`;
        message.textContent = "";
        break;
      case "GameOver":
        hud.textContent = "";
        message.textContent = `Game over — score ${phase.score}. SPACE to retry`;
        break;
      default:
        assertNever(phase);
    }
    renderer.render(scene, camera);
  };

  return { render, resize };
};
