import * as T from "three";
import { batch, box, canvas, glow, group, light, mesh, metal, noise, place, rod } from "./shapes";

// Backplate for the orbital dock. It is generated once, at a constant texel budget.
const horizon = () =>
  canvas(2048, 1024, (c) => {
    const rand = noise(8320);
    const sky = c.createLinearGradient(0, 0, 0, 740);
    sky.addColorStop(0, "#030e24");
    sky.addColorStop(0.31, "#0e355b");
    sky.addColorStop(0.67, "#27819c");
    sky.addColorStop(1, "#ff996a");
    c.fillStyle = sky;
    c.fillRect(0, 0, 2048, 1024);
    const haze = (x: number, y: number, r: number, color: string) => {
      const g = c.createRadialGradient(x, y, 0, x, y, r);
      g.addColorStop(0, color);
      g.addColorStop(1, "transparent");
      c.fillStyle = g;
      c.fillRect(x - r, y - r, 2 * r, 2 * r);
    };
    c.globalCompositeOperation = "lighter";
    for (let i = 0; i < 370; i++) {
      const x = rand() * 2048;
      haze(x, 575 - x * 0.245 + rand() * 280 - 140, 12 + rand() * 133, "rgba(38,93,158,.054)");
    }
    for (let i = 0; i < 1900; i++) {
      c.fillStyle = "rgba(202,244,255," + rand() + ")";
      const x = rand() * 2048,
        y = rand() * 600,
        r = rand() ** 4 * 2 + 0.48;
      c.fillRect(x, y, r, r);
      if (r > 2.22) haze(x, y, 8, "#95d9ff91");
    }
    c.translate(1230, 363);
    c.rotate(-0.288);
    const rings = (front: boolean) => {
      for (let i = 0; i < 115; i++) {
        const radius = 350 + i * 1.64 + (i > 92 ? 23 : 0);
        c.beginPath();
        c.ellipse(0, 0, radius, radius * 0.172, 0, front ? 0 : Math.PI, front ? Math.PI : 2 * Math.PI);
        c.strokeStyle = i % 5 === 0 ? "#7dcfff75" : "#72bfff32";
        c.lineWidth = 0.4 + rand() * 1.1;
        c.stroke();
      }
    };
    rings(false);
    haze(-98, -119, 411, "#3394d8a6");
    c.globalCompositeOperation = "source-over";
    const planet = c.createRadialGradient(80, 93, 139, 0, 0, 268);
    for (const [at, col] of [
      [0, "#09213a"],
      [0.63, "#0e3252"],
      [0.89, "#1f6f94"],
      [0.97, "#51c6e4"],
      [1, "#adffff"],
    ] as const)
      planet.addColorStop(at, col);
    c.beginPath();
    c.arc(0, 0, 268, 0, Math.PI * 2);
    c.fillStyle = planet;
    c.fill();
    c.save();
    c.clip();
    for (let j = 0; j < 510; j++) {
      const y = rand() * 540 - 270;
      c.strokeStyle = rand() > 0.5 ? "#10769818" : "#c0ffff08";
      c.lineWidth = rand() ** 5 * 14 + 1;
      c.beginPath();
      c.ellipse(10, y, 275, 40, 0, 0, Math.PI);
      c.stroke();
    }
    c.restore();
    c.globalCompositeOperation = "lighter";
    rings(true);
    c.resetTransform();
    haze(1040, 553, 343, "#ff5d3966");
    haze(1650, 475, 520, "#05b6ff6b");
    c.globalCompositeOperation = "source-over";
    // Stacked layers of distant refinery silhouettes.
    for (let layer = 0; layer < 3; layer++) {
      for (let i = 0; i < 160; i++) {
        const x = rand() * 2050,
          w = rand() * 78 + 12;
        const y = 550 + layer * 40 - rand() ** 3 * 160;
        c.fillStyle = ["#26547080", "#143651d0", "#101e37"][layer] ?? "#091322";
        c.fillRect(x, y, w, 420);
        c.fillRect(x + w * 0.42, y - 12, w * 0.53, 16);
        c.fillRect(x + w * 0.55, y - 50, 3, 52);
        c.fillStyle = "#ffa668";
        c.fillRect(x + w * 0.55, y - 50, 3, 3);
        for (let j = 0; j < 7; j++) {
          c.fillStyle = rand() > 0.65 ? "#fba577" : "#4f9eb3";
          c.fillRect(x + 5 + rand() * w * 0.5, y + 10 + rand() * 140, rand() * 10 + 1, 2);
        }
      }
    }
  });

export const lighting = (scene: T.Scene) => {
  scene.add(new T.HemisphereLight(0xcfe9ff, 0x67466c, 1.35));
  place(scene, new T.DirectionalLight(0xffe2b9, 2.28), -6, 10, 5);
  place(scene, new T.DirectionalLight(0x44ddff, 3.1), 5, 4, -6);
  place(scene, new T.DirectionalLight(0xff773a, 1.29), -4, 1, -2);
};

export const dock = () => {
  const scene = new T.Scene();
  lighting(scene);
  scene.fog = new T.FogExp2(0x12537a, 0.042);
  const camera = new T.PerspectiveCamera(33, 1, 0.1, 95);
  const sky = horizon();
  scene.background = sky;
  const hangar = group(scene);
  const dark = metal(0x081121),
    steel = metal(0x1a293a),
    rim = metal(0x394456);
  const gold = metal(0xe07712),
    cyan = light(0x65faff),
    amber = light(0xff8124);
  const rand = noise(7123);
  for (const sign of [-1, 1]) {
    for (let i = 0; i < 8; i++) {
      const x = sign * (4 + rand() * 13),
        h = 1 + rand() * 6,
        z = -5 - rand() * 17;
      box(hangar, dark, x, -3, z, 1.78, h * 2 + 3, 2);
      box(hangar, steel, x, h - 1.68, z, 1.94, 0.41, 2.07);
      rod(hangar, dark, x, h - 1.06, z, 0.19, 2);
      rod(hangar, amber, x, h, z, 0.093, 0.17);
      glow(hangar, 0xff5625, x, h, z, 0.91);
      box(hangar, cyan, x + 0.6, h - 3.13, z + 1.012, 0.036, 2.4, 0.02);
      for (let j = 0; j < 3; j++)
        box(hangar, amber, x - 0.38, h - 2.34 - 0.17 * j, z + 1.01, 0.48, 0.038, 0.02);
    }
    // Triangulated gantries at the sides of the dock.
    const x = sign * 5.53;
    box(hangar, dark, x, 3, -3.1, 0.36, 13, 0.55);
    box(hangar, dark, x + sign, 3, -3.1, 0.4, 13, 0.55);
    box(hangar, cyan, x - sign * 0.135, 3, -2.82, 0.066, 12, 0.03);
    for (let i = 0; i < 10; i++) {
      box(hangar, steel, x + sign * 0.5, i - 2, -3.1, 0.14, 1.47, 0.19).rotation.z =
        (i % 2 === 0 ? 1 : -1) * 0.77;
      box(hangar, gold, x, i - 2, -2.83, 0.38, 0.077, 0.04);
    }
    for (const drop of [1.2, 1.6, 1.72]) {
      const curve = new T.QuadraticBezierCurve3(
        new T.Vector3(x, 5.8, -3),
        new T.Vector3(2 * x, drop - 2, -4),
        new T.Vector3(sign * 12, 7, -18),
      );
      mesh(hangar, new T.TubeGeometry(curve, 18, 0.032, 5), dark, 0, 0, 0);
    }
    box(hangar, steel, sign * 3.8, 0, -4, 3, 0.39, 0.55);
    box(hangar, amber, sign * 3.8, 0.04, -3.7, 2.78, 0.049, 0.04);
    glow(hangar, 0xfb6521, sign * 2.61, 0.08, -3.5, 1.61, 0.76);
  }
  batch(hangar);
  const floor = group(scene);
  floor.rotation.y = 0.27;
  const plating = metal(0x28354a, 38);
  plating.map = canvas(512, 512, (c) => {
    c.fillStyle = "#c7c9d1";
    c.fillRect(0, 0, 512, 512);
    c.strokeStyle = "#5a6478";
    c.lineWidth = 5;
    c.strokeRect(15, 15, 482, 482);
    for (const x of [36, 476]) {
      for (const y of [36, 476]) {
        c.fillStyle = "#151e36";
        c.beginPath();
        c.arc(x, y, 7, 0, Math.PI * 2);
        c.fill();
      }
    }
    c.fillStyle = "#48556b";
    for (let i = 0; i < 15; i++) c.fillRect(196 + i * 9, 451, 5, 22);
    for (let i = 0; i < 19000; i++) {
      c.fillStyle = rand() < 0.44 ? "#151d3226" : "#ffffff26";
      c.fillRect(rand() * 512, rand() * 512, rand() ** 8 * 49 + 1, rand() * 2);
    }
  });
  box(floor, dark, 0, -0.3, 0, 30, 0.31, 12);
  for (let i = -6; i <= 6; i++) {
    for (let j = -2; j <= 2; j++) box(floor, plating, i * 2.202, -0.1, j * 2.202, 2.164, 0.195, 2.164);
    box(floor, cyan, i * 2.202 + 1.1, -0.024, 0, 0.029, 0.042, 11);
  }
  for (let j = -2; j < 2; j++) {
    box(floor, cyan, 0, -0.018, j * 2.202 + 1.1, 28, 0.033, 0.031);
    for (let i = -5; i <= 5; i++) glow(floor, 0x02dcff, i * 2.202 + 1.1, 0.026, j * 2.202 + 1.1, 0.91, 0.51);
  }
  for (let i = -46; i < 45; i++) {
    box(floor, i % 2 === 0 ? gold : dark, i * 0.25, 0.001, -3.095, 0.222, 0.006, 0.324).rotation.y = -0.45;
  }
  batch(floor);
  const rig = group(scene);
  rig.rotation.y = -0.49;
  const torch = group(rig, -1.444, 0.071, 1.51);
  place(torch, new T.PointLight(0x00eaff, 2.8, 3), 0, 0.33, 0);
  glow(torch, 0x11dfff, 0, 0.06, 0, 1.8, 0.8);
  place(scene, new T.PointLight(0x00eeff, 14, 6), 2.2, 2, -2.6);
  const dots = new T.InstancedMesh(new T.BoxGeometry(0.019, 0.019, 1), light(0xffae36), 84);
  dots.frustumCulled = false;
  torch.add(dots);
  const flecks = new T.InstancedMesh(new T.OctahedronGeometry(0.012), light(0xffb248), 108);
  flecks.frustumCulled = false;
  scene.add(flecks);
  const sparks = Array.from({ length: 108 }, () => [rand(), rand(), rand(), rand()] as const);
  const tmp = new T.Object3D();
  const resize = (w: number, h: number) => {
    const a = w / h,
      portrait = a < 0.89;
    const view = portrait ? Math.max(8.6, 5.5 / a) : Math.max(5.42, 8.22 / a);
    camera.fov = (2 * Math.atan(view / 15.5) * 180) / Math.PI;
    camera.setViewOffset(w, h, portrait ? 0 : -w * 0.224, portrait ? h * 0.196 : -h * 0.023, w, h);
    sky.repeat.set(Math.min(1, a / 2), Math.min(1, 2 / a));
    sky.offset.set((1 - sky.repeat.x) * 0.64, (1 - sky.repeat.y) * 0.52);
  };
  const render = (draw: (scene: T.Scene, camera: T.Camera) => void, t: number) => {
    camera.position.set(Math.sin(t * 0.29) * 0.31, 2.52 + 0.066 * Math.cos(t * 0.47), 7.65);
    camera.lookAt(0, 1.595, 0);
    sparks.forEach(([r, a, b, d], i) => {
      if (i < dots.count) {
        const p = (t * (1.55 + d) + r) % 1;
        tmp.position.set((a - 0.55) * 3.1 * p, 3.96 * p * (1 - p) * b, (d - 0.45) * p * 2);
        const velocity = new T.Vector3((a - 0.55) * 3.1, 3.96 * (1 - 2 * p) * b, (d - 0.45) * 2);
        tmp.quaternion.setFromUnitVectors(new T.Vector3(0, 0, 1), velocity.normalize());
        tmp.scale.setScalar(1 - p);
        tmp.scale.z = 0.045 + 0.134 * b * (1 - p);
        tmp.updateMatrix();
        dots.setMatrixAt(i, tmp.matrix);
      }
      tmp.position.set((a - 0.7) * 15, ((t * 0.048 + r) % 1) * 5 - 0.1, b * 6 - 3);
      tmp.scale.setScalar(d * 1.5);
      tmp.updateMatrix();
      flecks.setMatrixAt(i, tmp.matrix);
    });
    dots.instanceMatrix.needsUpdate = true;
    flecks.instanceMatrix.needsUpdate = true;
    draw(scene, camera);
  };
  return { rig, render, resize };
};
