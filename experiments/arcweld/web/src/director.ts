import * as T from "three";

// The director frames the action. A shot says how to look and what must be visible. The camera
// position follows from that, so no shot can hide the robot or a threat behind the HUD.
type Box = readonly [x0: number, x1: number, z0: number, z1: number];
export type Shot = {
  readonly tilt: number;
  readonly yaw: number;
  readonly fov: number;
  readonly box: Box;
};
type Pose = { tilt: number; yaw: number; fov: number; box: [number, number, number, number] };

const pose = (s: Shot): Pose => ({ ...s, box: [...s.box] });

export const director = (camera: T.PerspectiveCamera) => {
  let view = { width: 1, height: 1, top: 0, bottom: 0, side: 0 };
  let now: Pose | undefined;
  let trauma = 0;
  let clock = 0;
  const forward = new T.Vector3(),
    right = new T.Vector3(),
    up = new T.Vector3(),
    point = new T.Vector3();

  // Closed-form fit. Each edge of the safe area is a plane that every corner must stay inside of.
  const place = ({ tilt, yaw, fov, box }: Pose) => {
    const { width, height, top, bottom, side } = view;
    forward.set(-Math.sin(tilt) * Math.sin(yaw), -Math.cos(tilt), -Math.sin(tilt) * Math.cos(yaw));
    right.set(Math.cos(yaw), 0, -Math.sin(yaw));
    up.crossVectors(right, forward);
    const tan = Math.tan((fov * Math.PI) / 360);
    const lateral = (tan * (width - side)) / height;
    const above = tan * (1 - (2 * top) / height),
      below = tan * (1 - (2 * bottom) / height);
    let minX = Infinity,
      maxX = -Infinity,
      minY = Infinity,
      maxY = -Infinity;
    for (const x of [box[0], box[1]])
      for (const z of [box[2], box[3]])
        for (const y of [0, 1.6]) {
          point.set(x, y, z);
          const a = point.dot(right),
            b = point.dot(up),
            d = point.dot(forward);
          minX = Math.min(minX, a + lateral * d);
          maxX = Math.max(maxX, a - lateral * d);
          minY = Math.min(minY, b + below * d);
          maxY = Math.max(maxY, b - above * d);
        }
    const depth = Math.min((minX - maxX) / (2 * lateral), (minY - maxY) / (above + below));
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY + (above - below) * depth) / 2;
    camera.position
      .set(0, 0, 0)
      .addScaledVector(right, cx)
      .addScaledVector(up, cy)
      .addScaledVector(forward, depth);
    camera.up.copy(up);
    camera.lookAt(point.copy(camera.position).add(forward));
    camera.fov = fov;
    camera.aspect = width / height;
  };

  const ease = (dt: number, speed: number) => 1 - Math.exp(-dt * speed);
  return {
    resize: (width: number, height: number, top: number, bottom: number, side: number) => {
      view = { width, height, top, bottom, side };
    },
    cut: (shot: Shot) => {
      now = pose(shot);
    },
    shake: (amount: number) => {
      trauma = Math.min(1, trauma + amount);
    },
    update: (shot: Shot, dt: number, speed: number) => {
      clock += dt;
      now ??= pose(shot);
      const k = ease(dt, speed);
      now.tilt += (shot.tilt - now.tilt) * k;
      now.yaw += (shot.yaw - now.yaw) * k;
      now.fov += (shot.fov - now.fov) * k;
      for (const i of [0, 1, 2, 3] as const) now.box[i] += (shot.box[i] - now.box[i]) * k;
      place(now);
      trauma = Math.max(0, trauma - dt * 1.9);
      const power = trauma ** 2 * camera.fov * 0.0011;
      camera.rotateZ(power * Math.sin(clock * 71));
      camera.rotateX(power * Math.sin(clock * 83 + 1));
      camera.rotateY(power * Math.sin(clock * 97 + 2));
      const distance = Math.abs(camera.position.y) / Math.max(0.2, Math.cos(now.tilt));
      camera.near = Math.max(0.4, distance * 0.12);
      camera.far = 420;
      camera.updateProjectionMatrix();
      return distance;
    },
  };
};
