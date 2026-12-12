import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import {
  batch,
  box,
  canvas,
  glow,
  group,
  light,
  mesh,
  metal,
  noise,
  place,
  rod,
  shadow,
  sphere,
} from "./shapes";
import { lighting } from "./dock";
import type { View, Direction } from "./types";

const railTop = 0.44;
const palettes = [
  [0x0fe5ee, 0x005778, 0x061627],
  [0x55f6ad, 0x12675b, 0x061b21],
  [0xbb9cff, 0x6045b5, 0x110e32],
  [0x73ccff, 0x2a58a4, 0x071833],
  [0xff83f0, 0x993780, 0x1c0b2c],
] as const;

const addDeck = (scene: T.Scene, width: number, height: number) => {
  const steel = metal(0x142136),
    rim = metal(0x253852),
    black = metal(0x080d19);
  const signal = light(0xff8b31),
    strip = light(0x50eeff);
  const rand = noise(272);
  const base = group(scene);
  box(base, black, 0, -1.07, 0, width + 2.1, 1.57, height + 2.1, 0.26);
  // The ribbed housing and distant scrap are below the playable surface.
  for (const sign of [-1, 1]) {
    for (const [length, across, angle] of [
      [width, height, 0],
      [height, width, Math.PI / 2],
    ] as const) {
      const side = group(base);
      side.rotation.y = angle;
      const z = sign * (across / 2 + 0.61);
      box(side, steel, 0, -0.36, z, length + 2.4, 0.641, 1.15, 0.13);
      box(side, strip, 0, -0.014, z - sign * 0.5, length + 0.38, 0.035, 0.095);
      for (let i = -length / 2 + 0.74; i < length / 2; i += 1.21) {
        box(side, rim, i, -0.096, z, 0.98, 0.19, 0.51);
        box(side, i % 4 > 2 ? signal : black, i, 0.009, z, 0.66, 0.033, 0.12);
      }
      for (const sideSign of [-1, 1]) {
        const x = (sideSign * length) / 2;
        box(side, black, x, -0.03, z, 2, 0.44, 0.95, 0.1);
        for (let i = -2; i <= 2; i++)
          box(side, signal, x + i * 0.335, 0.199, z, 0.167, 0.021, 0.61).rotation.y = -0.42;
      }
      for (let i = 0; i < 7; i++)
        rod(
          side,
          i === 1 ? strip : steel,
          0,
          -3.8 - i * 0.12,
          z + sign * (i * 0.61 + 0.6),
          i === 1 ? 0.045 : 0.22,
          length + 5,
          "x",
          10,
        );
      for (let i = 0; i < 12; i++) {
        const x = ((i - 5.5) * length) / 11;
        box(side, steel, x, -2.67, z + sign * 2.1, 0.74, 0.77, 4.76);
        box(side, rim, x, -2.26, z + sign * 2.9, 0.46, 0.08, 1.78);
        box(side, signal, x, -2.19, z + sign * 2, 0.31, 0.09, 0.11);
      }
      batch(side);
    }
    for (let i = 0; i < 56; i++) {
      const x = sign * (width / 2 + 3 + rand() * 25);
      const y = -5 - rand() * 11,
        z = rand() * 51 - 25;
      const w = rand() * 3.3 + 0.77;
      box(base, steel, x, y, z, w, 6, w);
      box(base, rim, x, y + 3, z, w * 0.83, 0.31, w * 0.86);
      box(base, i % 4 === 0 ? signal : strip, x, y + 3.17, z, w * 0.46, 0.06, 0.08);
      if (i % 4 === 0) glow(base, 0xf98746, x, y + 3.2, z, 3, 0.46);
    }
  }
  batch(base);
  const map = canvas(width * 40, height * 40, () => {});
  const surface = mesh(scene, new T.PlaneGeometry(width, height), new T.MeshBasicMaterial({ map }), 0, 0, 0);
  surface.rotation.x = -Math.PI / 2;
  const tile = new T.InstancedMesh(
    new T.BoxGeometry(0.987, 0.14, 0.987),
    new T.MeshPhongMaterial({
      color: 0xffffff,
      shininess: 26,
      specular: 0x253048,
      emissive: 0x041323,
    }),
    width * height,
  );
  tile.frustumCulled = false;
  scene.add(tile);
  // A shallow bevel catches the dock lights only on the drivable rail.
  const rail = new T.InstancedMesh(
    new RoundedBoxGeometry(0.979, railTop - 0.1, 0.979, 1, 0.065),
    tile.material,
    width * height,
  );
  rail.frustumCulled = false;
  scene.add(rail);
  const outline = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), strip, 4 * width * height);
  outline.frustumCulled = false;
  scene.add(outline);
  const matrix = new T.Matrix4();

  const wash = new T.InstancedMesh(
    new T.BoxGeometry(0.96, 0.028, 0.96),
    new T.MeshBasicMaterial({
      transparent: true,
      depthWrite: false,
      blending: T.AdditiveBlending,
    }),
    width * height,
  );
  wash.frustumCulled = false;
  scene.add(wash);
  let last: Uint8Array | undefined;
  let remaining = 0;
  const advance = (dt: number) => {
    remaining = Math.max(0, remaining - dt);
    wash.visible = remaining > 0;
    wash.material.opacity = Math.min(1, remaining * 2);
  };
  const paint = (level: number, floor: Uint8Array, rails: Uint8Array, fresh: boolean) => {
    wash.count = 0;
    remaining = 0;
    wash.material.color.setHex(0x78e6ff);
    const [neon, baseColor, empty] = palettes[level - 1] ?? palettes[0];
    strip.color.setHex(neon);
    const ctx = (map.image as HTMLCanvasElement).getContext("2d");
    if (!ctx) return;
    ctx.fillStyle = "#" + new T.Color(empty).getHexString();
    ctx.fillRect(0, 0, width * 40, height * 40);
    const random = noise(1120);
    tile.count = 0;
    rail.count = 0;
    outline.count = 0;
    for (let cell = 0; cell < floor.length; cell++) {
      const col = cell % width,
        row = Math.floor(cell / width);
      const x = col - (width - 1) / 2,
        z = row - (height - 1) / 2;
      if (floor[cell]) {
        const color = new T.Color(baseColor).multiplyScalar(0.56 + random() * 0.16);
        tile.setMatrixAt(tile.count, matrix.makeTranslation(x, 0.04, z));
        tile.setColorAt(tile.count++, color);
        if (rails[cell]) {
          rail.setMatrixAt(rail.count, matrix.makeTranslation(x, (railTop + 0.1) / 2, z));
          rail.setColorAt(rail.count++, color.multiplyScalar(2.5));
        }
        if (!fresh && last?.[cell] === 0) {
          wash.setMatrixAt(wash.count++, matrix.makeTranslation(x, rails[cell] ? railTop + 0.03 : 0.139, z));
          remaining = 0.51;
        }
        for (const [d, dx, dz] of [
          [-1, -1, 0],
          [1, 1, 0],
          [-width, 0, -1],
          [width, 0, 1],
        ] as const) {
          if (floor[cell + d] !== 0 || (col === 0 && dx < 0) || (col === width - 1 && dx > 0)) continue;
          matrix.makeScale(dx === 0 ? 1.05 : 0.108, 0.055, dz === 0 ? 1.05 : 0.108);
          outline.setMatrixAt(
            outline.count++,
            matrix.setPosition(x + dx * 0.444, railTop + 0.015, z + dz * 0.444),
          );
        }
      } else {
        const u = col * 40,
          v = row * 40;
        ctx.fillStyle = "rgba(116,180,255," + random() * 0.037 + ")";
        ctx.fillRect(u, v, 40, 40);
        ctx.strokeStyle = "#84bdf43b";
        ctx.lineWidth = 1.32;
        ctx.strokeRect(u, v, 40, 40);
        // Repaint contact shadows only on a seal, without a per-frame shadow pass.
        for (const [d, dx, dy] of [
          [-1, 1, 0],
          [1, -1, 0],
          [-width, 0, 1],
          [width, 0, -1],
        ] as const) {
          if (!rails[cell + d]) continue;
          const a = u + 20 * (1 - dx),
            b = v + 20 * (1 - dy);
          const shade = ctx.createLinearGradient(a, b, a + 23 * dx, b + 23 * dy);
          shade.addColorStop(0, "#000310cc");
          shade.addColorStop(1, "#00031000");
          ctx.fillStyle = shade;
          ctx.fillRect(u, v, 40, 40);
        }
        if (col % 4 === 2 && row % 4 === 0) {
          ctx.fillStyle = "#8accff9c";
          ctx.fillRect(u - 6, v - 1, 12, 2);
          ctx.fillRect(u - 1, v - 6, 2, 12);
        }
      }
    }
    wash.instanceMatrix.needsUpdate = true;
    last = floor;
    map.needsUpdate = true;
    tile.instanceMatrix.needsUpdate = true;
    if (tile.instanceColor) tile.instanceColor.needsUpdate = true;
    rail.instanceMatrix.needsUpdate = true;
    if (rail.instanceColor) rail.instanceColor.needsUpdate = true;
    outline.instanceMatrix.needsUpdate = true;
  };
  return { paint, advance };
};

const storm = (scene: T.Scene, large: boolean) => {
  const orb = group(scene);
  shadow(orb, -0.17, -0.75, 0.17, 3.8, 3.4);
  const hot = light(large ? 0xff1466 : 0xfe5937);
  const white = light(0xffe3ec);
  const center = group(orb);
  mesh(center, new T.IcosahedronGeometry(0.58, 1), hot, 0, 0, 0);
  mesh(
    center,
    new T.IcosahedronGeometry(0.61, 0),
    new T.MeshBasicMaterial({ color: 0xffc7c5, wireframe: true }),
    0,
    0,
    0,
  );
  sphere(center, white, 0, 0.249, 0.152, 0.375);
  const flare = glow(orb, large ? 0xff005f : 0xff3e07, 0, 0.34, 0, 5, 0.96);
  const halo = glow(orb, 0xff87ad, 0, 0.48, 0.3, 2.01, 1);
  for (const angle of [0, Math.PI / 2, -1.18]) {
    mesh(center, new T.TorusGeometry(0.799, 0.033, 6, 32), hot, 0, 0, 0).rotation.x = angle;
  }
  const arcs = Array.from({ length: 5 }, (_, i) => {
    const geo = new T.BufferGeometry();
    geo.setAttribute("position", new T.BufferAttribute(new Float32Array(39), 3));
    return place(
      orb,
      new T.Line(geo, new T.LineBasicMaterial({ color: i % 2 === 0 ? 0xff4975 : 0xffbac7 })),
      0,
      0,
      0,
    );
  });
  const sparks = new T.InstancedMesh(new T.OctahedronGeometry(0.11), hot, 27);
  sparks.frustumCulled = false;
  orb.add(sparks);
  const matrix = new T.Matrix4();
  if (!large) orb.scale.setScalar(0.72);
  const update = (t: number) => {
    center.rotation.set(t * 1.4, t * 4, t * 3);
    flare.material.opacity = 0.74 + Math.sin(t * 14) * 0.19;
    halo.material.opacity = 0.78 + Math.sin(t * 17) * 0.22;
    arcs.forEach((a, j) => {
      const pos = a.geometry.getAttribute("position");
      const angle = t * 1.73 + (j * 2 * Math.PI) / 5;
      for (let i = 0; i < 13; i++) {
        const r = 0.43 + i * 0.098;
        const theta = angle + 0.068 * i + 0.128 * Math.sin(t * 34 + j * i + i * 4);
        pos.setXYZ(i, r * Math.cos(theta), Math.sin(theta * 4 + i + t * 6) * 0.16, r * Math.sin(theta));
      }
      pos.needsUpdate = true;
      a.frustumCulled = false;
    });
    for (let i = 0; i < sparks.count; i++) {
      const p = (t * 0.72 + i * 0.31) % 1;
      matrix.makeScale(1 - p, 1 - p, 1 - p);
      sparks.setMatrixAt(
        i,
        matrix.setPosition(Math.sin(i * 23 + t) * p * 2.7, p * 0.37, Math.cos(i * 23 + t) * p * 2.7),
      );
    }
    sparks.instanceMatrix.needsUpdate = true;
  };
  return { orb, update };
};

const battery = (scene: T.Scene) => {
  const item = group(scene);
  const coin = group(item);
  shadow(item, -0.09, 0.01, 0.12, 2.5, 2.3);
  const gold = light(0xffad12);
  rod(coin, metal(0xb8640b), 0, 0.035, 0, 0.537, 0.16, "y", 6);
  rod(coin, gold, 0, 0.14, 0, 0.546, 0.111, "y", 6);
  rod(coin, metal(0x351608), 0, 0.21, 0, 0.446, 0.07, "y", 6);
  const bolt = new T.Shape();
  bolt.moveTo(0.1, 0.36);
  bolt.lineTo(-0.245, -0.03);
  bolt.lineTo(-0.045, -0.03);
  bolt.lineTo(-0.12, -0.36);
  bolt.lineTo(0.256, 0.046);
  bolt.lineTo(0.05, 0.046);
  mesh(coin, new T.ShapeGeometry(bolt), light(0xffef85), 0, 0.256, 0).rotation.x = -Math.PI / 2;
  glow(coin, 0xff9711, 0, 0.37, 0, 2.53, 0.56);
  return { item, coin };
};

const railMine = (scene: T.Scene) => {
  const body = group(scene);
  const steel = metal(0x23172b),
    red = light(0xff2819),
    hot = light(0xfff4be);
  rod(body, steel, 0, 0.24, 0, 0.62, 0.44, "y", 12);
  rod(body, red, 0, 0.39, 0, 0.66, 0.09, "y", 12);
  rod(body, steel, 0, 0.48, 0, 0.49, 0.14, "y", 12);
  for (let i = 0; i < 8; i++) {
    const angle = (i * Math.PI) / 4;
    const x = Math.sin(angle),
      z = Math.cos(angle);
    box(body, steel, x * 0.72, 0.25, z * 0.72, 0.22, 0.24, 0.35).rotation.y = angle;
    box(body, red, x * 0.88, 0.27, z * 0.88, 0.18, 0.24, 0.17).rotation.y = angle;
  }
  sphere(body, red, 0, 0.53, 0, 0.376);
  sphere(body, hot, 0, 0.76, 0, 0.217);
  batch(body);
  const flare = glow(body, 0xff3014, 0, 0.83, 0, 4.4);
  const update = (t: number) => {
    body.rotation.y = t * 3.4;
    flare.material.opacity = 0.77 + 0.22 * Math.sin(t * 12);
  };
  return { body, update };
};

export const arena = (w: number, h: number, step: number, mineStep: number) => {
  const scene = new T.Scene();
  lighting(scene);
  scene.background = new T.Color(0x020a17);
  scene.fog = new T.Fog(0x030b1a, 105, 125);
  const camera = new T.PerspectiveCamera(17, 1, 1, 210);
  const { paint, advance } = addDeck(scene, w, h);
  const storms = [storm(scene, true), storm(scene, false), storm(scene, false)];
  const cores = Array.from({ length: 3 }, () => battery(scene));
  const mine = railMine(scene);
  const trail = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), light(0xffb21f), w * h);
  trail.frustumCulled = false;
  scene.add(trail);
  const wire = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), light(0xfff5b6), w * h);
  wire.frustumCulled = false;
  scene.add(wire);
  const matrix = new T.Matrix4();
  const x = (i: number) => (i % w) - (w - 1) / 2;
  const z = (i: number) => Math.floor(i / w) - (h - 1) / 2;
  const rig = group(scene);
  const marker = mesh(rig, new T.RingGeometry(1, 1.086, 40), light(0xffd159), 0, 0.19, 0);
  marker.rotation.x = -Math.PI / 2;
  const lamp = glow(rig, 0xff9412, 0, 0.25, 0, 3.63, 0.65);
  const pulse = mesh(
    scene,
    new T.RingGeometry(0.995, 1, 100),
    new T.MeshBasicMaterial({
      color: 0xbefaff,
      transparent: true,
      depthWrite: false,
    }),
    0,
    0.236,
    0,
  );
  pulse.rotation.x = -Math.PI / 2;
  let portrait = false;
  const direction = (input: Direction): Direction =>
    portrait
      ? ({ Up: "Left", Left: "Down", Right: "Up", Down: "Right", Stop: "Stop" } as const)[input]
      : input;
  const resize = (width: number, height: number, top: number, bottom: number, sideSpace: number) => {
    const distance = 100;
    const available = Math.max(height - top - bottom, 160);
    const usable = width - sideSpace;
    portrait = width / available < 0.98;
    const across = portrait ? h : w;
    const length = portrait ? w : h;
    const tilt = portrait ? 0.4 : usable / available < 1.32 ? 0.38 : 0.62;
    const spread = portrait ? 1.056 : 1.072;
    const extent =
      Math.max(((length + 3.4) * Math.cos(tilt) * height) / available, ((across + 3.5) * height) / usable) *
      spread;
    const offset = distance * Math.sin(tilt);
    camera.position.set(portrait ? offset : 0, distance * Math.cos(tilt), portrait ? 0 : offset);
    for (const { item } of cores) item.rotation.y = portrait ? Math.PI / 2 : 0;
    camera.lookAt(0, 0, 0);
    camera.fov = (Math.atan(extent / (2 * distance)) * 360) / Math.PI;
    camera.setViewOffset(
      width,
      height,
      0,
      (bottom - top) / 2 + (height * (length / 2) ** 2 * Math.sin(tilt)) / distance / extent,
      width,
      height,
    );
  };
  // A short comet tail makes the direction of the plasma readable at a glance.
  const wake = new T.InstancedMesh(
    new T.IcosahedronGeometry(1),
    new T.MeshBasicMaterial({
      color: 0xff2360,
      blending: T.AdditiveBlending,
      transparent: true,
      opacity: 0.61,
      depthWrite: false,
    }),
    22,
  );
  scene.add(wake);
  wake.frustumCulled = false;
  const history: T.Vector3[] = [];
  const bubbles = Array.from({ length: 11 }, () => glow(rig, 0xffba42, 0, 0, 0, 0.36));
  let clock = 0;
  let entry = 0;
  let last = 0;
  const render = (renderer: T.WebGLRenderer, s: View, t: number, dt: number) => {
    if (s.level !== last) {
      history.length = 0;
      last = s.level;
      entry = 0;
    }
    advance(dt);
    if (s.phase === "Playing") entry += dt;
    camera.zoom = 1 + 0.24 * (1 - Math.min(1, entry / 0.55)) ** 3;
    camera.updateProjectionMatrix();
    const frac = s.delay / step;
    const dx = Number(s.facing === "Right") - Number(s.facing === "Left");
    const dz = Number(s.facing === "Down") - Number(s.facing === "Up");
    rig.position.set(x(s.player) - dx * frac, railTop + 0.01, z(s.player) - dz * frac);
    rig.rotation.y = Math.atan2(dx, dz);
    rig.visible = s.stun === 0 || s.stun % 9 < 6;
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
    lamp.material.opacity = 0.4 + 0.18 * Math.sin(t * 7);
    bubbles.forEach((bubble, i) => {
      bubble.visible = s.trail.length > 0;
      const age = (t * 2.75 + i * 0.2) % 1;
      bubble.position.set(Math.sin(i * 71) * age, Math.sin(age * Math.PI) * 0.75, age * 1.62);
      bubble.material.opacity = 1 - age;
    });
    marker.scale.setScalar(1 + 0.055 * Math.sin(t * 7));
    if (s.phase === "Playing") clock += dt * (s.pulse > 0 ? 0.26 : 1);
    pulse.visible = s.pulse > 0;
    if (s.pulse > 170) pulse.position.set(rig.position.x, railTop + 0.08, rig.position.z);
    pulse.scale.setScalar(0.4 + (180 - s.pulse) * 0.47);
    pulse.material.opacity = Math.max(0, (s.pulse - 100) / 100);
    storms.forEach(({ orb, update }, i) => {
      const body = s.storms[i];
      orb.visible = body !== undefined;
      if (body) {
        orb.position.set(body.pos[0] - (w - 1) / 2, 0.76, body.pos[1] - (h - 1) / 2);
        update(clock);
        if (i === 0) {
          const prev = history[0];
          if (!prev || prev.distanceToSquared(orb.position) > 0.11 ** 2) {
            history.unshift(orb.position.clone());
            if (history.length > wake.instanceMatrix.count) history.pop();
          }
          wake.count = history.length;
          history.forEach((point, n) => {
            const r = 0.36 * (1 - n / 22);
            matrix.makeScale(r, r, r);
            wake.setMatrixAt(n, matrix.setPosition(point));
          });
          wake.instanceMatrix.needsUpdate = true;
        }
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
      matrix.makeScale(along ? 1.39 : 0.396, 0.149, along ? 0.396 : 1.39);
      trail.setMatrixAt(trail.count++, matrix.setPosition(u, railTop - 0.075, v));
      matrix.makeScale(along ? 1.126 : 0.123, 0.053, along ? 0.123 : 1.126);
      wire.setMatrixAt(wire.count++, matrix.setPosition(u, railTop + 0.02, v));
    });
    trail.instanceMatrix.needsUpdate = wire.instanceMatrix.needsUpdate = true;
    renderer.render(scene, camera);
  };
  return {
    rig,
    resize,
    render,
    direction,
    paint: (level: number, floor: Uint8Array, rails: Uint8Array, fresh: boolean) => {
      if (fresh) last = 0;
      paint(level, floor, rails, fresh);
    },
  };
};
