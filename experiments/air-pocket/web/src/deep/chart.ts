// The map of a round cavern: all of it unrolled, in the pixels the game began with, the player always in the
// middle. It shows what is behind the tower.
import { across, type Point, type Scene } from "../types";

const ROWS = 15; // the ground needs no more than a line
/** Page pixels per tile, by how much room there is. */
const scaleFor = (width: number, height: number): number => (height < 500 ? 3 : width >= 1100 ? 5 : width >= 700 ? 4 : Math.max(3, Math.floor((width - 24) / 64)));

const TILES: Readonly<Record<number, string>> = { 1: "#e08a48", 2: "#4a7a68", 19: "#8fdcf4" };

export const createChart = (canvas: HTMLCanvasElement) => {
  const c = canvas.getContext("2d");
  let drawn = "";
  const draw = (s: Scene, unit: number, seen: number): void => {
    if (!c) return;
    const u = unit;
    const x = (px: number): number => Math.round((s.cols / 2 - 0.5 + across(s, s.player.x, px) / 8) * u);
    const box = (color: string, left: number, row: number, w: number, h: number): void => {
      c.fillStyle = color;
      c.fillRect(left, Math.round(row * u), Math.max(1, Math.round(w * u)), Math.max(1, Math.round(h * u)));
    };
    const dot = (color: string, p: Point, w = 1, h = 1): void => box(color, x(p.x), p.y / 8, w, h);
    c.clearRect(0, 0, canvas.width, canvas.height);
    // What the picture shows.
    c.fillStyle = "rgba(159, 240, 208, 0.16)";
    c.fillRect(Math.round((s.cols / 2 - seen) * u), 0, Math.round(2 * seen * u), canvas.height);
    s.tiles.forEach((code, i) => {
      const [col, row] = [i % s.cols, Math.floor(i / s.cols)];
      if (code !== 0) box(TILES[code] ?? "#b07a50", x(col * 8), row, 1, code === 19 ? 1 : 0.4);
    });
    s.items.forEach((p) => dot("#7dfcff", { x: p.x + 2, y: p.y + 2 }, 0.6, 0.6));
    if (s.powder.kind === "Laid") {
      const { plunger, kegs, cord } = s.powder;
      const gone = cord.kind === "Whole" ? 0 : cord.kind === "Burnt" ? kegs.length : cord.gone;
      const blink = cord.kind === "Burning" && Math.floor(s.tick / 8) % 2 === 0;
      kegs.slice(gone).forEach((p, i) => dot(blink && i === 0 ? "#fff0c0" : "#ff5a30", p));
      if (cord.kind === "Whole") dot("#ff5a30", { x: plunger.x, y: plunger.y + 4 }, 1, 0.5);
    }
    s.guardians.forEach((g) => dot(g.look === "Cart" ? "#ffe6a0" : "#c79bff", g, g.look === "Cart" ? 2 : 1, g.look === "Drillbot" ? 2 : 1));
    dot(s.exit.lock === "Open" && Math.floor(s.tick / 12) % 2 === 0 ? "#ffffff" : "#59ffa8", s.exit, 2, 2);
    dot("#ffe14d", s.player, 1, 2);
  };
  return {
    /** `seen`: how many tiles to each side the picture shows. */
    update: (s: Scene, seen: number): void => {
      const round = s.space.kind === "Round";
      canvas.classList.toggle("shown", round);
      // It is small: ten times a second will do.
      const key = `${s.level} ${Math.floor(s.tick / 6)} ${s.items.length} ${window.innerWidth} ${window.innerHeight}`;
      if (!round || key === drawn) return;
      drawn = key;
      const scale = scaleFor(window.innerWidth, window.innerHeight);
      const unit = scale * Math.min(3, Math.ceil(devicePixelRatio));
      const [w, h] = [s.cols * unit, ROWS * unit + Math.ceil(unit * 0.5)];
      if (canvas.width !== w || canvas.height !== h) Object.assign(canvas, { width: w, height: h });
      canvas.style.width = `${s.cols * scale}px`;
      // What is written below it has to know how high it is.
      canvas.parentElement?.style.setProperty("--map", `${Math.round(h / (unit / scale)) + 8}px`);
      draw(s, unit, Math.min(seen, s.cols / 4));
    },
  };
};
