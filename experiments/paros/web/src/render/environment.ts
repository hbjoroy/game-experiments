// Aegean afternoon: physical sky, image-based lighting from it, a warm sun with soft shadows
// that follow the player, and a reflective sea.

import * as THREE from "three";
import { Sky } from "three/examples/jsm/objects/Sky.js";
import { Water } from "three/examples/jsm/objects/Water.js";
import { SEA_LEVEL } from "../types";
import { waterNormals } from "./textures";

export type Environment = {
  /** Keep the shadow camera centred on what the player sees. */
  readonly follow: (focus: THREE.Vector3) => void;
  readonly animate: (time: number) => void;
  /** The light of the day: the morning the game opens on, or the evening after the errands. */
  readonly light: (time: "Morning" | "Evening") => void;
};

/** Evening: the sun low over the bay to the west-north-west, an hour before it sets. */
const EVENING_ELEVATION = 9;
const EVENING_AZIMUTH = 288;

/** three's azimuth here: 0 = north (-z), clockwise towards east (+x). */
const sunDirection = (elevation: number, azimuth: number): THREE.Vector3 => {
  const phi = THREE.MathUtils.degToRad(90 - elevation);
  const theta = THREE.MathUtils.degToRad(azimuth);
  return new THREE.Vector3(Math.sin(phi) * Math.sin(theta), Math.cos(phi), -Math.sin(phi) * Math.cos(theta)).normalize();
};

/** Sun position: a summer morning, the sun over the hills to the east-south-east. */
const SUN_ELEVATION = 32;
const SUN_AZIMUTH = 112;
const SHADOW_RADIUS = 45;

export const buildEnvironment = (renderer: THREE.WebGLRenderer, scene: THREE.Scene): Environment => {
  // Mutated in place by `light`: the one vector the sun, its shadows and the sky follow.
  const sunDir = sunDirection(SUN_ELEVATION, SUN_AZIMUTH);

  const sky = new Sky();
  sky.scale.setScalar(20000);
  const u = sky.material.uniforms;
  const set = (name: string, value: number | THREE.Vector3): void => {
    const uniform = u[name];
    if (uniform) uniform.value = value;
  };
  set("turbidity", 3.5);
  set("rayleigh", 1.4);
  set("mieCoefficient", 0.004);
  set("mieDirectionalG", 0.8);
  set("sunPosition", sunDir.clone());
  scene.add(sky);

  // Image-based lighting: render the sky once into an environment map.
  const pmrem = new THREE.PMREMGenerator(renderer);
  const skyScene = new THREE.Scene();
  const skyCopy = new Sky();
  skyCopy.scale.setScalar(20000);
  skyCopy.material.uniforms = THREE.UniformsUtils.clone(sky.material.uniforms);
  skyScene.add(skyCopy);
  scene.environment = pmrem.fromScene(skyScene, 0, 0.1, 30000).texture;
  scene.environmentIntensity = 0.16;
  pmrem.dispose();

  scene.fog = new THREE.Fog(0xcfd9e0, 350, 2400);

  const sun = new THREE.DirectionalLight(0xffedd6, 4.2);
  sun.castShadow = true;
  sun.shadow.mapSize.set(4096, 4096);
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.03;
  const cam = sun.shadow.camera;
  cam.left = -SHADOW_RADIUS;
  cam.right = SHADOW_RADIUS;
  cam.top = SHADOW_RADIUS;
  cam.bottom = -SHADOW_RADIUS;
  cam.near = 1;
  cam.far = 400;
  cam.updateProjectionMatrix();
  scene.add(sun, sun.target);
  // Fill: sky from above, and from below the warm light that sunlit whitewash and paving throw
  // back into the shade, which is why shaded walls in the Cyclades read cream-grey, not blue.
  const fill = new THREE.HemisphereLight(0xd6e4f5, 0xe6d2b0, 0.85);
  scene.add(fill);

  const water = new Water(new THREE.PlaneGeometry(12000, 12000), {
    textureWidth: 1024,
    textureHeight: 1024,
    waterNormals: waterNormals(),
    sunDirection: sunDir.clone(),
    sunColor: 0xfff1d6,
    waterColor: 0x0a4a66,
    distortionScale: 2.2,
    fog: true,
  });
  water.rotation.x = -Math.PI / 2;
  water.position.y = SEA_LEVEL;
  scene.add(water);

  return {
    follow: (focus) => {
      sun.target.position.copy(focus);
      sun.position.copy(focus).addScaledVector(sunDir, 200);
    },
    animate: (time) => {
      const t = water.material.uniforms["time"];
      if (t) t.value = time * 0.6;
    },
    light: (time) => {
      const evening = time === "Evening";
      sunDir.copy(evening ? sunDirection(EVENING_ELEVATION, EVENING_AZIMUTH) : sunDirection(SUN_ELEVATION, SUN_AZIMUTH));
      set("sunPosition", sunDir.clone());
      set("turbidity", evening ? 6 : 3.5);
      set("rayleigh", evening ? 2.6 : 1.4);
      sun.color.set(evening ? 0xffb070 : 0xffedd6);
      sun.intensity = evening ? 3.0 : 4.2;
      fill.color.set(evening ? 0xb9c4e6 : 0xd6e4f5);
      fill.groundColor.set(evening ? 0xe8b98a : 0xe6d2b0);
      fill.intensity = evening ? 0.6 : 0.85;
      if (scene.fog) scene.fog.color.set(evening ? 0xe3c2a4 : 0xcfd9e0);
      const waterSun = water.material.uniforms["sunDirection"];
      if (waterSun) (waterSun.value as THREE.Vector3).copy(sunDir);
      const waterSunColour = water.material.uniforms["sunColor"];
      if (waterSunColour) (waterSunColour.value as THREE.Color).set(evening ? 0xffb070 : 0xfff1d6);
    },
  };
};
