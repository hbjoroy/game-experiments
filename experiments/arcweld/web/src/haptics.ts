export type Cue = "Turn" | "Arm" | "Weld" | "Bonus" | "Hit" | "Pulse" | "Mine";
type Rumble = readonly [milliseconds: number, strong: number, weak: number];

const cues: Readonly<Record<Cue, { readonly phone: readonly number[]; readonly pad?: Rumble }>> = {
  // A thumb on glass needs a tick per turn. A stick already gives that feedback itself.
  Turn: { phone: [7] },
  Arm: { phone: [14], pad: [60, 0, 0.35] },
  Weld: { phone: [18, 30, 42], pad: [230, 0.55, 0.4] },
  Bonus: { phone: [24, 40, 24, 40, 60], pad: [380, 0.7, 0.8] },
  Hit: { phone: [170], pad: [450, 1, 0.7] },
  Pulse: { phone: [28], pad: [260, 0.15, 0.6] },
  Mine: { phone: [35, 45, 35], pad: [300, 0.45, 0.2] },
};

// Vibration is an extra. Safari on iPhone has no vibration for pages and some browsers have no
// controller rumble, so nothing may depend on it.
export const haptics = (controller: () => Gamepad | null | undefined) => (cue: Cue) => {
  const { phone, pad } = cues[cue];
  // Not every browser that lists a controller gives it a motor, whatever the type says.
  const motor: GamepadHapticActuator | null | undefined = controller()?.vibrationActuator;
  try {
    if (motor && pad) {
      const [duration, strongMagnitude, weakMagnitude] = pad;
      motor.playEffect("dual-rumble", { duration, strongMagnitude, weakMagnitude }).catch(() => undefined);
    } else navigator.vibrate?.([...phone]);
  } catch {
    // Some embedded browsers throw instead of refusing quietly.
  }
};
export type Buzz = ReturnType<typeof haptics>;
