import * as T from "three";
import { backdrop } from "./backdrop";
import { addDeck, palettes, railTop } from "./deck";
import { director, type Shot } from "./director";
import { lighting } from "./dock";
import { energy } from "./energy";
import { plasma } from "./plasma";
import { battery, railMine } from "./props";
import { glow, group, light, mesh } from "./shapes";
import { sparks } from "./sparks";
import type { Direction, Effect, View } from "./types";

export type Motion = "Action" | "Steady";
const smooth = (x: number) => {
  const t = Math.min(1, Math.max(0, x));
  return t * t * (3 - 2 * t);
};

export const arena = (w: number, h: number, step: number, mineStep: number) => {
  const scene = new T.Scene();
  lighting(scene);
  scene.background = new T.Color(0x01050d);
  const fog = new T.Fog(0x030b1a, 105, 125);
  scene.fog = fog;
  const camera = new T.PerspectiveCamera(17, 1, 1, 210);
  const eye = director(camera);
  const space = backdrop(scene);
  const power = energy();
  const deck = addDeck(scene, w, h, power);
  const embers = sparks(scene, railTop);
  const storms = [plasma(scene, true), plasma(scene, false), plasma(scene, false)];
  const cores = Array.from({ length: 3 }, () => battery(scene));
  const mine = railMine(scene);
  const wires = (color: number) => {
    const line = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), light(color), w * h);
    line.instanceColor = new T.InstancedBufferAttribute(new Float32Array(w * h * 3).fill(1), 3);
    line.frustumCulled = false;
    scene.add(line);
    return line;
  };
  const trail = wires(0xffa416);
  const wire = wires(0xfff0b0);
  const matrix = new T.Matrix4();
  const tint = new T.Color();
  const x = (i: number) => (i % w) - (w - 1) / 2;
  const z = (i: number) => Math.floor(i / w) - (h - 1) / 2;
  const rig = group(scene);
  const marker = mesh(rig, new T.RingGeometry(1, 1.086, 40), light(0xffd159), 0, 0.19, 0);
  marker.rotation.x = -Math.PI / 2;
  const lamp = glow(rig, 0xff9412, 0, 0.25, 0, 3.63, 0.65);
  let portrait = false;
  let wideTilt = 0.62;
  const direction = (input: Direction): Direction =>
    portrait
      ? ({ Up: "Left", Left: "Down", Right: "Up", Down: "Right", Stop: "Stop" } as const)[input]
      : input;
  const resize = (width: number, height: number, top: number, bottom: number, sideSpace: number) => {
    const available = Math.max(height - top - bottom, 160);
    const usable = width - sideSpace;
    portrait = width / available < 0.98;
    wideTilt = portrait ? 0.42 : usable / available < 1.32 ? 0.4 : 0.64;
    for (const { item } of cores) item.rotation.y = portrait ? Math.PI / 2 : 0;
    eye.resize(width, height, top, bottom, sideSpace);
  };

  // A short comet tail makes the direction of the plasma readable at a glance.
  const wake = new T.InstancedMesh(
    new T.IcosahedronGeometry(1, 2),
    new T.MeshBasicMaterial({
      color: 0xff2360,
      blending: T.AdditiveBlending,
      transparent: true,
      opacity: 0.4,
      depthWrite: false,
    }),
    22,
  );
  scene.add(wake);
  wake.frustumCulled = false;
  const history: T.Vector3[] = [];
  let clock = 0;
  let entry = 0;
  let ending = 0;
  let last = 0;
  let drip = 0;
  let previous: View | undefined;
  const wreck = new T.Vector2();

  const wide = (extra = 0): Shot => ({
    tilt: wideTilt,
    yaw: portrait ? Math.PI / 2 : 0,
    fov: portrait ? 19 : 23,
    box: [-w / 2 - 1.3 - extra, w / 2 + 1.3 + extra, -h / 2 - 1.3 - extra, h / 2 + 1.3 + extra],
  });

  // Every live threat stays in frame. Only the empty part of the deck may be cropped.
  const around = (s: View, near: number, lead: number, range: number): Shot["box"] => {
    const px = rig.position.x + heading.x * lead,
      pz = rig.position.z + heading.y * lead;
    const spots = [
      [px, pz, near],
      ...s.storms
        .map(({ pos }) => [pos[0] - (w - 1) / 2, pos[1] - (h - 1) / 2, 2.6] as const)
        .filter(([a, b]) => Math.hypot(a - px, b - pz) < range),
      ...(s.mine.kind === "Hunting" ? [[x(s.mine.cell), z(s.mine.cell), 2] as const] : []),
    ] as const;
    const edge = (i: 0 | 1, sign: 1 | -1, limit: number) =>
      sign * Math.min(limit, Math.max(...spots.map((spot) => sign * spot[i] + spot[2])));
    return [
      edge(0, -1, w / 2 + 1.3),
      edge(0, 1, w / 2 + 1.3),
      edge(1, -1, h / 2 + 1.3),
      edge(1, 1, h / 2 + 1.3),
    ];
  };
  const heading = new T.Vector2();

  // Lean into the direction of travel, but never far enough to make "up" ambiguous.
  const lean = () => (portrait ? heading.y : -heading.x);
  const direct = (s: View, motion: Motion): { shot: Shot; speed: number } => {
    const base = wide();
    if (motion === "Steady") return { shot: base, speed: 30 };
    if (s.phase === "Clear" || s.phase === "Won")
      return {
        shot: {
          ...wide(-1),
          tilt: 0.98,
          yaw: base.yaw + 0.3 + ending * 0.24,
          fov: 34,
        },
        speed: 1.7,
      };
    if (s.phase === "Lost")
      return {
        shot: { ...base, tilt: 0.9, fov: 38, box: [wreck.x - 6, wreck.x + 6, wreck.y - 6, wreck.y + 6] },
        speed: 2.4,
      };
    if (s.pulse > 46 && s.trail.length > 0)
      // Bullet time. The plasma crawls, so the camera can afford to drop in behind the robot.
      return {
        shot: {
          tilt: portrait ? 0.8 : 0.98,
          yaw: base.yaw + lean() * 0.34,
          fov: 44,
          box: around(s, portrait ? 6.5 : 5.5, 3, 18),
        },
        speed: 2.6,
      };
    const dive = smooth((s.trail.length - 4) / 9);
    if (dive === 0) return { shot: base, speed: 2.3 };
    const close = around(s, portrait ? 7.5 : 7, 2.5, 99);
    const mix = (a: number, b: number) => a + (b - a) * dive;
    return {
      shot: {
        tilt: base.tilt + 0.2 * dive,
        yaw: base.yaw + lean() * 0.1 * dive,
        fov: mix(base.fov, 32),
        box: [
          mix(base.box[0], close[0]),
          mix(base.box[1], close[1]),
          mix(base.box[2], close[2]),
          mix(base.box[3], close[3]),
        ],
      },
      speed: 1.9,
    };
  };

  const react = (e: Effect, before: View, after: View) => {
    const px = x(before.player),
      pz = z(before.player);
    const neon = palettes[after.level - 1]?.[0] ?? 0x64faff;
    switch (e.kind) {
      case "Weld": {
        const size = Math.min(1, before.trail.length / 26);
        power.wave(px, pz, 0.8 + size * 0.8, neon);
        eye.shake(0.2 + size * 0.32);
        for (const cell of before.trail) embers.burst(x(cell), z(cell), 3, 6, 0xffc45c);
        embers.burst(x(after.player), z(after.player), 28, 11, 0xfff0b0, 2.8);
        break;
      }
      case "Damage":
      case "MineHit":
        power.wave(px, pz, 1.7, 0xff2348);
        eye.shake(0.85);
        wreck.set(px, pz);
        for (const cell of before.trail) embers.burst(x(cell), z(cell), 2, 5, 0xff4a2a);
        embers.burst(px, pz, 60, 13, 0xff8a3c, 2.8);
        break;
      case "Pulse":
        power.wave(px, pz, 1.8, 0x8af4ff);
        eye.shake(0.18);
        break;
      case "Clear":
      case "Win": {
        const pos = after.storms[0]?.pos;
        if (pos) {
          power.wave(pos[0] - (w - 1) / 2, pos[1] - (h - 1) / 2, 2, 0xff4d8c);
          embers.burst(pos[0] - (w - 1) / 2, pos[1] - (h - 1) / 2, 80, 15, 0xff5f96, 2.8);
        }
        eye.shake(0.45);
        break;
      }
      case "Launch":
      case "Lose":
        break;
    }
  };

  const render = (draw: (scene: T.Scene, camera: T.Camera) => void, s: View, dt: number, motion: Motion) => {
    const fresh = s.level !== last;
    if (fresh) {
      history.length = 0;
      last = s.level;
      entry = 0;
      ending = 0;
      previous = undefined;
    }
    const over = s.phase === "Clear" || s.phase === "Won";
    if (s.phase === "Playing") entry += dt;
    if (over) ending += dt;
    if (s.phase !== "Paused") {
      power.advance(dt);
      embers.advance(dt);
    }
    if (s.phase === "Playing" || over) clock += dt * (s.pulse > 0 ? 0.26 : 1);
    const t = clock;
    const frac = s.delay / step;
    const dx = Number(s.facing === "Right") - Number(s.facing === "Left");
    const dz = Number(s.facing === "Down") - Number(s.facing === "Up");
    rig.position.set(x(s.player) - dx * frac, railTop + 0.01, z(s.player) - dz * frac);
    const moving = previous !== undefined && (previous.player !== s.player || s.delay > 0);
    const settle = 1 - Math.exp(-dt * 5);
    heading.x += ((moving ? dx : 0) - heading.x) * settle;
    heading.y += ((moving ? dz : 0) - heading.y) * settle;
    // Turn the short way round and bank into the corner.
    const wanted = Math.atan2(dx, dz);
    const turn = Math.atan2(Math.sin(wanted - rig.rotation.y), Math.cos(wanted - rig.rotation.y));
    rig.rotation.y = fresh ? wanted : rig.rotation.y + turn * (1 - Math.exp(-dt * 22));
    rig.rotation.z = -turn * 0.16;
    rig.visible = s.phase !== "Lost" && (s.stun === 0 || s.stun % 9 < 6);
    mine.body.visible = s.mine.kind === "Hunting";
    if (s.mine.kind === "Hunting") {
      const { cell, from, delay } = s.mine;
      const f = delay / mineStep;
      mine.body.position.set(
        T.MathUtils.lerp(x(cell), x(from), f),
        railTop + 0.02,
        T.MathUtils.lerp(z(cell), z(from), f),
      );
      mine.update(t);
    }
    const cutting = s.trail.length > 0;
    const live = s.phase === "Playing";
    lamp.material.opacity = 0.32 + 0.12 * Math.sin(t * 7);
    power.uniforms.uBot.value.set(
      rig.position.x,
      rig.position.z,
      rig.visible ? (cutting ? 0.95 + 0.3 * Math.sin(t * 43) : s.welder === "Armed" ? 0.5 : 0.16) : 0,
    );
    // The torch throws a steady stream while it burns.
    drip += live && cutting && moving ? dt * 60 : 0;
    const drops = Math.floor(drip);
    drip -= drops;
    embers.burst(rig.position.x - dx * 0.5, rig.position.z - dz * 0.5, Math.min(drops, 5), 5.5, 0xffb347);
    marker.scale.setScalar(1 + 0.055 * Math.sin(t * 7) + (s.welder === "Armed" ? 0.18 : 0));
    storms.forEach(({ orb, update }, i) => {
      const body = s.storms[i];
      const life = over ? Math.max(0, 1 - ending / 0.5) : 1;
      orb.visible = body !== undefined && life > 0;
      const spot = power.uniforms.uStorms.value[i];
      if (!body) {
        spot?.setZ(0);
        return;
      }
      orb.position.set(body.pos[0] - (w - 1) / 2, 0.76, body.pos[1] - (h - 1) / 2);
      spot?.set(
        orb.position.x,
        orb.position.z,
        life * (body.breed === "Storm" ? 1 : 0.6) * (0.85 + body.flare * 0.5),
      );
      update(body, t, life);
      if (i === 0) {
        const prev = history[0];
        if (!prev || prev.distanceToSquared(orb.position) > 0.11 ** 2) {
          history.unshift(orb.position.clone());
          if (history.length > wake.instanceMatrix.count) history.pop();
        }
        wake.count = over ? 0 : history.length;
        history.forEach((p, n) => {
          const r = 0.4 * (1 - n / 22) ** 1.3;
          matrix.makeScale(r, r, r);
          wake.setMatrixAt(n, matrix.setPosition(p));
        });
        wake.instanceMatrix.needsUpdate = true;
      }
    });
    cores.forEach(({ item, coin }, i) => {
      const cell = s.cores[i];
      item.visible = cell !== undefined;
      if (cell !== undefined) {
        item.position.set(x(cell), 0, z(cell));
        coin.position.y = 0.32 + 0.12 * Math.sin(t * 4 + i);
        coin.rotation.z = 0.18 * Math.sin(t * 2 + i);
      }
    });
    trail.count = 0;
    wire.count = 0;
    s.trail.forEach((cell, i) => {
      const prev = s.trail[i - 1] ?? s.anchor;
      const along = z(cell) === z(prev);
      const u = (x(cell) + x(prev)) * 0.5,
        v = (z(cell) + z(prev)) * 0.5;
      // Current runs from the anchor to the torch. Fresh metal is still white hot.
      const surge = Math.max(0, Math.sin(i * 0.55 - t * 13)) ** 6;
      const heat = 1.15 + surge * 1.5 + Math.max(0, 1 - (s.trail.length - i) / 5) * 1.6;
      matrix.makeScale(along ? 1.39 : 0.396, 0.149, along ? 0.396 : 1.39);
      trail.setColorAt(i, tint.setScalar(heat));
      trail.setMatrixAt(trail.count++, matrix.setPosition(u, railTop - 0.075, v));
      matrix.makeScale(along ? 1.126 : 0.123, 0.053, along ? 0.123 : 1.126);
      wire.setColorAt(i, tint.setScalar(heat * 1.3));
      wire.setMatrixAt(wire.count++, matrix.setPosition(u, railTop + 0.02, v));
    });
    for (const line of [trail, wire]) {
      line.instanceMatrix.needsUpdate = true;
      if (line.instanceColor) line.instanceColor.needsUpdate = true;
    }

    if (fresh && motion === "Action")
      eye.cut({
        tilt: 1.22,
        yaw: (portrait ? Math.PI / 2 : 0) + 0.62,
        fov: 46,
        box: [
          rig.position.x - 4,
          rig.position.x + 4,
          Math.max(rig.position.z - 7, -h / 2),
          rig.position.z + 1.5,
        ],
      });
    const { shot, speed } = direct(s, motion);
    // Hold the opening shot for a beat, then rise to the full deck.
    const lift = motion === "Action" && !over ? smooth(entry / 0.9) : 1;
    const distance = eye.update(shot, s.phase === "Paused" ? 0 : dt, speed * (0.15 + 0.85 * lift));
    fog.near = distance + 14;
    fog.far = distance + 62;
    space.update(camera, dt);
    draw(scene, camera);
    previous = s;
  };
  return {
    rig,
    resize,
    render,
    react,
    direction,
    paint: (level: number, floor: Uint8Array, rails: Uint8Array, wireCells: readonly number[]) => {
      if (wireCells.length === 0) last = 0;
      space.tint(palettes[level - 1]?.[0] ?? 0x64faff);
      deck.paint(level, floor, rails, wireCells);
    },
  };
};
