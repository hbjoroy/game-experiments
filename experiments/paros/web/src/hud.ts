// DOM overlay: title card, interaction prompt, dialogue, discovery toasts, journal and minimap.

import type { BaseData, DayView, Dish, Effect, Explore, Fact, Familiarity, Prompt, Summary, View } from "./types";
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
  /** Close the terrace card if it is up; whether there was one to close. */
  readonly dismiss: () => boolean;
  /** Put the shared leaderboard on the title card, and what became of the day on the terrace card. */
  readonly scores: (board: HTMLElement, result: HTMLElement) => void;
};

const euros = (cents: number): string => `€${(cents / 100).toFixed(2)}`;

const escapeHtml = (text: string): string =>
  text.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c] ?? c);

const DISH_TOAST: Readonly<Record<Dish, readonly [string, string]>> = {
  Swordfish: ["Swordfish", "A thick steak, a wedge of lemon. Fine. A little dry."],
  RedMullet: ["Barbounia", "Six small red mullet, crisp from the pan, eaten with your fingers."],
  Salad: ["A Greek salad", "Tomatoes that taste of tomato, and a carafe of cold house wine."],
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

/** `buildings`: the minimap layer from the world server (map.png); `choose`: the player picked
 * option `index` of the choices on screen. */
export const createHud = (root: HTMLElement, world: BaseData, buildings: CanvasImageSource, choose: (index: number) => void): Hud => {
  const title = el("div", "title", root);
  title.innerHTML = `
    <h1>Parikia</h1>
    <p class="sub">Paros · a summer morning</p>
    <p class="start"><span class="desk">Click or press Enter</span><span class="mob">Tap</span> to wake up</p>
    <div class="controls touch-help">
      <span><b>Left thumb</b> move · push past the ring to free-run</span><span><b>Right thumb</b> look · pinch to zoom</span>
    </div>
    <div class="controls desk-help">
      <span><b>WASD</b> move</span><span><b>Mouse</b> look</span><span><b>Shift</b> free-run: climb walls, leap roofs</span>
      <span><b>Space</b> jump / kick off wall</span><span><b>E</b> talk</span><span><b>X</b> let go</span>
      <span><b>C</b> walk / jog</span><span><b>J</b> journal</span><span><b>1–4</b> choose</span>
    </div>`;
  const errand = el("div", "errand hidden", root);
  errand.innerHTML = `<div class="purse"></div><div class="objective"></div>`;
  // Above the touch layer, so that the options can be tapped.
  const choices = el("div", "choices", document.body);
  choices.addEventListener("click", (e) => {
    const button = e.target instanceof Element ? e.target.closest("button[data-index]") : null;
    const index = Number(button?.getAttribute("data-index"));
    if (button && Number.isInteger(index)) choose(index);
  });
  const terrace = el("div", "terrace", document.body);
  terrace.addEventListener("click", (e) => {
    if (e.target instanceof Element && e.target.closest("button")) dismiss();
  });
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
  let lastDay: DayView | null = null;
  let journalKey = "";
  let dialogueKey = "";
  let errandKey = "";
  let choicesKey = "";
  // The terrace card comes up once when the day ends; after that it lives in the journal.
  let terraceShown = false;
  let dayResult: HTMLElement | null = null;
  let unannounced: readonly Fact[] = [];

  const dismiss = (): boolean => {
    const open = terrace.classList.contains("open");
    terrace.classList.remove("open");
    return open;
  };

  const summaryHtml = (s: Summary): string => {
    const stars = "★".repeat(s.stars) + "☆".repeat(Math.max(0, 5 - s.stars));
    const lines = s.lines.map((l) => `<li class="${l.star ? "won" : "lost"}"><i>${l.star ? "★" : "·"}</i>${escapeHtml(l.text)}</li>`).join("");
    return `<div class="stars">${stars}</div><ul>${lines}</ul><p class="spent">The day cost ${euros(s.spent)}.</p>`;
  };

  const renderDay = (day: DayView): void => {
    const key = `${day.objective}|${day.purse}`;
    if (key !== errandKey) {
      errandKey = key;
      const [purse, objective] = [".purse", ".objective"].map((s) => errand.querySelector(s));
      if (purse) purse.textContent = euros(day.purse);
      if (objective) objective.textContent = day.objective;
    }
    const menu = `${day.heading}|${day.options.map((o) => o.label).join("|")}`;
    if (menu !== choicesKey) {
      choicesKey = menu;
      const open = day.options.length > 0;
      choices.classList.toggle("open", open);
      if (open) {
        // The mouse was steering the camera: give it back, so the options can be clicked.
        document.exitPointerLock?.();
        const rows = day.options
          .map((o, i) => `<button type="button" data-index="${i}"><b class="key">${i + 1}</b><span>${escapeHtml(o.label)}</span>${o.cost > 0 ? `<em>${euros(o.cost)}</em>` : ""}</button>`)
          .join("");
        choices.innerHTML = `<div class="heading">${escapeHtml(day.heading)}</div>${rows}<div class="next">move to leave</div>`;
      }
    }
    if (unannounced.length > 0) {
      day.notebook.filter((n) => unannounced.includes(n.fact)).forEach((n) => toast(`In your notebook: ${n.title}`, n.text));
      unannounced = unannounced.filter((f) => !day.notebook.some((n) => n.fact === f));
    }
    if (day.summary && !terraceShown) {
      terraceShown = true;
      terrace.innerHTML = `<h2>Evening on the terrace</h2>${summaryHtml(day.summary)}<p class="tomorrow">Tomorrow you will know a little more. The town is still yours to wander tonight.</p><button type="button">Good night</button>`;
      if (dayResult) terrace.querySelector("button")?.before(dayResult);
      terrace.classList.add("open");
    }
  };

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
      case "Learned":
        // The words are the core's, and arrive with the next view (renderDay).
        unannounced = [...unannounced, e.fact];
        break;
      case "Paid":
        toast(`Paid ${euros(e.amount)}`, "");
        break;
      case "CannotAfford":
        toast("Not enough money", "You count your coins twice. No.");
        break;
      case "TookBottles":
        toast("Empty bottles", "A crate of six, rattling as you walk.");
        break;
      case "GotWater":
        if (e.source === "Filtered") toast("Six full bottles", "Cold, and it tastes of nothing at all. Fifty cents.");
        else toast("A six-pack of water", "Nine kilos of plastic, cutting into your fingers.");
        break;
      case "EveningFell":
        toast("Evening", "Water in the kitchen. The afternoon goes by in the shade; now the light turns gold.");
        break;
      case "Ate":
        toast(...DISH_TOAST[e.dish]);
        break;
      case "DayEnded":
        break;
      case "Jumped":
      case "Landed":
      case "StartedClimbing":
      case "GotUp":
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
      case "Continue":
      case "Choose":
        return "";
      case "GetUp":
        return `<b class="key">E</b> get up`;
      case "Talk":
        return `<b class="key">E</b> talk to ${world.people[p.person]?.name ?? "them"}`;
      case "Use":
        return `<b class="key">E</b> ${escapeHtml(p.name)}`;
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
    const notes = (lastDay?.notebook ?? []).map((n) => `<li><b>${escapeHtml(n.title)}</b> ${escapeHtml(n.text)}</li>`).join("");
    const notebook = `<h3>Notebook</h3>${notes ? `<ul class="notes">${notes}</ul>` : `<p class="empty">Nothing yet. People tell you things, if you talk to them.</p>`}`;
    const evening = lastDay?.summary ? `<h3>Last evening</h3>${summaryHtml(lastDay.summary)}` : "";
    journal.innerHTML = `<h2>Journal</h2>${notebook}${evening}<h3>Places (${explore.journal.length}/${world.places.length})</h3><ul>${places}</ul><h3>People</h3><ul>${people}</ul><p class="hint">J to close</p>`;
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
        errand.classList.add("hidden");
        return;
      case "Exploring":
        break;
      default:
        assertNever(phase);
    }
    mapBox.classList.remove("hidden");
    title.classList.add("hidden");
    prompt.innerHTML = promptText(view.prompt);
    errand.classList.remove("hidden");
    lastDay = view.day ?? null;
    if (view.day) renderDay(view.day);
    const a = phase.activity;
    switch (a.kind) {
      case "Talking": {
        const person = world.people[a.person];
        const line = view.speech ?? "";
        const key = `${a.person}:${a.line}:${line}`;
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
      case "Choosing":
        dialogue.classList.remove("open");
        dialogueKey = "";
        break;
      default:
        assertNever(a);
    }
    const key = `${phase.journal.join(",")}|${phase.familiarity.join(",")}|${view.day?.notebook.length ?? 0}|${view.day?.summary ? 1 : 0}`;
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
    dismiss,
    scores: (board, result) => {
      el("div", "scores", title).append(board);
      dayResult = result;
    },
    toggleJournal: () => {
      journalOpen = !journalOpen;
      journal.classList.toggle("open", journalOpen);
      if (journalOpen && last) renderJournal(last);
    },
  };
};
