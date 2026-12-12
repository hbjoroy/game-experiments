// DOM overlay: title card, interaction prompt, dialogue, discovery toasts, journal and minimap.

import type { BaseData, Effect, Explore, Familiarity, Prompt, View } from "./types";
import { CELL, assertNever } from "./types";
import { heightField } from "./render/terrain";
import { decodeTerrain } from "./render/town";

/** Minimap colours per terrain cell value. */
const MAP_COLOURS: Readonly<Record<number, readonly [number, number, number]>> = {
  [CELL.Paved]: [227, 214, 184],
  [CELL.Pier]: [169, 165, 156],
  [CELL.Scrub]: [196, 186, 146],
  [CELL.Grass]: [170, 190, 120],
  [CELL.Sand]: [238, 224, 186],
  [CELL.Wood]: [120, 150, 96],
  [CELL.Dirt]: [200, 172, 136],
  [CELL.Courtyard]: [236, 230, 214],
  [CELL.Garden]: [146, 172, 104],
};

export type Hud = {
  /** `ready`: whether the world around the player has arrived (the game waits until it has). */
  readonly render: (view: View, cameraYaw: number, ready: boolean) => void;
  readonly effect: (effect: Effect) => void;
  readonly toggleJournal: () => void;
};

const el = <K extends keyof HTMLElementTagNameMap>(tag: K, className: string, parent: HTMLElement): HTMLElementTagNameMap[K] => {
  const e = document.createElement(tag);
  e.className = className;
  parent.appendChild(e);
  return e;
};

const FAMILIARITY_LABEL: Record<Familiarity, string> = {
  Stranger: "a stranger",
  Acquainted: "an acquaintance",
  Friend: "a friend",
};

const linesFor = (world: BaseData, person: number, f: Familiarity): readonly string[] => {
  const lines = world.people[person]?.lines;
  if (!lines) return [];
  switch (f) {
    case "Stranger":
      return lines.stranger;
    case "Acquainted":
      return lines.acquainted;
    case "Friend":
      return lines.friend;
  }
};

const MAP_SCALE = 1; // pixels per metre in the pre-rendered map
const MINIMAP = 200;

/** The whole town at MAP_SCALE: terrain with hillshade, paths, then the buildings layer. */
const renderMap = (world: BaseData, buildings: CanvasImageSource): HTMLCanvasElement => {
  const { min, max } = world.bounds;
  const w = Math.ceil((max[0] - min[0]) * MAP_SCALE);
  const h = Math.ceil((max[1] - min[1]) * MAP_SCALE);
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (!ctx) return canvas;
  const px = (x: number, y: number): readonly [number, number] => [(x - min[0]) * MAP_SCALE, (max[1] - y) * MAP_SCALE];
  ctx.fillStyle = "#2b6f93";
  ctx.fillRect(0, 0, w, h);
  const t = world.terrain;
  const cells = decodeTerrain(t);
  const ground = heightField(world.elevation);
  ctx.fillStyle = "#e3d6b8";
  cells.forEach((v, i) => {
    if (v === 0) return;
    const c = i % t.cols;
    const r = Math.floor(i / t.cols);
    const [x, y] = px(t.origin[0] + c * t.cell, t.origin[1] + (r + 1) * t.cell);
    // Hillshade (light from the north-west) and a faint green tint with altitude.
    const wx = t.origin[0] + (c + 0.5) * t.cell;
    const wy = t.origin[1] + (r + 0.5) * t.cell;
    const h = ground(wx, wy);
    const dzdx = (ground(wx + 4, wy) - ground(wx - 4, wy)) / 8;
    const dzdy = (ground(wx, wy + 4) - ground(wx, wy - 4)) / 8;
    const light = Math.min(1.12, Math.max(0.7, 1 + (dzdy - dzdx) * 1.6));
    const tint = Math.min(1, h / 45);
    const [cr, cg, cb] = MAP_COLOURS[v] ?? [227, 214, 184];
    ctx.fillStyle = `rgb(${Math.round((cr - 20 * tint) * light)}, ${Math.round((cg - 4 * tint) * light)}, ${Math.round((cb - 26 * tint) * light)})`;
    ctx.fillRect(x, y, t.cell * MAP_SCALE + 0.5, t.cell * MAP_SCALE + 0.5);
  });
  ctx.strokeStyle = "#c9b994";
  ctx.lineCap = "round";
  world.paths.forEach((p) => {
    ctx.lineWidth = p.width * MAP_SCALE;
    ctx.beginPath();
    p.points.forEach(([x, y], i) => {
      const [a, b] = px(x, y);
      if (i === 0) ctx.moveTo(a, b);
      else ctx.lineTo(a, b);
    });
    ctx.stroke();
  });
  // Buildings come pre-drawn at the same scale and origin (map.png, docs/streaming.md): the
  // client holds only the buildings near the player, but the map shows the whole town.
  ctx.drawImage(buildings, 0, 0, w, h);
  return canvas;
};

/** `buildings`: the minimap layer from the world server (map.png). */
export const createHud = (root: HTMLElement, world: BaseData, buildings: CanvasImageSource): Hud => {
  const title = el("div", "title", root);
  title.innerHTML = `
    <h1>Parikia</h1>
    <p class="sub">Paros · a summer morning</p>
    <p class="start"><span class="desk">Click or press Enter</span><span class="mob">Tap</span> to step outside</p>
    <div class="controls touch-help">
      <span><b>Left thumb</b> move · push past the ring to free-run</span><span><b>Right thumb</b> look · pinch to zoom</span>
    </div>
    <div class="controls desk-help">
      <span><b>WASD</b> move</span><span><b>Mouse</b> look</span><span><b>Shift</b> free-run: climb walls, leap roofs</span>
      <span><b>Space</b> jump / kick off wall</span><span><b>E</b> talk</span><span><b>X</b> let go</span>
      <span><b>C</b> walk / jog</span><span><b>J</b> journal</span>
    </div>`;
  const prompt = el("div", "prompt", root);
  const dialogue = el("div", "dialogue", root);
  const toasts = el("div", "toasts", root);
  const journal = el("div", "journal", root);
  const mapBox = el("div", "minimap", root);
  const mini = el("canvas", "", mapBox);
  mini.width = MINIMAP;
  mini.height = MINIMAP;
  // Unobtrusive: a walk into a tile that has not arrived yet pauses the player for a moment.
  const streaming = el("div", "streaming hidden", root);
  streaming.textContent = "loading…";
  const attribution = el("div", "attribution", root);
  attribution.textContent = world.attribution;
  const fullMap = renderMap(world, buildings);
  let journalOpen = false;
  let last: Explore | null = null;
  let journalKey = "";
  let dialogueKey = "";

  const toast = (heading: string, body: string): void => {
    const t = el("div", "toast", toasts);
    t.innerHTML = `<b></b><span></span>`;
    const [b, s] = [t.querySelector("b"), t.querySelector("span")];
    if (b) b.textContent = heading;
    if (s) s.textContent = body;
    setTimeout(() => t.classList.add("fade"), 6000);
    setTimeout(() => t.remove(), 7000);
  };

  const effect = (e: Effect): void => {
    switch (e.kind) {
      case "Discovered": {
        const place = world.places[e.place];
        if (place) toast(`${place.name} · ${place.nameEl}`, place.blurb);
        break;
      }
      case "ConversationEnded": {
        const person = world.people[e.person];
        if (person) toast(person.name, `now thinks of you as ${FAMILIARITY_LABEL[e.familiarity]}.`);
        break;
      }
      case "Started":
        title.classList.add("hidden");
        break;
      case "Jumped":
      case "Landed":
      case "StartedClimbing":
      case "Splashed":
      case "ConversationStarted":
        break;
      default:
        assertNever(e);
    }
  };

  const promptText = (p: Prompt): string => {
    switch (p.kind) {
      case "Nothing":
        return "";
      case "Talk":
        return `<b class="key">E</b> talk to ${world.people[p.person]?.name ?? "them"}`;
      case "Continue":
        return "";
    }
  };

  const renderJournal = (explore: Explore): void => {
    const places = world.places
      .map((p, i) => (explore.journal.includes(i) ? `<li><b>${p.name}</b> <i>${p.nameEl}</i></li>` : `<li class="unknown">???</li>`))
      .join("");
    const people = world.people
      .map((p, i) => {
        const f = explore.familiarity[i] ?? "Stranger";
        return `<li><b>${p.name}</b>, ${p.role} <i>— ${FAMILIARITY_LABEL[f]}</i></li>`;
      })
      .join("");
    journal.innerHTML = `<h2>Journal</h2><h3>Places (${explore.journal.length}/${world.places.length})</h3><ul>${places}</ul><h3>People</h3><ul>${people}</ul><p class="hint">J to close</p>`;
  };

  const drawMinimap = (explore: Explore, yaw: number): void => {
    const ctx = mini.getContext("2d");
    if (!ctx) return;
    const [x, y] = explore.player.pos;
    const { min, max } = world.bounds;
    const cx = (x - min[0]) * MAP_SCALE;
    const cy = (max[1] - y) * MAP_SCALE;
    const zoom = 1.6;
    ctx.save();
    ctx.fillStyle = "#2b6f93";
    ctx.fillRect(0, 0, MINIMAP, MINIMAP);
    ctx.translate(MINIMAP / 2, MINIMAP / 2);
    ctx.scale(zoom, zoom);
    ctx.drawImage(fullMap, -cx, -cy);
    world.places.forEach((p, i) => {
      const known = explore.journal.includes(i);
      ctx.fillStyle = known ? "#d9a21b" : "rgba(30,30,30,0.55)";
      ctx.beginPath();
      ctx.arc((p.pos[0] - min[0]) * MAP_SCALE - cx, (max[1] - p.pos[1]) * MAP_SCALE - cy, known ? 3 : 2.5, 0, Math.PI * 2);
      ctx.fill();
    });
    world.people.forEach((p) => {
      ctx.fillStyle = "#c2304a";
      ctx.beginPath();
      ctx.arc((p.pos[0] - min[0]) * MAP_SCALE - cx, (max[1] - p.pos[1]) * MAP_SCALE - cy, 2.2, 0, Math.PI * 2);
      ctx.fill();
    });
    // Player arrow, pointing along the heading (canvas y grows down).
    ctx.rotate(-explore.player.heading);
    ctx.fillStyle = "#14213d";
    ctx.beginPath();
    ctx.moveTo(6, 0);
    ctx.lineTo(-4, 3.5);
    ctx.lineTo(-2, 0);
    ctx.lineTo(-4, -3.5);
    ctx.closePath();
    ctx.fill();
    ctx.restore();
    // View cone direction marker on the rim.
    ctx.strokeStyle = "rgba(255,255,255,0.9)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(MINIMAP / 2, MINIMAP / 2, MINIMAP / 2 - 3, -yaw - 0.3, -yaw + 0.3);
    ctx.stroke();
  };

  const render = (view: View, yaw: number, ready: boolean): void => {
    const { phase } = view;
    streaming.classList.toggle("hidden", phase.kind !== "Exploring" || ready);
    switch (phase.kind) {
      case "Title":
        prompt.innerHTML = "";
        dialogue.classList.remove("open");
        mapBox.classList.add("hidden");
        return;
      case "Exploring":
        break;
      default:
        assertNever(phase);
    }
    mapBox.classList.remove("hidden");
    title.classList.add("hidden");
    prompt.innerHTML = promptText(view.prompt);
    const a = phase.activity;
    switch (a.kind) {
      case "Talking": {
        const person = world.people[a.person];
        const f = phase.familiarity[a.person] ?? "Stranger";
        const line = linesFor(world, a.person, f)[a.line] ?? "";
        const key = `${a.person}:${f}:${a.line}`;
        if (key === dialogueKey) break;
        dialogueKey = key;
        dialogue.innerHTML = `<div class="who"></div><div class="role"></div><div class="line"></div><div class="next"><b class="key">E</b> continue · move to leave</div>`;
        const [who, role, text] = [".who", ".role", ".line"].map((s) => dialogue.querySelector(s));
        if (who) who.textContent = person?.name ?? "";
        if (role) role.textContent = person?.role ?? "";
        if (text) text.textContent = line;
        dialogue.classList.add("open");
        break;
      }
      case "Roaming":
        dialogue.classList.remove("open");
        dialogueKey = "";
        break;
      default:
        assertNever(a);
    }
    const key = `${phase.journal.join(",")}|${phase.familiarity.join(",")}`;
    if (journalOpen && key !== journalKey) {
      journalKey = key;
      renderJournal(phase);
    }
    last = phase;
    drawMinimap(phase, yaw);
  };

  return {
    render,
    effect,
    toggleJournal: () => {
      journalOpen = !journalOpen;
      journal.classList.toggle("open", journalOpen);
      if (journalOpen && last) renderJournal(last);
    },
  };
};
