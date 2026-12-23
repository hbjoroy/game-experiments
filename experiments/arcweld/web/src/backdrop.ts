import * as T from "three";
import { group, mesh, noise } from "./shapes";

// A planet below the yard and stars around it. Both sit far behind the deck, so every camera
// move shows real parallax.
export const backdrop = (scene: T.Scene) => {
  const sky = group(scene);
  const rand = noise(9041);
  const at = new Float32Array(1400 * 3);
  const shade = new Float32Array(1400 * 3);
  for (let i = 0; i < 1400; i++) {
    const v = new T.Vector3(rand() - 0.5, rand() - 0.5, rand() - 0.5).normalize().multiplyScalar(330);
    v.toArray(at, i * 3);
    const b = 0.25 + rand() ** 4 * 1.7;
    shade.set([b * 0.75, b * 0.9, b], i * 3);
  }
  const geometry = new T.BufferGeometry();
  geometry.setAttribute("position", new T.BufferAttribute(at, 3));
  geometry.setAttribute("color", new T.BufferAttribute(shade, 3));
  const stars = new T.Points(
    geometry,
    new T.PointsMaterial({ size: 1.7, sizeAttenuation: false, vertexColors: true, fog: false }),
  );
  stars.frustumCulled = false;
  sky.add(stars);

  const uniforms = { uRim: { value: new T.Color(0x2ad0ff) }, uTurn: { value: 0 } };
  const planet = mesh(
    scene,
    new T.SphereGeometry(1, 96, 64),
    new T.ShaderMaterial({
      uniforms,
      vertexShader: /* glsl */ `
        varying vec3 vNormal, vEye, vAt;
        void main() {
          vAt = position;
          vNormal = normalize(mat3(modelMatrix) * normal);
          vec4 world = modelMatrix * vec4(position, 1.0);
          vEye = normalize(cameraPosition - world.xyz);
          gl_Position = projectionMatrix * viewMatrix * world;
        }`,
      fragmentShader: /* glsl */ `
        varying vec3 vNormal, vEye, vAt;
        uniform vec3 uRim;
        uniform float uTurn;
        float hash(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
        float soft(vec2 p) {
          vec2 i = floor(p), f = fract(p);
          f = f * f * (3.0 - 2.0 * f);
          return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x),
                     mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
        }
        void main() {
          vec3 n = normalize(vNormal);
          vec2 p = vec2(atan(vAt.z, vAt.x) * 4.0 + uTurn, vAt.y * 9.0);
          float drift = soft(p * 1.3);
          float bands = soft(vec2(p.x * 0.7 + drift * 1.4, p.y * 2.6 + drift * 2.0)) * 0.6
                      + soft(p * vec2(3.0, 9.0) + drift * 3.0) * 0.4;
          float day = smoothstep(-0.25, 0.9, dot(n, normalize(vec3(-0.75, 0.55, -0.35))));
          float edge = pow(1.0 - clamp(dot(n, vEye), 0.0, 1.0), 3.0);
          vec3 ground = mix(vec3(0.004, 0.016, 0.04), uRim * 0.13, bands * day);
          float city = step(0.985, hash(floor(p * vec2(150.0, 110.0)))) * (1.0 - day) * soft(p * 5.0);
          vec3 color = ground + uRim * edge * (0.12 + day * 0.95) + vec3(1.0, 0.45, 0.14) * city * 0.35;
          gl_FragColor = vec4(color, 1.0);
          #include <colorspace_fragment>
        }`,
    }),
    -58,
    -108,
    -66,
  );
  planet.scale.setScalar(86);
  return {
    tint: (color: number) => uniforms.uRim.value.setHex(color).lerp(new T.Color(0x2a9cff), 0.45),
    update: (camera: T.Camera, dt: number) => {
      sky.position.copy(camera.position);
      uniforms.uTurn.value += dt * 0.012;
    },
  };
};
