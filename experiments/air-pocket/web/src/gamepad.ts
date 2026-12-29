// Game controllers via the Gamepad API. Browsers don't send events for buttons, so the shell
// polls once per frame; everything here is a pure read of one snapshot.

/** What a controller is asking for right now. */
export type PadPressed = {
  readonly left: boolean;
  readonly right: boolean;
  readonly jump: boolean;
  readonly hop: boolean;
  /** Start a game / continue (A or Start). */
  readonly confirm: boolean;
};

export const NO_PAD: PadPressed = { left: false, right: false, jump: false, hop: false, confirm: false };

// "standard" mapping (https://w3c.github.io/gamepad/#remapping): 0 A/Cross, 1 B/Circle,
// 9 Start/Options, 12–15 d-pad up/down/left/right; axes 0 and 1 are the left stick.
const A = 0;
const B = 1;
const START = 9;
const UP = 12;
const DOWN = 13;
const LEFT = 14;
const RIGHT = 15;
/** Stick travel before it counts, so a resting or worn stick doesn't walk the miner. */
const DEAD_ZONE = 0.5;

const held = (pad: Gamepad, index: number): boolean => pad.buttons[index]?.pressed ?? false;

/** Pure: one controller's buttons and left stick as directions, jump and confirm. */
export const readPad = (pad: Gamepad): PadPressed => {
  const [x = 0, y = 0] = pad.axes;
  return {
    left: held(pad, LEFT) || x < -DEAD_ZONE,
    right: held(pad, RIGHT) || x > DEAD_ZONE,
    jump: held(pad, A) || held(pad, B) || held(pad, UP),
    hop: held(pad, DOWN) || y > DEAD_ZONE + 0.2,
    confirm: held(pad, A) || held(pad, START),
  };
};

/** Pure: several controllers act as one (any of them can play). */
export const mergePads = (pads: readonly PadPressed[]): PadPressed =>
  pads.reduce(
    (a, b) => ({ left: a.left || b.left, right: a.right || b.right, jump: a.jump || b.jump, hop: a.hop || b.hop, confirm: a.confirm || b.confirm }),
    NO_PAD,
  );

/** Connected controllers (the browser lists empty slots as null). */
export const connectedPads = (nav: Navigator): readonly Gamepad[] =>
  typeof nav.getGamepads === "function" ? nav.getGamepads().filter((p): p is Gamepad => p !== null && p.connected) : [];
