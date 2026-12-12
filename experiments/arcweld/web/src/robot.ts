import * as T from "three";
import { batch, box, canvas, glow, group, light, mesh, metal, noise, rod, shadow, sphere } from "./shapes";

const painted = (color: number) => {
  const rng = noise(230);
  const m = metal(color, 24);
  m.specular.setHex(0x453734);
  m.map = canvas(512, 512, (c) => {
    c.fillStyle = "#fff";
    c.fillRect(0, 0, 512, 512);
    for (let i = 0; i < 25000; i++) {
      const x = rng() * 512,
        y = rng() * 512,
        edge = Math.min(x, y, 512 - x, 512 - y);
      c.fillStyle = "rgba(38,27,21," + rng() * (edge < 14 ? 0.75 : 0.14) + ")";
      c.fillRect(x, y, rng() * 2 + 1, rng() * 2);
    }
    for (let i = 0; i < 190; i++) {
      c.save();
      c.translate(rng() * 512, rng() * 512);
      c.rotate(-rng() * 1.7);
      c.fillStyle = "rgba(43,29,20," + rng() * 0.76 + ")";
      c.fillRect(-1, -1, rng() ** 4 * 49 + 2, rng() ** 3 * 4 + 0.5);
      c.restore();
    }
  });
  return m;
};

export const robot = () => {
  const root = new T.Group();
  const shell = group(root);
  const head = group(root, 0, 2.29, 0.085);
  const black = metal(0x101824),
    rubber = metal(0x121923, 6),
    steel = metal(0x506178, 55);
  const chrome = metal(0x94a5ba, 85),
    dark = metal(0x263446);
  const amber = painted(0xff940c),
    gold = painted(0xffbb25),
    bone = painted(0xffedd0);
  const neon = light(0x69fcff),
    led = light(0xff5526),
    core = light(0xebffff);
  const glass = metal(0x021022, 90);
  glass.specular.setHex(0x193457);
  const eyes: T.Group[] = [];
  const decal = (text: string, size: number, w: number, h: number, x: number, y: number, z: number) => {
    const map = canvas(256, 128, (c) => {
      c.fillStyle = "#202229";
      c.font = "1000 " + size + "px sans-serif";
      c.textAlign = "center";
      c.fillText(text, 128, 109);
    });
    mesh(shell, new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ map, transparent: true }), x, y, z);
  };

  shadow(root, 0, 0.015, 0, 5.4, 3.7);
  box(shell, black, 0, 0.61, 0, 1.96, 0.53, 1.34, 0.12);
  box(shell, steel, 0, 1.07, 0, 1.52, 0.88, 1.12, 0.18);
  box(shell, amber, 0, 1.08, 0.12, 1.42, 0.79, 1.18, 0.13);
  box(shell, dark, 0, 1.41, 0, 1.16, 0.18, 1.01, 0.07);
  box(shell, black, 0, 0.7, 0.54, 1.49, 0.19, 0.48, 0.055);
  box(shell, gold, 0, 0.7, 0.78, 1.31, 0.11, 0.04);
  for (let j = -3; j <= 3; j++)
    box(shell, black, j * 0.185, 0.7, 0.805, 0.084, 0.116, 0.008).rotation.z = -0.44;
  decal("07", 124, 0.83, 0.43, -0.245, 1.135, 0.717);
  for (let j = 0; j < 4; j++) box(shell, black, 0.349, 0.957 + j * 0.094, 0.711, 0.352, 0.049, 0.027, 0.013);
  rod(shell, black, 0, 1.57, 0, 0.39, 0.44);
  for (const y of [1.5, 1.64]) rod(shell, steel, 0, y, 0, 0.45, 0.08);
  // Top-mounted service beacon and broad wraparound windscreen.
  box(head, black, 0, 0, 0, 2.23, 1.18, 1.48, 0.31);
  box(head, amber, 0, 0.018, -0.055, 2.29, 1.265, 1.32, 0.3);
  box(head, gold, 0, 0.04, 0.276, 2.31, 1.21, 0.94, 0.28);
  box(head, dark, 0, 0, 0.598, 2.17, 1.086, 0.51, 0.238);
  box(head, black, 0, 0, 0.677, 2.09, 0.993, 0.479, 0.213);
  box(head, glass, 0, 0.008, 0.753, 1.967, 0.874, 0.376, 0.181);
  box(head, bone, 0.645, 0.657, -0.015, 0.188, 0.023, 0.998);
  box(head, bone, 0.485, 0.657, -0.015, 0.055, 0.024, 0.998);
  box(head, dark, -0.22, 0.661, -0.07, 0.81, 0.044, 0.43, 0.017);
  for (let i = 0; i < 5; i++) box(head, black, -0.49 + 0.132 * i, 0.694, -0.07, 0.075, 0.028, 0.34);
  for (const sign of [-1, 1]) {
    const x = sign * 0.42;
    const eye = group(head, x, 0.025, 0.95);
    eyes.push(eye);
    box(eye, neon, 0, 0, 0, 0.191, 0.419, 0.066, 0.032);
    box(eye, core, 0, 0, 0.026, 0.125, 0.356, 0.028, 0.013);
    glow(eye, 0x00dfff, 0, 0, 0.05, 0.98, 0.64);
    glow(eye, 0x30ffff, 0, 0, 0.061, 0.53, 0.59);
    for (const y of [-0.28, 0.28]) rod(head, steel, sign * 0.917, y, 0.843, 0.041, 0.025, "z", 6);
    for (const [offset, r, w, m] of [
      [1.126, 0.4, 0.17, black],
      [1.19, 0.322, 0.145, steel],
      [1.25, 0.272, 0.08, amber],
      [1.3, 0.174, 0.04, dark],
      [1.326, 0.105, 0.025, neon],
    ] as const)
      rod(head, m, sign * offset, -0.029, 0.022, r, w, "x");
    // Rubber belts with individual shoes and concentric drive hubs.
    const track = sign * 0.965;
    shadow(root, track, 0.018, 0, 1.74, 3.3);
    box(shell, rubber, track, 0.44, 0, 0.68, 0.84, 1.87, 0.31);
    for (const z of [-0.536, 0.536]) {
      for (const [offset, r, w, m] of [
        [0.31, 0.394, 0.09, black],
        [0.358, 0.312, 0.079, steel],
        [0.391, 0.245, 0.061, amber],
        [0.426, 0.153, 0.055, dark],
        [0.46, 0.076, 0.023, chrome],
      ] as const)
        rod(shell, m, track + sign * offset, 0.445, z, r, w, "x", 16);
      for (let i = -3; i <= 3; i++) {
        const a = (i * Math.PI) / 7;
        box(
          shell,
          dark,
          track,
          0.44 + Math.sin(a) * 0.394,
          z + Math.sign(z) * Math.cos(a) * 0.395,
          0.704,
          0.128,
          0.1,
          0.021,
        ).rotation.x = -a * Math.sign(z);
      }
    }
    for (let j = -2; j <= 2; j++) box(shell, dark, track, 0.86, j * 0.184, 0.698, 0.098, 0.128, 0.02);
    box(shell, amber, track, 0.961, 0, 0.702, 0.13, 1.47, 0.065);
    box(shell, black, track, 0.895, 0.79, 0.53, 0.205, 0.2, 0.062);
    box(shell, core, track, 0.898, 0.895, 0.349, 0.083, 0.07, 0.024);
    glow(shell, 0x77edff, track, 0.89, 0.945, 0.605, 0.56);

    // Exposed shoulder joints and hydraulic rams.
    rod(shell, black, sign * 0.911, 1.303, -0.02, 0.196, 0.64, "x");
    rod(shell, chrome, sign * 1.178, 1.303, -0.02, 0.247, 0.14, "x");
    box(shell, amber, sign * 1.378, 1.272, 0.014, 0.371, 0.487, 0.51, 0.085);
    rod(shell, dark, sign * 1.569, 1.274, 0.019, 0.157, 0.047, "x", 12);
    rod(shell, chrome, sign * 1.607, 1.274, 0.019, 0.075, 0.048, "x", 6);
    rod(shell, steel, sign * 1.425, 1.036, 0.303, 0.113, 0.596, "z").rotation.x = 0.68;
    rod(shell, black, sign * 1.43, 0.923, 0.538, 0.167, 0.255, "z").rotation.x = 0.68;
    box(shell, amber, sign * 1.443, 0.791, 0.733, 0.353, 0.34, 0.42, 0.065).rotation.x = 0.5;
    if (sign > 0) {
      for (const d of [-1, 1]) {
        box(shell, dark, 1.44 + d * 0.128, 0.606, 0.941, 0.128, 0.223, 0.28, 0.04).rotation.x = 0.679;
        box(shell, chrome, 1.44 + d * 0.1, 0.485, 1.052, 0.093, 0.168, 0.133, 0.022).rotation.z = -d * 0.42;
      }
    }
  }
  rod(head, black, 0.915, 0.626, -0.226, 0.111, 0.202);
  rod(head, steel, 0.915, 0.965, -0.226, 0.026, 0.623);
  rod(head, dark, 0.915, 1.235, -0.226, 0.054, 0.143);
  sphere(head, led, 0.915, 1.344, -0.226, 0.081);
  const blink = glow(head, 0xff3807, 0.915, 1.344, -0.226, 0.61);
  // The arc torch is below the left wrist.
  const torch = group(shell, -1.444, 0.707, 0.88);
  torch.rotation.x = 0.813;
  rod(torch, steel, 0, 0, 0.115, 0.157, 0.362, "z");
  rod(torch, black, 0, 0, 0.335, 0.123, 0.201, "z");
  for (const z of [0.294, 0.365]) rod(torch, neon, 0, 0, z, 0.13, 0.026, "z");
  rod(torch, chrome, 0, 0, 0.505, 0.084, 0.233, "z");
  rod(torch, neon, 0, 0, 0.756, 0.042, 0.316, "z");
  const spark = glow(torch, 0x1bfaff, 0, 0, 0.886, 1.49, 0.97);
  glow(torch, 0xffffff, 0, 0, 0.899, 0.4, 1);
  batch(head);
  batch(shell);
  const animated = (seconds: number, hero: boolean) => {
    const blinkAt = seconds % 4.7;
    for (const eye of eyes)
      eye.scale.y = blinkAt < 0.17 ? 0.08 + (0.92 * Math.abs(blinkAt - 0.085)) / 0.085 : 1;
    head.position.y = 2.29 + Math.sin(seconds * 2.2) * 0.038;
    head.rotation.set(
      hero ? -0.059 : 0.03,
      hero ? Math.sin(seconds * 0.84) * 0.12 : 0,
      hero ? 0.078 + Math.sin(seconds * 1.3) * 0.033 : 0,
    );
    blink.material.opacity = 0.55 + Math.cos(seconds * 4) * 0.42;
    spark.material.opacity = 0.83 + Math.sin(seconds * 41) * 0.17;
  };
  return { root, animated };
};
