// Wiring: wasm core + three.js scene + DOM HUD, driven by requestAnimationFrame.

import * as THREE from "three";
import worldText from "../../assets/export/world.json?raw";
import { createCameraRig } from "./camera";
import { createHud } from "./hud";
import { createInput } from "./input";
import { createCharacter, type Character, type Pose } from "./render/character";
import { buildEnvironment } from "./render/environment";
import { loadModels } from "./render/models";
import { createPost, qualityFrom } from "./render/post";
import { buildTown, toThree } from "./render/town";
import type { Effect, Explore, GameEvent, Look, Player, View, WorldData } from "./types";
import init, { Game } from "./wasm/game";

const PLAYER_LOOK: Look = { skin: "#e2bfa3", hair: "#6b4a2f", top: "#f1ece0", bottom: "#8a7d68", build: "Lean", height: 1.8 };

const element = (id: string): HTMLElement => {
  const e = document.getElementById(id);
  if (!e) throw new Error(`#${id} missing from index.html`);
  return e;
};

const poseOf = (player: Player, prevZ: number, dt: number, talking: boolean): Pose => {
  const m = player.motion;
  switch (m.kind) {
    case "Grounded": {
      const speed = Math.hypot(player.vel[0], player.vel[1]);
      if (talking) return { kind: "Talk", speaking: false };
      return speed < 0.25 ? { kind: "Idle" } : { kind: "Move", speed };
    }
    case "Airborne":
      return { kind: "Air", rising: m.velZ > 0 };
    case "Climbing":
      return { kind: "Climb", rate: dt > 0 ? (player.pos[2] - prevZ) / dt + Math.hypot(player.vel[0], player.vel[1]) : 0 };
    case "Mantling":
      return { kind: "Mantle", t: m.t };
    case "Swimming":
      return { kind: "Swim", speed: Math.hypot(player.vel[0], player.vel[1]) };
  }
};

/** Core heading (CCW from east) → three.js rotation about y for a model facing +z. */
const yawOf = (heading: number): number => heading + Math.PI / 2;

const main = async (): Promise<void> => {
  await init();
  const world = JSON.parse(worldText) as WorldData;
  const game = new Game(worldText, Date.now() >>> 0);

  const container = element("app");
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  const coarse = window.matchMedia("(pointer: coarse)").matches;
  // Phone screens are dense enough that 1.5× looks sharp, at about half the pixels of 2× or 3×.
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, coarse ? 1.5 : 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.7;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  container.appendChild(renderer.domElement);
  const rig = createCameraRig(world.spawn.facing);
  const resize = (): void => {
    const { clientWidth: w, clientHeight: h } = container;
    renderer.setSize(w, h);
    rig.resize(w / Math.max(h, 1));
  };
  resize();

  // Building the town takes a moment: show something first.
  const hudRoot = element("hud");
  hudRoot.innerHTML = `<div class="loading">Walking down to Parikia…</div>`;
  await new Promise((done) => setTimeout(done, 30));

  const scene = new THREE.Scene();
  const env = buildEnvironment(renderer, scene);
  const models = await loadModels();
  const town = buildTown(world, models);
  scene.add(town.group);

  const player = createCharacter(PLAYER_LOOK);
  scene.add(player.object);
  const locals: readonly Character[] = world.people.map((p) => {
    const c = createCharacter(p.look);
    c.object.position.copy(toThree(p.pos[0], p.pos[1], town.ground(p.pos[0], p.pos[1])));
    c.object.rotation.y = yawOf(p.facing);
    scene.add(c.object);
    return c;
  });

  const post = createPost(renderer, scene, rig.camera, qualityFrom(window.location.search, coarse));
  const resizeAll = (): void => {
    resize();
    post.resize(container.clientWidth, container.clientHeight);
  };
  window.addEventListener("resize", resizeAll);
  resizeAll();

  // Compile every shader before the first frame instead of stalling inside it.
  await renderer.compileAsync(scene, rig.camera);
  hudRoot.innerHTML = "";
  const hud = createHud(hudRoot, world);
  const input = createInput(window, renderer.domElement);

  // Development aid: ?at=<place id> or ?at=x,y starts there instead of at home; ?play skips the title.
  const params = new URLSearchParams(window.location.search);
  const at = params.get("at");
  const atPlace = world.places.find((p) => p.id === at)?.pos;
  const atCoords = at?.split(",").map(Number);
  const teleport: GameEvent | null = atPlace
    ? { kind: "Teleport", x: atPlace[0], y: atPlace[1] }
    : atCoords?.length === 2 && atCoords.every(Number.isFinite)
      ? { kind: "Teleport", x: atCoords[0] ?? 0, y: atCoords[1] ?? 0 }
      : null;

  const send = (event: GameEvent): readonly Effect[] => {
    const effects = game.send(event) as Effect[];
    const started = effects.some((e) => e.kind === "Started");
    return started && teleport ? [...effects, ...(game.send(teleport) as Effect[])] : effects;
  };
  input.onAction((action) => {
    switch (action) {
      case "Journal":
        hud.toggleJournal();
        return;
      case "Start":
        send({ kind: "Start" }).forEach(hud.effect);
        return;
      case "Jump":
      case "Interact":
      case "Drop":
        send({ kind: action }).forEach(hud.effect);
        return;
    }
  });
  renderer.domElement.addEventListener("click", () => send({ kind: "Start" }).forEach(hud.effect));

  const townCentre = toThree(-40, -20, 0);
  const shown = new THREE.Vector3();
  let prevZ = 0;
  let last = performance.now();
  let clock = 0;

  const frame = (now: number): void => {
    const dt = Math.min((now - last) / 1000, 0.25);
    last = now;
    clock += dt;

    const look = input.look();
    rig.look(look.x, look.y);
    rig.zoom(input.zoom());
    // Camera-relative stick → world direction (core x east, y north).
    const yaw = rig.yaw();
    const stick = input.move();
    const fx = Math.cos(yaw);
    const fy = Math.sin(yaw);
    send({ kind: "Move", x: fx * stick.y + fy * stick.x, y: fy * stick.y - fx * stick.x, pace: input.pace() }).forEach(hud.effect);
    (game.advance(dt) as Effect[]).forEach(hud.effect);

    const view = game.view() as View;
    const phase = view.phase;
    switch (phase.kind) {
      case "Title":
        player.object.visible = false;
        rig.flyby(townCentre, clock);
        env.follow(townCentre);
        break;
      case "Exploring": {
        player.object.visible = true;
        const p = phase.player;
        const prev = game.previous();
        const a = game.alpha();
        const lerp = (i: number): number => (prev[i] ?? 0) + ((p.pos[i] ?? 0) - (prev[i] ?? 0)) * a;
        shown.copy(toThree(lerp(0), lerp(1), lerp(2)));
        player.object.position.copy(shown);
        player.object.rotation.y = yawOf(p.heading);
        const talkingTo = phase.activity.kind === "Talking" ? phase.activity.person : -1;
        player.update(poseOf(p, prevZ, dt, talkingTo >= 0), dt);
        prevZ = p.pos[2];
        animateLocals(phase, talkingTo, dt);
        rig.follow(shown, dt, town.solids, town.ground);
        env.follow(shown);
        break;
      }
    }
    if (phase.kind === "Title") locals.forEach((c) => c.update({ kind: "Idle" }, dt));
    town.animate(clock);
    env.animate(clock);
    hud.render(view, yaw);
    input.context(view);
    post.render();
    requestAnimationFrame(frame);
  };

  const animateLocals = (explore: Explore, talkingTo: number, dt: number): void => {
    locals.forEach((c, i) => {
      const person = world.people[i];
      if (!person) return;
      const talking = i === talkingTo;
      const [px, py] = explore.player.pos;
      const want = talking ? Math.atan2(py - person.pos[1], px - person.pos[0]) : person.facing;
      const target = yawOf(want);
      const diff = Math.atan2(Math.sin(target - c.object.rotation.y), Math.cos(target - c.object.rotation.y));
      c.object.rotation.y += diff * (1 - Math.exp(-dt * 6));
      c.update(talking ? { kind: "Talk", speaking: true } : { kind: "Idle" }, dt);
    });
  };

  if (params.has("play")) send({ kind: "Start" }).forEach(hud.effect);
  requestAnimationFrame(frame);
};

main().catch((err: unknown) => {
  console.error(err);
  element("hud").textContent = "Failed to start — see console.";
});
