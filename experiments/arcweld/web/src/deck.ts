import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { field, type Energy } from "./energy";
import { batch, box, canvas, glow, group, light, mesh, metal, noise, rod } from "./shapes";

export const railTop = 0.44;
export const palettes = [
  [0x0fe5ee, 0x005778, 0x061627],
  [0x55f6ad, 0x12675b, 0x061b21],
  [0xbb9cff, 0x6045b5, 0x110e32],
  [0x73ccff, 0x2a58a4, 0x071833],
  [0xff83f0, 0x993780, 0x1c0b2c],
] as const;

// Freshly sealed plates flip into place, one ring of cells after another. All of it happens on
// the GPU from one delay per plate, so a big seal costs the same as a small one.
const flipping = (material: T.MeshPhongMaterial, { uniforms }: Energy, circuit: number) => {
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms, { circuit: { value: circuit } });
    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        `#include <common>
        attribute float delay;
        uniform float uSeal;
        varying float vFlash;
        varying vec2 vPlan;`,
      )
      .replace(
        "#include <beginnormal_vertex>",
        `#include <beginnormal_vertex>
        float age = uSeal - delay;
        float done = delay < 0.0 ? 1.0 : clamp(age / 0.46, 0.0, 1.0);
        float turn = (1.0 - done) * (1.0 - done) * (1.0 - done) * 3.14159;
        mat2 flip = mat2(cos(turn), sin(turn), -sin(turn), cos(turn));
        objectNormal.yz = flip * objectNormal.yz;
        vFlash = delay < 0.0 ? 0.0 : step(0.0, age) * exp(-max(age, 0.0) * 4.2);`,
      )
      .replace(
        "#include <begin_vertex>",
        `vec3 transformed = position * step(0.0001, done);
        transformed.yz = flip * transformed.yz;
        transformed.y += sin(turn) * 1.25;
        vPlan = (instanceMatrix * vec4(transformed, 1.0)).xz;`,
      );
    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
        varying float vFlash;
        varying vec2 vPlan;
        uniform float circuit;
        ${field}
        float pick(vec2 c) { return fract(sin(dot(c, vec2(12.99, 78.23))) * 43758.55); }
        // Circuit traces run through the sealed plates and carry the current that was welded in.
        float trace(vec2 p) {
          vec2 cell = floor(p), f = fract(p) - 0.5;
          float kind = pick(cell);
          vec2 w = fwidth(p);
          float soft = max(w.x, w.y);
          vec2 l = 1.0 - smoothstep(vec2(0.018), vec2(0.018 + soft), abs(f));
          float line = kind < 0.3 ? l.x : kind < 0.6 ? l.y : kind < 0.7 ? max(l.x, l.y) : 0.0;
          float node = 1.0 - smoothstep(0.1, 0.1 + soft, length(f));
          float along = kind < 0.3 ? p.y : p.x;
          float pulse = pow(0.5 + 0.5 * sin(along * 0.7 - uTime * 2.6 + kind * 40.0), 14.0);
          return line * (0.1 + pulse) + node * step(0.6, kind) * step(kind, 0.7) * (0.25 + pulse);
        }
        // A dark seam and a lit lip give every plate a crisp edge at any camera angle.
        vec2 bevel(vec2 p) {
          vec2 f = fract(p);
          vec2 w = fwidth(p);
          vec2 e = min(f, 1.0 - f);
          float seam = smoothstep(0.02, 0.035 + max(w.x, w.y), min(e.x, e.y));
          float lip = (1.0 - smoothstep(0.05, 0.09 + w.y, f.y)) * seam;
          return vec2(seam, lip);
        }`,
      )
      .replace(
        "#include <color_fragment>",
        `#include <color_fragment>
        vec2 plan = vPlan + vec2(100.5);
        vec2 edges = bevel(plan);
        diffuseColor.rgb *= mix(0.3, 1.0, edges.x) * (1.0 + edges.y * 0.7);`,
      )
      .replace(
        "#include <emissivemap_fragment>",
        `#include <emissivemap_fragment>
        totalEmissiveRadiance += spill(vPlan) * (0.16 + diffuseColor.rgb) + (uNeon * 0.7 + vec3(0.16, 0.24, 0.28)) * vFlash
          + mix(uNeon, vec3(0.5, 0.8, 1.0), 0.25) * trace(plan) * circuit;`,
      );
  };
};

const grid = (width: number, height: number, map: T.Texture, { uniforms }: Energy) =>
  new T.ShaderMaterial({
    uniforms: { ...uniforms, map: { value: map } },
    vertexShader: /* glsl */ `
      varying vec2 vPlan, vUv;
      void main() {
        vUv = uv;
        vec4 world = modelMatrix * vec4(position, 1.0);
        vPlan = world.xz;
        gl_Position = projectionMatrix * viewMatrix * world;
      }`,
    fragmentShader: /* glsl */ `
      varying vec2 vPlan, vUv;
      uniform sampler2D map;
      ${field}
      float lines(vec2 q, float wide) {
        vec2 w = fwidth(q);
        vec2 d = abs(fract(q - 0.5) - 0.5);
        vec2 l = 1.0 - smoothstep(vec2(wide), vec2(wide) + w * 1.4, d);
        return max(l.x, l.y);
      }
      void main() {
        vec3 base = texture2D(map, vUv).rgb;
        float shade = clamp(dot(base, vec3(30.0)), 0.25, 1.0);
        vec2 q = warp(vPlan) + vec2(${(width / 2).toFixed(1)}, ${(height / 2).toFixed(1)});
        float fine = lines(q, 0.012);
        float bold = lines(q / 4.0 + 0.5, 0.006);
        vec3 light = spill(vPlan);
        // A slow scan keeps the empty deck alive without drawing the eye.
        float scan = pow(0.5 + 0.5 * sin(dot(vPlan, vec2(0.21, 0.13)) - uTime * 0.9), 12.0);
        vec3 wire = mix(uNeon, vec3(0.2, 0.5, 1.0), 0.45) * (0.1 + 0.1 * scan) + light * 1.5;
        vec3 color = base * 1.15 + light * 0.12 + wire * shade * (fine * 0.75 + bold * 0.55);
        gl_FragColor = vec4(color, 1.0);
        #include <colorspace_fragment>
      }`,
  });

export const addDeck = (scene: T.Scene, width: number, height: number, power: Energy) => {
  const steel = metal(0x142136),
    rim = metal(0x253852),
    black = metal(0x080d19);
  const signal = light(0xff8b31),
    strip = light(0x50eeff);
  const hull = light(0x50eeff);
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
      box(side, hull, 0, -0.014, z - sign * 0.5, length + 0.38, 0.035, 0.095);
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
  const floorGrid = grid(width, height, map, power);
  const surface = mesh(scene, new T.PlaneGeometry(width, height), floorGrid, 0, 0, 0);
  surface.rotation.x = -Math.PI / 2;
  const tile = new T.InstancedMesh(
    new T.BoxGeometry(0.987, 0.14, 0.987),
    new T.MeshPhongMaterial({
      color: 0xffffff,
      shininess: 34,
      specular: 0x33435f,
      emissive: 0x041323,
    }),
    width * height,
  );
  flipping(tile.material, power, 0.55);
  const railSkin = tile.material.clone();
  flipping(railSkin, power, 0);
  tile.frustumCulled = false;
  scene.add(tile);
  // A shallow bevel catches the dock lights only on the drivable rail.
  const rail = new T.InstancedMesh(
    new RoundedBoxGeometry(0.979, railTop - 0.1, 0.979, 1, 0.065),
    railSkin,
    width * height,
  );
  rail.frustumCulled = false;
  const delays = (target: T.InstancedMesh) => {
    const delay = new T.InstancedBufferAttribute(new Float32Array(width * height).fill(-1), 1);
    target.geometry.setAttribute("delay", delay);
    return delay;
  };
  const tileDelay = delays(tile),
    railDelay = delays(rail);
  scene.add(rail);
  const outline = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), strip, 4 * width * height);
  outline.frustumCulled = false;
  scene.add(outline);
  const matrix = new T.Matrix4();

  let last: Uint8Array | undefined;
  // Seconds until each new plate starts to flip: its walking distance from the fresh weld.
  const schedule = (floor: Uint8Array, wire: readonly number[]) => {
    const wait = new Float32Array(floor.length).fill(-1);
    const added = (cell: number) => floor[cell] === 1 && last?.[cell] === 0;
    const queue = wire.filter(added);
    for (const cell of queue) wait[cell] = 0;
    for (const cell of queue)
      for (const near of [cell - width, cell - 1, cell + 1, cell + width])
        if (added(near) && wait[near] === -1) {
          wait[near] = (wait[cell] ?? 0) + 0.034;
          queue.push(near);
        }
    return wait;
  };
  const paint = (level: number, floor: Uint8Array, rails: Uint8Array, wire: readonly number[]) => {
    const wait = schedule(floor, wire);
    power.uniforms.uSeal.value = 0;
    const [neon, baseColor, empty] = palettes[level - 1] ?? palettes[0];
    strip.color.setHex(neon).multiplyScalar(1.35);
    hull.color.setHex(neon);
    power.uniforms.uNeon.value.setHex(neon);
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
        tileDelay.setX(tile.count, wait[cell] ?? -1);
        tile.setMatrixAt(tile.count, matrix.makeTranslation(x, 0.04, z));
        tile.setColorAt(tile.count++, color);
        if (rails[cell]) {
          railDelay.setX(rail.count, wait[cell] ?? -1);
          rail.setMatrixAt(rail.count, matrix.makeTranslation(x, (railTop + 0.1) / 2, z));
          rail.setColorAt(rail.count++, color.multiplyScalar(2.5));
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
      }
    }
    tileDelay.needsUpdate = railDelay.needsUpdate = true;
    last = floor;
    map.needsUpdate = true;
    tile.instanceMatrix.needsUpdate = true;
    if (tile.instanceColor) tile.instanceColor.needsUpdate = true;
    rail.instanceMatrix.needsUpdate = true;
    if (rail.instanceColor) rail.instanceColor.needsUpdate = true;
    outline.instanceMatrix.needsUpdate = true;
  };
  return { paint };
};
