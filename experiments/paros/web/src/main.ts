// Wiring: wasm core + three.js scene + DOM HUD, driven by requestAnimationFrame.

import * as THREE from "three";
import { createCameraRig, type Shot } from "./camera";
import { connectGames, type Games } from "./games";
import { createHud } from "./hud";
import { createInput } from "./input";
import type { Pose } from "./render/character";
import { createPerson, type Person } from "./render/people";
import { choosePlayer, chosenPlayer, type PlayerChoice } from "./player";
import { mountChooser } from "./chooser";
import { backdropMesh } from "./render/backdrop";
import { buildHome } from "./render/home";
import { buildEnvironment } from "./render/environment";
import { loadModels } from "./render/models";
import { createPost, qualityFrom } from "./render/post";
import { waterKiosk } from "./render/kiosk";
import { createSupplies, inHand, inKitchen } from "./render/water";
import { buildTown, toThree } from "./render/town";
import { createStreaming, DEFAULT_OPTIONS, type StreamStats, type StreamingOptions } from "./streaming";
import type { BaseData, Effect, Explore, GameEvent, HomePlan, Look, Neighbourhood, Player, Vec2, View } from "./types";
import init, { body_scale, Game } from "./wasm/game";
import { fetchBackdrop, fetchBase, fetchManifest } from "./world";
// The home's neighbourhood is small and hand-written: it ships with the client, not the world server.
import neighbourhoodText from "../../assets/source/neighbourhood.json?raw";
// So does the inside of the home itself: its walls and furniture for the core, its model with the models.
import homeText from "../../assets/export/home.json?raw";
import { registerOffline } from "./pwa";

declare global {
  interface Window {
    /** Development readout (`?stats`, or always under `vite dev`): what the device holds. */
    __stream?: StreamStats & { readonly geometries: number; readonly textures: number; readonly drawn: number; readonly calls: number };
    /** Development aid with `?stats`: send the core an event, e.g. `{ kind: "Teleport", x, y }`. */
    __send?: (event: GameEvent) => readonly Effect[];
    /** Development aid with `?stats`: turn the camera to a yaw (degrees, counter-clockwise from
     * east) and a pitch (radians, down). */
    __aim?: (yaw: number, pitch: number) => void;
  }
}

const element = (id: string): HTMLElement => {
  const e = document.getElementById(id);
  if (!e) throw new Error(`#${id} missing from index.html`);
  return e;
};

const poseOf = (player: Player, prevZ: number, dt: number, talking: boolean): Pose => {
  const m = player.motion;
  switch (m.kind) {
    case "Lying":
      return { kind: "Lie" };
    case "GettingUp":
      return { kind: "Rise", t: m.t };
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

const shotOf = (view: View, player: Player): Shot => {
  if (player.motion.kind === "Lying") return "Bed";
  return view.setting.kind === "Indoors" ? "Room" : "Open";
};

/** Exposure out in the sun, and with eyes used to the shade of a room. */
const EXPOSURE: Readonly<Record<View["setting"]["kind"], number>> = { Outdoors: 0.7, Indoors: 0.85 };

/** Core heading (CCW from east) → three.js rotation about y for a model facing +z. */
const yawOf = (heading: number): number => heading + Math.PI / 2;

/** What the title fly-by circles (core x, y). */
const TOWN_CENTRE: Vec2 = [-40, -20];

/** `?near=<tiles>` (development) overrides how far the detailed town reaches, e.g. `?near=7` to
 * hold every tile and compare memory; the budget grows with it. */
const streamingOptions = (params: URLSearchParams): StreamingOptions => {
  const near = Number(params.get("near"));
  return params.has("near") && Number.isInteger(near) && near >= 1
    ? { ...DEFAULT_OPTIONS, near, budget: (2 * near + 3) ** 2 }
    : DEFAULT_OPTIONS;
};

const sleep = (ms: number): Promise<void> => new Promise((done) => setTimeout(done, ms));

const main = async (): Promise<void> => {
  // The base world, the low-detail town and the shared models come first; the detailed town
  // streams in tile by tile (streaming.ts).
  const manifest = await fetchManifest();
  const basePromise = fetchBase(manifest);
  const [, base, models] = await Promise.all([init(), basePromise, loadModels(basePromise.then((b) => b.far))]);
  const neighbourhood = JSON.parse(neighbourhoodText) as Neighbourhood;
  // The core appends the neighbours after the town's people, and so does the client: a person's
  // index is their id on both sides.
  const world: BaseData = { ...base.data, people: [...base.data.people, ...neighbourhood.people] };
  const game = new Game(base.text, Date.now() >>> 0);
  game.add_neighbourhood(neighbourhoodText);
  game.add_home(homeText);
  const homePlan = JSON.parse(homeText) as HomePlan;
  const params = new URLSearchParams(window.location.search);
  const stats = import.meta.env.DEV || params.has("stats");

  const container = element("app");
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  const coarse = window.matchMedia("(pointer: coarse)").matches;
  // Phone screens are dense enough that 1.5× looks sharp, at about half the pixels of 2× or 3×.
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, coarse ? 1.5 : 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = EXPOSURE.Outdoors;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  // The readout counts triangles over every pass of a frame (shadows, reflection, AO), so the
  // frame resets the counters itself.
  renderer.info.autoReset = !stats;
  container.appendChild(renderer.domElement);
  // The core says how big people are; the heights in the data are those of real people.
  const bodyScale = body_scale();
  const drawn = (look: Look): Look => ({ ...look, height: look.height * bodyScale });
  const rig = createCameraRig(homePlan.bed.look, bodyScale);
  // Development aid: ?view=<yaw°>,<pitch>,<zoom> aims the camera (yaw counter-clockwise from east,
  // pitch in radians down from level, zoom as wheel steps out) for repeatable screenshots.
  const view = params.get("view")?.split(",").map(Number) ?? [];
  if (view.length >= 1 && view.every(Number.isFinite)) {
    rig.aim(THREE.MathUtils.degToRad(view[0] ?? 0), view[1] ?? 0.32);
    rig.zoom((view[2] ?? 0) * 0.12);
  }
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
  const quality = qualityFrom(window.location.search, coarse);
  const town = buildTown(world, models, quality === "Lite");
  scene.add(town.group);
  const home = buildHome(models.home, homePlan);
  scene.add(home.group);
  const carried = createSupplies();
  const streaming = createStreaming(manifest, town, game, streamingOptions(params));
  // The distant hills arrive when they arrive: nothing waits for them. (`?backdrop=0`, a development
  // aid, leaves them out, to measure what they cost.)
  const backdropInfo = params.get("backdrop") === "0" ? undefined : manifest.backdrop;
  if (backdropInfo)
    fetchBackdrop(backdropInfo)
      .then((heights) => scene.add(backdropMesh(backdropInfo, heights, world.terrain, quality === "Lite")))
      .catch((e: unknown) => console.warn("backdrop:", e));

  const chosen = chosenPlayer(params);
  const become = (choice: PlayerChoice): Person => {
    const person = createPerson(choice.id, drawn(choice.look));
    person.attend(0);
    scene.add(person.object);
    return person;
  };
  // Replaced when another character is picked on the title card.
  let player = become(chosen);
  // Development aid: ?player=0 hides the player, for screenshots of what stands behind them.
  const playerShown = params.get("player") !== "0";
  const locals: readonly Person[] = world.people.map((p) => {
    const c = createPerson(p.id, drawn(p.look));
    c.object.position.copy(toThree(p.pos[0], p.pos[1], town.ground(p.pos[0], p.pos[1])));
    c.object.rotation.y = yawOf(p.facing);
    scene.add(c.object);
    return c;
  });

  const kiosk = waterKiosk();
  const [kx, ky] = neighbourhood.kiosk.pos;
  kiosk.position.copy(toThree(kx, ky, town.ground(kx, ky)));
  kiosk.rotation.y = yawOf(neighbourhood.kiosk.facing);
  scene.add(kiosk);

  const aoBox = new THREE.Box3(
    new THREE.Vector3(world.bounds.min[0] - 50, -30, -(world.bounds.max[1] + 50)),
    new THREE.Vector3(world.bounds.max[0] + 50, 400, -(world.bounds.min[1] - 50)),
  );
  const post = createPost(renderer, scene, rig.camera, quality, aoBox);
  const resizeAll = (): void => {
    resize();
    post.resize(container.clientWidth, container.clientHeight);
  };
  window.addEventListener("resize", resizeAll);
  resizeAll();

  // Development aid: ?at=<place id> or ?at=x,y starts there instead of in bed (?at=x,y,z: on the
  // highest floor below z, so inside a house); ?play skips the title.
  const at = params.get("at");
  const atPlace = world.places.find((p) => p.id === at)?.pos;
  const atCoords = at?.split(",").map(Number);
  const teleport: GameEvent | null = atPlace
    ? { kind: "Teleport", x: atPlace[0], y: atPlace[1] }
    : atCoords && (atCoords.length === 2 || atCoords.length === 3) && atCoords.every(Number.isFinite)
      ? { kind: "Teleport", x: atCoords[0] ?? 0, y: atCoords[1] ?? 0, ...(atCoords[2] === undefined ? {} : { below: atCoords[2] }) }
      : null;

  // Where the player will appear once the title card goes: its 3×3 tiles are held from the start
  // and stream in behind the title card, so play normally begins in a world that has arrived (and
  // the core waits for it if not).
  const arrival: Vec2 = teleport?.kind === "Teleport" ? [teleport.x, teleport.y] : world.spawn.pos;
  const play = params.has("play");

  // Wait for the tiles the first frame shows: under the fly-by, or (skipping the title) at the
  // arrival point. The rest of the near window keeps streaming in afterwards.
  const first: Vec2 = play ? arrival : TOWN_CENTRE;
  while (!streaming.holds(first)) {
    streaming.update(first, play ? [] : [arrival], performance.now());
    await sleep(50);
  }
  // Compile every shader before the first frame instead of stalling inside it (the loaded tiles
  // use every material a tile can).
  await renderer.compileAsync(scene, rig.camera);
  hudRoot.innerHTML = "";
  const hud = createHud(hudRoot, world, base.map, (index) => choose(index));
  const titleCard = hudRoot.querySelector(".title");
  if (titleCard) {
    mountChooser(titleCard, chosen, (choice) => {
      choosePlayer(choice.id);
      scene.remove(player.object);
      player.dispose();
      player = become(choice);
    });
  }
  const input = createInput(window, renderer.domElement);

  // The shared leaderboard ranks the day: stars first, then the money left. A day that starts
  // somewhere else than at home (`?at=`) is for development and does not count.
  let games: Games | undefined;
  let day: "Idle" | "Running" | "Over" = "Idle";
  void connectGames("paros").then((connected) => {
    if (!connected || teleport) return;
    games = connected;
    hud.scores(games.board(), games.result());
    if (day === "Running") games.started();
  });

  const send = (event: GameEvent): readonly Effect[] => {
    const effects = game.send(event) as Effect[];
    const started = effects.some((e) => e.kind === "Started");
    return started && teleport ? [...effects, ...(game.send(teleport) as Effect[])] : effects;
  };
  if (stats) {
    window.__send = send;
    window.__aim = (yaw, pitch) => rig.aim(THREE.MathUtils.degToRad(yaw), pitch);
  }
  // The light follows the day: gold once the morning's errand is done.
  const effect = (e: Effect): void => {
    if (e.kind === "EveningFell") {
      env.light("Evening");
      home.light("Evening");
    }
    if (e.kind === "Started") {
      day = "Running";
      games?.started();
    }
    hud.effect(e);
  };
  const choose = (index: number): void => send({ kind: "Choose", index }).forEach(effect);
  input.onChoose(choose);
  input.onAction((action) => {
    if (games?.busy()) return;
    switch (action) {
      case "Journal":
        hud.toggleJournal();
        return;
      case "Start":
        if (!hud.dismiss()) send({ kind: "Start" }).forEach(effect);
        return;
      case "Interact":
        if (!hud.dismiss()) send({ kind: "Interact" }).forEach(effect);
        return;
      case "Jump":
      case "Drop":
        send({ kind: action }).forEach(effect);
        return;
    }
  });
  renderer.domElement.addEventListener("click", () => send({ kind: "Start" }).forEach(effect));

  const townCentre = toThree(TOWN_CENTRE[0], TOWN_CENTRE[1], 0);
  const shown = new THREE.Vector3();
  let prevZ = 0;
  let last = performance.now();
  let clock = 0;

  const frame = (now: number): void => {
    const dt = Math.min((now - last) / 1000, 0.25);
    last = now;
    clock += dt;
    if (stats) renderer.info.reset();

    const look = input.look();
    rig.look(look.x, look.y);
    rig.zoom(input.zoom());
    // Camera-relative stick → world direction (core x east, y north).
    const yaw = rig.yaw();
    const stick = input.move();
    const fx = Math.cos(yaw);
    const fy = Math.sin(yaw);
    send({ kind: "Move", x: fx * stick.y + fy * stick.x, y: fy * stick.y - fx * stick.x, pace: input.pace() }).forEach(effect);
    (game.advance(dt) as Effect[]).forEach(effect);

    const view = game.view() as View;
    const phase = view.phase;
    switch (phase.kind) {
      case "Title":
        streaming.update(TOWN_CENTRE, [arrival], now);
        player.object.visible = false;
        rig.flyby(townCentre, clock);
        env.follow(townCentre);
        break;
      case "Exploring": {
        const p = phase.player;
        streaming.update([p.pos[0], p.pos[1]], [], now);
        const prev = game.previous();
        const a = game.alpha();
        const lerp = (i: number): number => (prev[i] ?? 0) + ((p.pos[i] ?? 0) - (prev[i] ?? 0)) * a;
        shown.copy(toThree(lerp(0), lerp(1), lerp(2)));
        player.object.position.copy(shown);
        player.object.rotation.y = yawOf(p.heading);
        home.sleeper(p.motion);
        home.water(inKitchen(phase.day.stage));
        const load = inHand(phase.day.stage);
        carried.show(load);
        player.carry(load && carried.object);
        const talkingTo = phase.activity.kind === "Talking" ? phase.activity.person : -1;
        player.update(poseOf(p, prevZ, dt, talkingTo >= 0), dt);
        prevZ = p.pos[2];
        animateLocals(phase, talkingTo, dt);
        // Someone lying down is looked at in the middle: their feet are at `shown`.
        const shot = shotOf(view, p);
        const middle = shot === "Bed" ? toThree(-Math.cos(p.heading) * 0.95 * bodyScale, -Math.sin(p.heading) * 0.95 * bodyScale, 0) : new THREE.Vector3();
        rig.follow(middle.add(shown), dt, [...streaming.solids(), ...home.solids], town.ground, shot);
        player.object.visible = playerShown && rig.showsPlayer();
        renderer.toneMappingExposure += (EXPOSURE[view.setting.kind] - renderer.toneMappingExposure) * (1 - Math.exp(-dt * 2));
        env.follow(shown);
        break;
      }
    }
    if (phase.kind === "Title") locals.forEach((c) => c.update({ kind: "Idle" }, dt));
    streaming.animate(clock);
    env.animate(clock);
    hud.render(view, yaw, game.ready());
    if (day === "Running" && view.day?.summary) {
      day = "Over";
      games?.finished(view.day.summary.stars * 10_000 + view.day.purse);
    }
    input.context(view);
    post.render();
    if (stats) {
      const { memory, render } = renderer.info;
      window.__stream = { ...streaming.stats(), geometries: memory.geometries, textures: memory.textures, drawn: render.triangles, calls: render.calls };
    }
    requestAnimationFrame(frame);
  };

  const animateLocals = (explore: Explore, talkingTo: number, dt: number): void => {
    locals.forEach((c, i) => {
      const person = world.people[i];
      if (!person) return;
      const talking = i === talkingTo;
      const [px, py] = explore.player.pos;
      c.attend(Math.hypot(px - person.pos[0], py - person.pos[1]));
      const want = talking ? Math.atan2(py - person.pos[1], px - person.pos[0]) : person.facing;
      const target = yawOf(want);
      const diff = Math.atan2(Math.sin(target - c.object.rotation.y), Math.cos(target - c.object.rotation.y));
      c.object.rotation.y += diff * (1 - Math.exp(-dt * 6));
      c.update(talking ? { kind: "Talk", speaking: true } : { kind: "Idle" }, dt);
    });
  };

  if (play) send({ kind: "Start" }).forEach(effect);
  // For measuring start-up (what was downloaded before the first frame: resource timings up to it).
  performance.mark("paros:first-frame");
  requestAnimationFrame(frame);
};

registerOffline();
main().catch((err: unknown) => {
  console.error(err);
  element("hud").textContent = "Failed to start — see console.";
});
