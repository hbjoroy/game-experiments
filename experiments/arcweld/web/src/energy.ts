import * as T from "three";

const waves = 4;

// One set of uniforms feeds the floor and the plates, so light and shockwaves cross both.
export const energy = () => {
  const uniforms = {
    uTime: { value: 0 },
    uStorms: { value: [new T.Vector3(), new T.Vector3(), new T.Vector3()] },
    uBot: { value: new T.Vector3() },
    uWave: { value: Array.from({ length: waves }, () => new T.Vector4(0, 0, 9, 0)) },
    uTint: { value: Array.from({ length: waves }, () => new T.Color()) },
    uSeal: { value: 9 },
    uNeon: { value: new T.Color() },
  };
  let next = 0;
  return {
    uniforms,
    // A ring that runs over the deck from a point. Age is in seconds.
    wave: (x: number, z: number, strength: number, color: number) => {
      uniforms.uWave.value[next]?.set(x, z, 0, strength);
      uniforms.uTint.value[next]?.setHex(color);
      next = (next + 1) % waves;
    },
    advance: (dt: number) => {
      uniforms.uTime.value += dt;
      uniforms.uSeal.value += dt;
      for (const w of uniforms.uWave.value) w.z += dt;
    },
  };
};
export type Energy = ReturnType<typeof energy>;

export const field = /* glsl */ `
uniform float uTime;
uniform vec3 uNeon;
uniform vec3 uStorms[3];
uniform vec3 uBot;
uniform vec4 uWave[${waves}];
uniform vec3 uTint[${waves}];
float ring(vec4 w, vec2 p) {
  float d = length(p - w.xy) - w.z * 27.0;
  return w.w * exp(-d * d * 0.35) * exp(-w.z * 2.1);
}
// Light thrown on the deck by the plasma, the torch and the passing shockwaves.
vec3 spill(vec2 p) {
  vec3 sum = vec3(0.0);
  for (int i = 0; i < 3; i++) {
    vec2 d = p - uStorms[i].xy;
    float r = 1.0 + dot(d, d) * 0.42;
    sum += vec3(1.0, 0.045, 0.2) * uStorms[i].z / (r * r);
  }
  vec2 b = p - uBot.xy;
  sum += vec3(1.0, 0.36, 0.03) * uBot.z / pow(1.0 + dot(b, b) * 0.3, 2.0);
  for (int i = 0; i < ${waves}; i++) sum += uTint[i] * ring(uWave[i], p);
  return sum;
}
// The grid is a rubber sheet. Plasma pulls it in and shockwaves push it out.
vec2 warp(vec2 p) {
  vec2 q = p;
  for (int i = 0; i < 3; i++) {
    vec2 d = p - uStorms[i].xy;
    q += d * uStorms[i].z * 0.62 * exp(-dot(d, d) * 0.12);
  }
  for (int i = 0; i < ${waves}; i++) {
    vec2 d = p - uWave[i].xy;
    q -= d / max(length(d), 0.5) * ring(uWave[i], p) * 0.6;
  }
  return q;
}
`;
