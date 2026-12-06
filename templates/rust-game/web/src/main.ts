import init, { Game } from "./wasm/game";
import { createInput } from "./input";
import { createView } from "./scene";
import type { Effect, Phase } from "./types";

const element = (id: string): HTMLElement => {
  const el = document.getElementById(id);
  if (!el) throw new Error(`#${id} missing`);
  return el;
};

const playEffect = (effect: Effect): void => {
  // Hook up audio (e.g. howler) here.
  console.debug("effect", effect);
};

const main = async (): Promise<void> => {
  await init();
  const game = new Game(Date.now() >>> 0);
  const input = createInput(window);
  const view = createView(element("app"), Game.arenaHalfSize(), element("hud"), element("message"));

  view.resize();
  window.addEventListener("resize", view.resize);
  input.onConfirm(() => (game.send({ kind: "Confirm" }) as Effect[]).forEach(playEffect));

  const frame = (last: number) => (now: number): void => {
    const effects = [
      ...(game.send(input.steer()) as Effect[]),
      ...(game.advance(Math.min((now - last) / 1000, 0.25)) as Effect[]),
    ];
    effects.forEach(playEffect);
    view.render(game.phase() as Phase);
    requestAnimationFrame(frame(now));
  };
  requestAnimationFrame(frame(performance.now()));
};

main().catch((err: unknown) => {
  console.error(err);
  element("message").textContent = "Failed to start — see console.";
});
