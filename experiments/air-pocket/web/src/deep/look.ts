// Materials of the furnace: painted iron, worn steel and rock, lit by lava. All textures are drawn
// here, so there is nothing to download.
import * as T from "three";
import type { Theme } from "../types";
import { paint, random } from "./kit";

export const COLOR = {
  ember: 0xff7a2a,
  paint: 0xff8a3d, // the floor colour of the pixel version
  rock: 0x6a2c22,
  open: 0x59ffa8,
  shut: 0xff3b30,
  lamp: 0xfff0c8,
} as const;

const speckle = (c: CanvasRenderingContext2D, w: number, h: number, n: number, seed: number, dark: string, pale: string): void => {
  const r = random(seed);
  for (let i = 0; i < n; i++) {
    c.fillStyle = r() < 0.5 ? dark : pale;
    c.globalAlpha = 0.05 + r() * 0.12;
    const s = 1 + r() * r() * 14;
    c.fillRect(r() * w, r() * h, s * (r() < 0.3 ? 5 : 1), s * 0.7);
  }
  c.globalAlpha = 1;
};

const steelMap = () =>
  paint(256, 256, (c) => {
    c.fillStyle = "#9a9691";
    c.fillRect(0, 0, 256, 256);
    speckle(c, 256, 256, 900, 7, "#4a3a34", "#e0d8cc");
  });

/** Bar grating: opaque bars, see-through gaps. */
const grateMap = () =>
  paint(128, 128, (c) => {
    c.clearRect(0, 0, 128, 128);
    c.fillStyle = "#a39a92";
    for (let i = 0; i < 8; i++) c.fillRect(i * 16, 0, 6, 128);
    for (let i = 0; i < 4; i++) c.fillRect(0, i * 32, 128, 7);
    speckle(c, 128, 128, 220, 5, "#40302a", "#fff2e0");
  });

/** Riveted plates, once as colour and once as height. */
const plates = (height: boolean) =>
  paint(256, 256, (c) => {
    c.fillStyle = height ? "#808080" : "#a5594a";
    c.fillRect(0, 0, 256, 256);
    if (!height) speckle(c, 256, 256, 1100, 21, "#2a0f0c", "#e09070");
    for (const [x, y] of [[0, 0], [128, 0], [0, 128], [128, 128]] as const) {
      c.strokeStyle = height ? "#101010" : "#2c100c";
      c.lineWidth = 5;
      c.strokeRect(x, y, 128, 128);
      for (let i = 0; i < 4; i++)
        for (const [px, py] of [[16 + i * 32, 13], [16 + i * 32, 115]] as const) {
          c.fillStyle = height ? "#ffffff" : "#c98068";
          c.beginPath();
          c.arc(x + px, y + py, 4, 0, 7);
          c.fill();
        }
    }
  }, !height);

const stripes = (a: string, b: string) =>
  paint(128, 128, (c) => {
    c.fillStyle = a;
    c.fillRect(0, 0, 128, 128);
    c.fillStyle = b;
    for (let i = -2; i < 4; i++) {
      c.beginPath();
      c.moveTo(i * 64, 128);
      c.lineTo(i * 64 + 32, 128);
      c.lineTo(i * 64 + 160, 0);
      c.lineTo(i * 64 + 128, 0);
      c.fill();
    }
    speckle(c, 128, 128, 160, 9, "#201008", "#ffe0b0");
  });

/** Rubber belt with chevrons pointing along +u. */
const beltMap = () =>
  paint(128, 128, (c) => {
    c.fillStyle = "#2b2422";
    c.fillRect(0, 0, 128, 128);
    c.strokeStyle = "#ff9a4a";
    c.lineWidth = 9;
    for (const x of [18, 82]) {
      c.beginPath();
      c.moveTo(x, 24);
      c.lineTo(x + 26, 64);
      c.lineTo(x, 104);
      c.stroke();
    }
    c.fillStyle = "#171210";
    for (let x = 0; x < 128; x += 64) c.fillRect(x + 56, 0, 5, 128);
  });

/** Stencilled lid of a crate. */
const crateMap = () =>
  paint(256, 128, (c) => {
    c.fillStyle = "#c8281c";
    c.fillRect(0, 0, 256, 128);
    speckle(c, 256, 128, 260, 13, "#3a0805", "#ff9a80");
    c.fillStyle = "#fff0d8";
    c.fillRect(0, 10, 256, 8);
    c.fillRect(0, 110, 256, 8);
    c.font = "bold 92px sans-serif";
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.fillText("TNT", 128, 68);
  });

/** Warning sign: an explosion on yellow. */
const blastMap = () =>
  paint(256, 256, (c) => {
    c.fillStyle = "#1a1210";
    c.fillRect(0, 0, 256, 256);
    c.fillStyle = "#ffc81f";
    c.fillRect(12, 12, 232, 232);
    const star = (r: number, color: string, turn: number) => {
      c.fillStyle = color;
      c.beginPath();
      for (let i = 0; i < 20; i++) {
        const [a, d] = [(i / 20) * Math.PI * 2 + turn, i % 2 === 0 ? r : r * 0.55];
        c.lineTo(128 + Math.cos(a) * d, 128 + Math.sin(a) * d);
      }
      c.fill();
    };
    star(104, "#1a1210", 0);
    star(72, "#e8341c", 0.16);
    star(38, "#fff0d8", 0);
  });

const glowMap = () =>
  paint(128, 128, (c) => {
    const g = c.createRadialGradient(64, 64, 0, 64, 64, 64);
    [[0, 1], [0.15, 0.62], [0.4, 0.2], [0.7, 0.05], [1, 0]].forEach(([at, a]) => g.addColorStop(at ?? 0, `rgba(255,255,255,${a})`));
    c.fillStyle = g;
    c.fillRect(0, 0, 128, 128);
  });

/** Banded green stone, the same on its left as on its right edge. Drawn by the graphics card, because there is a
 *  lot of it. */
const malachiteMap = (renderer: T.WebGLRenderer): T.Texture => {
  const size = 1024;
  const target = new T.WebGLRenderTarget(size, size, { colorSpace: T.SRGBColorSpace, generateMipmaps: true, minFilter: T.LinearMipmapLinearFilter, wrapS: T.RepeatWrapping, wrapT: T.RepeatWrapping, anisotropy: 8, depthBuffer: false });
  const r = random(8);
  const eyes = [...Array(11)].map(() => new T.Vector3(r(), r(), 0.6 + r() * 0.8));
  const material = new T.ShaderMaterial({
    uniforms: { eyes: { value: eyes } },
    vertexShader: "varying vec2 at; void main() { at = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }",
    fragmentShader: `uniform vec3 eyes[11]; varying vec2 at;
      float hash(vec3 p) { return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453); }
      float noise(vec3 p) { vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); vec2 o = vec2(0, 1);
        return mix(mix(mix(hash(i), hash(i + o.yxx), f.x), mix(hash(i + o.xyx), hash(i + o.yyx), f.x), f.y), mix(mix(hash(i + o.xxy), hash(i + o.yxy), f.x), mix(hash(i + o.xyy), hash(i + 1.0), f.x), f.y), f.z); }
      void main() {
        vec3 p = vec3(cos(at.x * 6.2832) * 2.2, at.y * 13.8, sin(at.x * 6.2832) * 2.2);
        float warp = noise(p * 0.8 + 5.0) * 0.6 + noise(p * 2.0) * 0.28 + noise(p * 5.0) * 0.08;
        float near = 100.0;
        for (int i = 0; i < 11; i++) { float d = abs(at.x - eyes[i].x); near = min(near, length(vec2(min(d, 1.0 - d), at.y - eyes[i].y) * 16.0) * eyes[i].z); }
        float t = near * 1.1 + warp * 5.2;
        float s = clamp(0.42 + 0.34 * sin(t * 5.2) + 0.17 * sin(t * 17.0 + 1.0) + 0.1 * sin(t * 41.0), 0.0, 1.0);
        vec3 deep = vec3(3, 30, 27), mid = vec3(8, 74, 58), pale = vec3(44, 138, 104);
        vec3 c = (s < 0.55 ? mix(deep, mid, s / 0.55) : mix(mid, pale, (s - 0.55) / 0.45)) / 255.0;
        gl_FragColor = vec4(pow(c, vec3(2.2)), 1.0);
      }`,
  });
  const sheet = new T.Mesh(new T.PlaneGeometry(2, 2), material);
  sheet.frustumCulled = false;
  const before = renderer.getRenderTarget();
  renderer.setRenderTarget(target);
  renderer.render(sheet, new T.Camera());
  renderer.setRenderTarget(before);
  sheet.geometry.dispose();
  material.dispose();
  return target.texture;
};

type Panel = readonly [color: number, power: number, w: number, h: number, at: T.Vector3Tuple];
/** What polished metal reflects: a hot floor, dark walls and a few cold work lamps; or, in the snow, a pale sky, green
 *  walls and the light of windows. */
const ROOMS: Readonly<Record<"Furnace" | "Snow" | "Evening", { readonly walls: number; readonly panels: readonly Panel[] }>> = {
  Furnace: {
    walls: 0x1a0a0a,
    panels: [
      [0xff5a18, 5, 14, 7, [0, -6, -3]], [0xff7a30, 2, 10, 5, [0, 1, -9]], [0xbcd4ff, 5, 5, 1.2, [-6, 7, 5]], [0xbcd4ff, 4, 4, 1.2, [6, 7, 4]], [0x7a3a2a, 1, 9, 9, [0, 2, 9]],
    ],
  },
  Snow: {
    walls: 0x0a1a1a,
    panels: [
      [0x2ab0a0, 2, 14, 7, [0, -6, -3]], [0xffa040, 3, 5, 5, [-7, 1, -6]], [0xffa040, 3, 5, 5, [7, 1, -6]], [0xbcd4ff, 5, 5, 1.2, [-6, 7, 5]],
      [0xbcd4ff, 4, 4, 1.2, [6, 7, 4]], [0x3a7a6a, 1, 9, 9, [0, 2, 9]], [0xdff6ff, 7, 5, 5, [0, 9, 0]],
    ],
  },
  Evening: {
    walls: 0x100c10,
    panels: [
      [0x5a3a2a, 1.5, 14, 7, [0, -6, -3]], [0xffb060, 4, 3, 7, [-7, 2, -6]], [0xffb060, 4, 3, 7, [0, 3, -9]], [0xffb060, 4, 3, 7, [7, 2, -6]],
      [0xbcd4ff, 5, 5, 1.2, [-6, 7, 5]], [0xbcd4ff, 4, 4, 1.2, [6, 7, 4]], [0x3a3a4a, 1, 9, 9, [0, 2, 9]],
    ],
  },
};
const surroundings = (renderer: T.WebGLRenderer, { walls, panels }: (typeof ROOMS)["Snow"]): T.Texture => {
  const room = new T.Scene();
  panels.forEach(([color, power, w, h, at]) => {
    const m = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ color: new T.Color(color).multiplyScalar(power), side: T.DoubleSide }));
    m.position.set(...at);
    m.lookAt(0, 0, 0);
    room.add(m);
  });
  room.background = new T.Color(walls);
  const generator = new T.PMREMGenerator(renderer);
  const map = generator.fromScene(room, 0.03).texture;
  generator.dispose();
  return map;
};

/** Brightest value a surface may have. */
const BRIGHTEST = 24;
/** Keep every surface's colour a sane number. One pixel that is not (a light right on top of polished
 *  metal, a normal without a direction) would be spread by the glow into a white flash of the screen. */
const guardColors = (): void => {
  const guard = `
    if (any(isnan(gl_FragColor.rgb)) || any(isinf(gl_FragColor.rgb))) gl_FragColor.rgb = vec3(0.0);
    gl_FragColor.rgb = clamp(gl_FragColor.rgb, 0.0, ${BRIGHTEST.toFixed(1)});`;
  if (!T.ShaderChunk.opaque_fragment.includes(guard)) T.ShaderChunk.opaque_fragment += guard;
};

/** Made the first time it is asked for, and then kept until told to forget it. */
const once = <V,>(make: () => V) => {
  let made: { readonly value: V } | undefined;
  return { get: (): V => (made ??= { value: make() }).value, forget: (): void => void (made = undefined) };
};

/** The colour of painted iron in each cavern. */
const PAINT: Readonly<Record<Theme, number>> = { Amber: COLOR.paint, Moss: COLOR.paint, Ember: COLOR.paint, Brass: 0xc98a3a, Malachite: 0xc87440, Brick: 0x3f8fe8 };

export const createLook = (renderer: T.WebGLRenderer) => {
  guardColors();
  const steel = steelMap();
  const standard = (o: T.MeshStandardMaterialParameters) => new T.MeshStandardMaterial(o);
  // No bump map here: on thin bars and cables it leaves some pixels without a normal (see guardColors).
  const metal = (color: number, roughness = 0.45, metalness = 0.85) => standard({ color, map: steel, roughness, metalness });
  const light = (color: number, power: number) =>
    standard({ color: 0x000000, emissive: color, emissiveIntensity: power });
  const belt = beltMap();
  const glow = glowMap();
  const rock = standard({ color: 0xffffff, vertexColors: true, roughness: 0.94, metalness: 0, flatShading: true });
  const painted = standard({ color: COLOR.paint, map: steel, roughness: 0.5, metalness: 0.25, emissive: COLOR.paint, emissiveIntensity: 0.16 });
  // Drawn by the graphics card, and nowhere else.
  const drawn = { furnace: once(() => surroundings(renderer, ROOMS.Furnace)), snow: once(() => surroundings(renderer, ROOMS.Snow)), evening: once(() => surroundings(renderer, ROOMS.Evening)), malachite: once(() => malachiteMap(renderer)) };
  return {
    /** The colours of rock and paint in a cavern. */
    dress: (theme: Theme): void => {
      if (theme === "Brass") rock.color.setRGB(0.62, 0.85, 1.9);
      else rock.color.setHex(0xffffff);
      [painted.color, painted.emissive].forEach((c) => c.setHex(PAINT[theme]));
      painted.emissiveIntensity = theme === "Brick" ? 0.3 : 0.16;
    },
    environment: (theme: Theme): T.Texture => (theme === "Malachite" ? drawn.snow : theme === "Brick" ? drawn.evening : drawn.furnace).get(),
    malachite: drawn.malachite.get,
    /** The graphics card has lost all it had: what it drew itself has to be drawn again. */
    redraw: (): void => Object.values(drawn).forEach(({ forget }) => forget()),
    rock,
    steel: metal(0x8d8a90),
    dark: metal(0x3c363a, 0.6, 0.7),
    painted,
    grate: standard({ map: grateMap(), alphaTest: 0.5, roughness: 0.42, metalness: 0.75, side: T.DoubleSide }),
    plate: standard({ color: 0xc4b0a8, map: plates(false), bumpMap: plates(true), bumpScale: 2.4, roughness: 0.55, metalness: 0.55 }),
    hazard: standard({ map: stripes("#f2b21c", "#1a1512"), roughness: 0.6, metalness: 0.2 }),
    tnt: standard({ map: crateMap(), roughness: 0.6, emissive: 0xc8281c, emissiveIntensity: 0.12 }),
    blastSign: (() => {
      const map = blastMap();
      return standard({ map, emissiveMap: map, emissive: 0xffffff, emissiveIntensity: 0.3, roughness: 0.5 });
    })(),
    wood: standard({ color: 0xb06a3c, map: steel, bumpMap: steel, bumpScale: 1.2, roughness: 0.9, metalness: 0 }),
    lamp: light(COLOR.lamp, 5),
    warm: light(COLOR.ember, 3.2),
    belt: (way: -1 | 1) => {
      const map = belt.clone();
      map.repeat.set(way, 1);
      return standard({ map, emissiveMap: map, emissive: 0xff7a2a, emissiveIntensity: 1.1, roughness: 0.75, metalness: 0.1 });
    },
    metal,
    light,
    standard,
    /** A soft halo that adds light. */
    halo: (color: number, power = 1) =>
      new T.SpriteMaterial({ map: glow, color: new T.Color(color).multiplyScalar(power), blending: T.AdditiveBlending, depthWrite: false, transparent: true, fog: false }),
    glow,
  };
};
export type Look = ReturnType<typeof createLook>;

// ── Lava ────────────────────────────────────────────────────────────────────

export type Molten = "Lava" | "Brass";
/** Its skin, its body and its hottest streaks. Brighter than white, so it glows. */
const HEAT: Readonly<Record<Molten, readonly [T.Vector3Tuple, T.Vector3Tuple, T.Vector3Tuple]>> = {
  Lava: [[0.1, 0.012, 0.004], [1.5, 0.22, 0.02], [3.2, 1.35, 0.28]],
  Brass: [[0.07, 0.03, 0.01], [1.25, 0.5, 0.06], [2.7, 1.7, 0.5]],
};
/** Molten rock or metal that flows along `v`. */
export const lava = (speed: number, scale: T.Vector2Tuple, edges: "Soft" | "Full", metal: Molten = "Lava"): T.ShaderMaterial =>
  new T.ShaderMaterial({
    uniforms: { heat: { value: HEAT[metal].map((c) => new T.Vector3(...c)) }, time: { value: 0 }, speed: { value: speed }, scale: { value: new T.Vector2(...scale) }, soft: { value: edges === "Soft" ? 1 : 0 }, power: { value: 1 } },
    transparent: edges === "Soft",
    side: T.DoubleSide,
    vertexShader: `varying vec2 v; void main() { v = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `
      uniform float time, speed, soft, power; uniform vec2 scale; uniform vec3 heat[3]; varying vec2 v;
      float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
        return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
      float fbm(vec2 p) { return noise(p) * 0.55 + noise(p * 2.1 + 7.0) * 0.29 + noise(p * 4.3 - 3.0) * 0.16; }
      void main() {
        vec2 p = v * scale; p.y += time * speed;
        float warp = fbm(p * 0.7 + vec2(time * 0.05, 0.0));
        float n = fbm(p + warp * 1.6);
        float t = smoothstep(0.32, 0.74, n);
        vec3 c = mix(heat[0], heat[1], t);
        c = mix(c, heat[2], smoothstep(0.74, 1.0, t));
        float side = min(v.x, 1.0 - v.x) + (noise(vec2(v.y * 9.0 + time * speed * 0.4, v.x * 3.0)) - 0.5) * 0.16;
        gl_FragColor = vec4(c * power, mix(1.0, smoothstep(0.02, 0.16, side), soft));
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
