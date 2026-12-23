import * as T from "three";
import { batch, box, glow, group, light, mesh, metal, rod, shadow, sphere } from "./shapes";

export const battery = (scene: T.Scene) => {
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

export const railMine = (scene: T.Scene) => {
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
