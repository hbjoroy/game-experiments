// Post-processing: soft shading where surfaces meet (ground-truth ambient occlusion, GTAO) and a
// gentle colour grade, warm in the light and cool in the shade, with a slight vignette. `?lite`
// in the URL turns it off for slow devices (the default on phones); the scene is then drawn straight to the screen.

import * as THREE from "three";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { GTAOPass } from "three/examples/jsm/postprocessing/GTAOPass.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { ShaderPass } from "three/examples/jsm/postprocessing/ShaderPass.js";

export type Quality = "Full" | "Lite";

export type Post = {
  readonly render: () => void;
  readonly resize: (width: number, height: number) => void;
};

/** `?lite` or `?full` choose; otherwise phones and tablets (coarse pointer) get Lite, since the
 * ambient-occlusion pass costs more than most mobile GPUs can spare. */
export const qualityFrom = (search: string, coarse: boolean): Quality => {
  const params = new URLSearchParams(search);
  return params.has("lite") ? "Lite" : params.has("full") ? "Full" : coarse ? "Lite" : "Full";
};

/** Runs on the display-referred image after tone mapping, so the numbers read like a photo
 * editor's: a touch more saturation, a soft S-curve, split toning and a vignette. */
const grade = {
  name: "Grade",
  uniforms: { tDiffuse: { value: null } },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: /* glsl */ `
    uniform sampler2D tDiffuse;
    varying vec2 vUv;
    void main() {
      vec4 c = texture2D(tDiffuse, vUv);
      vec3 col = c.rgb;
      float l = dot(col, vec3(0.2126, 0.7152, 0.0722));
      col = mix(vec3(l), col, 1.12);
      col *= mix(vec3(0.99, 0.99, 1.01), vec3(1.035, 1.0, 0.95), smoothstep(0.15, 0.85, l));
      col = mix(col, col * col * (3.0 - 2.0 * col), 0.22);
      vec2 d = vUv - 0.5;
      col *= 1.0 - 0.32 * dot(d, d);
      gl_FragColor = vec4(clamp(col, 0.0, 1.0), c.a);
    }`,
};

/** `aoBox`: where ambient occlusion applies (three coordinates): the map, not the distant backdrop,
 * whose depth at kilometres is too coarse for it (it came out black). */
export const createPost = (renderer: THREE.WebGLRenderer, scene: THREE.Scene, camera: THREE.PerspectiveCamera, quality: Quality, aoBox: THREE.Box3): Post => {
  switch (quality) {
    case "Lite":
      return { render: () => renderer.render(scene, camera), resize: () => undefined };
    case "Full": {
      const size = renderer.getSize(new THREE.Vector2());
      // Multisampled, so edges stay as smooth as the plain renderer's antialias.
      const target = new THREE.WebGLRenderTarget(size.x, size.y, { type: THREE.HalfFloatType, samples: 4 });
      const composer = new EffectComposer(renderer, target);
      composer.addPass(new RenderPass(scene, camera));
      const ao = new GTAOPass(scene, camera, size.x, size.y);
      // In metres: shade within about a metre of a corner, not across whole lanes.
      ao.updateGtaoMaterial({ radius: 1.4, distanceExponent: 1.3, thickness: 2.0, scale: 1.0, samples: 12 });
      ao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 4, rings: 2, samples: 12 });
      ao.blendIntensity = 1.0;
      ao.setSceneClipBox(aoBox);
      composer.addPass(ao);
      composer.addPass(new OutputPass());
      composer.addPass(new ShaderPass(grade));
      return {
        render: () => composer.render(),
        resize: (w, h) => {
          composer.setPixelRatio(renderer.getPixelRatio());
          composer.setSize(w, h);
        },
      };
    }
  }
};
