// The filtered-water machine by the water works: a blue cabinet with a tap niche and a sign.
// Drawn only; where it stands and what it does are the core's business (neighbourhood.json, day.rs).

import * as THREE from "three";

const WIDTH = 1.1;
const DEPTH = 0.8;
const HEIGHT = 2.1;

const sign = (): THREE.Texture => {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 160;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    ctx.fillStyle = "#f4f7fb";
    ctx.fillRect(0, 0, 256, 160);
    ctx.fillStyle = "#1668b0";
    ctx.textAlign = "center";
    ctx.font = "bold 54px system-ui, sans-serif";
    ctx.fillText("ΝΕΡΟ", 128, 62);
    ctx.font = "bold 24px system-ui, sans-serif";
    ctx.fillText("WATER", 128, 96);
    ctx.fillStyle = "#1c2733";
    ctx.font = "22px system-ui, sans-serif";
    ctx.fillText("0,10 € / λίτρο", 128, 136);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
};

/** The machine, standing on the origin with its front towards +z (like the people). */
export const waterKiosk = (): THREE.Group => {
  const group = new THREE.Group();
  const blue = new THREE.MeshStandardMaterial({ color: 0x1b6fb8, roughness: 0.55, metalness: 0.1 });
  const steel = new THREE.MeshStandardMaterial({ color: 0xb9c0c6, roughness: 0.35, metalness: 0.7 });
  const dark = new THREE.MeshStandardMaterial({ color: 0x1a2630, roughness: 0.8 });
  const part = (geometry: THREE.BufferGeometry, material: THREE.Material, x: number, y: number, z: number): THREE.Mesh => {
    const mesh = new THREE.Mesh(geometry, material);
    mesh.position.set(x, y, z);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    group.add(mesh);
    return mesh;
  };
  part(new THREE.BoxGeometry(WIDTH + 0.2, 0.12, DEPTH + 0.2), new THREE.MeshStandardMaterial({ color: 0xc9c4b8, roughness: 0.9 }), 0, 0.06, 0);
  part(new THREE.BoxGeometry(WIDTH, HEIGHT, DEPTH), blue, 0, 0.12 + HEIGHT / 2, 0);
  // A little roof against the sun.
  part(new THREE.BoxGeometry(WIDTH + 0.3, 0.06, DEPTH + 0.5), blue, 0, 0.12 + HEIGHT + 0.03, 0.12);
  // The niche where the bottle goes, with the tap above it and a drip tray below.
  part(new THREE.BoxGeometry(0.5, 0.62, 0.04), dark, -0.18, 0.95, DEPTH / 2 + 0.005);
  part(new THREE.CylinderGeometry(0.02, 0.02, 0.14), steel, -0.18, 1.2, DEPTH / 2 + 0.06);
  part(new THREE.BoxGeometry(0.5, 0.03, 0.16), steel, -0.18, 0.64, DEPTH / 2 + 0.08);
  // Coin slot and button.
  part(new THREE.BoxGeometry(0.2, 0.3, 0.03), steel, 0.32, 1.1, DEPTH / 2 + 0.01);
  part(new THREE.CylinderGeometry(0.035, 0.035, 0.03).rotateX(Math.PI / 2), new THREE.MeshStandardMaterial({ color: 0x2fae5d, roughness: 0.4 }), 0.32, 0.86, DEPTH / 2 + 0.02);
  const board = part(new THREE.PlaneGeometry(0.9, 0.56), new THREE.MeshStandardMaterial({ map: sign(), roughness: 0.6 }), 0, 1.78, DEPTH / 2 + 0.006);
  board.castShadow = false;
  return group;
};
