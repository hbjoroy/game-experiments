import init, { Game } from "./wasm/game";
import { audio } from "./audio";
import { fullscreen, needsHomeScreen } from "./fullscreen";
import { connectGames, type Games } from "./games";
import { haptics } from "./haptics";
import { createView } from "./scene";
import { controller as gamepad, input } from "./input";
import { byId, text, type Command, type Effect, type View } from "./types";
import { registerOffline } from "./pwa";

const names = ["Drift yard", "Ion foundry", "Ghost relay", "Ice terminal", "Nova core"];
const digits = (n: number) => String(n).padStart(6, "0");
const storage = (key: string, value?: string) => {
  try {
    const name = "arcweld." + key;
    if (value !== undefined) localStorage.setItem(name, value);
    return localStorage.getItem(name);
  } catch {
    return null;
  }
};
const compact = matchMedia("(pointer:coarse),(max-width:720px)");
const instructions = (pad: boolean) =>
  `<p><b class="cyan">Follow the rail</b> with ${pad ? "the D-pad or left stick" : compact.matches ? "your thumb anywhere. The pad follows it" : "arrows or WASD"}. ${pad ? "Press A" : compact.matches ? "Tap Weld" : "Press Space"} once, then steer into the grid. Return to a lit rail to seal the side without the <b class="red">pink storm</b>.</p>
<p><b class="amber">Guard the wire.</b> Crossing it or touching plasma costs a life. Reverse to reel it in. Trap small sparks for a bonus.</p>
<p><b class="red">Outrun the mine.</b> It follows the rail after 12 seconds or your open wire after 4. Finish a weld to shake it off.</p>
<p><b class="cyan">${!pad && compact.matches ? "Tap Pulse" : "Press X"}</b> to slow plasma for three seconds. Its arms fan out and grow on every deck. Gold cells restore Pulse. ${pad ? "Press B to pause or go back. RB switches the camera and View toggles full screen." : "Reach the target on all five decks."}</p>${needsHomeScreen ? "\n<p><b>Full screen on iPhone:</b> tap Share, then Add to Home Screen, and open Arcweld from its icon.</p>" : ""}`;

const run = async () => {
  await init();
  const game = new Game(crypto.getRandomValues(new Uint32Array(1))[0] ?? 7);
  const scene = createView();
  const sound = audio();
  const buzz = haptics(gamepad);
  const modal = byId("modal") as HTMLDialogElement;
  let state: View = game.view();
  let best = Number(storage("best")) || 0;
  let muted = storage("mute") === "yes";
  let oldTime = 0;
  let help = false;
  let controller = false;
  let resetInput = () => {};
  let steady = storage("camera") === "steady";
  let games: Games | undefined;
  // Presentation only. A brief freeze on impact and a pause before the closing dialog.
  let freeze = 0;
  let finale: { left: number; readonly show: () => void } | undefined;
  const bind = (id: string, action: () => void) => {
    byId(id).onclick = () => {
      byId(id).blur();
      action();
    };
  };
  // Browsers send no click for a second finger. These buttons act on the press itself, so they
  // work while the other thumb steers. Keyboard and assistive clicks arrive without a press.
  const press = (id: string, action: () => void) => {
    const node = byId(id);
    let pressed = false;
    node.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      pressed = true;
      node.classList.add("down");
      action();
    });
    for (const end of ["pointerup", "pointercancel", "lostpointercapture"])
      node.addEventListener(end, () => node.classList.remove("down"));
    node.addEventListener("click", (e) => {
      node.blur();
      if (e.detail === 0 || !pressed) action();
      pressed = false;
    });
  };
  const applySound = () => {
    byId("waves").setAttribute(
      "d",
      muted ? "M16 9l6 6m-6 0 6-6" : "M16 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14",
    );
    byId("sound").setAttribute("aria-label", muted ? "Enable sound" : "Mute sound");
  };
  const mute = () => {
    muted = !muted;
    sound.mute(muted);
    applySound();
    storage("mute", muted ? "yes" : "no");
  };
  const applyCamera = () => text("camera", "Camera: " + (steady ? "Steady" : "Action"));
  const camera = () => {
    steady = !steady;
    storage("camera", steady ? "steady" : "action");
    applyCamera();
    scene.redraw();
  };
  applyCamera();
  if (muted) sound.mute(true);
  applySound();
  const display = fullscreen(
    storage,
    (state) => {
      byId("full").hidden = byId("expand").hidden = state === "Hidden";
      text("expand", state === "On" ? "Exit full screen" : "Full screen");
    },
    () => {
      const verb = compact.matches ? "Tap" : "Click";
      if (modal.open) text("expand", verb + " here for full screen");
      text("toast", compact.matches ? "Full screen: pause and tap the button" : "Press F for full screen");
      animate("toast", "show");
    },
  );
  const message = (title: string, subtitle: string, info: string, confirm: string, other: string) => {
    text("title", title);
    text("subtitle", subtitle);
    if (help) byId("info").innerHTML = instructions(controller);
    else text("info", info);
    text("confirm", confirm);
    text("other", other);
    byId("options").hidden = !(help || state.phase === "Paused");
    byId("result").hidden = !(games && (state.phase === "Lost" || state.phase === "Won"));
    modal.showModal();
  };
  const hud = () => {
    text("deck", "Deck 0" + state.level + " / 05");
    text("name", names[state.level - 1] ?? "");
    text("score", digits(state.score));
    text("sealed", state.percent + "%");
    text("goal", "/ " + state.goal + "%");
    byId("progress").style.width = Math.min(100, (state.percent / state.goal) * 100) + "%";
    const pulse = byId("pulse");
    pulse.style.setProperty("--charge", state.charge + "%");
    pulse.classList.toggle("cooling", state.charge !== 100);
    text(
      "power",
      state.charge === 100
        ? "Pulse"
        : state.pulse > 0
          ? (state.pulse / 60).toFixed(1) + " s"
          : state.charge + "%",
    );
    const hearts = byId("hearts");
    if (hearts.dataset.lives !== String(state.lives)) {
      hearts.dataset.lives = String(state.lives);
      hearts.setAttribute("aria-label", state.lives + " lives");
      hearts.innerHTML = '<i class="live"></i>'.repeat(state.lives) + "<i></i>".repeat(3 - state.lives);
    }
    const armed = state.welder === "Armed";
    const cutting = state.trail.length > 0;
    const weld = byId("weld");
    const active = String(armed || cutting);
    if (weld.getAttribute("aria-pressed") !== active) weld.setAttribute("aria-pressed", active);
    text("mode", cutting ? "Live" : armed ? "Ready" : "Weld");
    text("trigger", controller ? "A" : "Space");
    const { mine } = state;
    const escapeHint =
      cutting || armed
        ? "finish a weld!"
        : controller
          ? "A to weld!"
          : compact.matches
            ? "tap Weld!"
            : "Space to weld!";
    const alarm =
      mine.kind === "Hunting"
        ? `Mine in pursuit · ${escapeHint}`
        : mine.kind === "Countdown" && mine.ticks <= 120
          ? `Mine in ${(Math.ceil(mine.ticks / 6) / 10).toFixed(1)} s · ${escapeHint}`
          : "";
    byId("hint").classList.toggle("danger", alarm !== "");
    const hint = state.stun
      ? "Back on the rail"
      : cutting
        ? "Reach a lit rail to seal the cut"
        : armed
          ? "Welder ready · steer into the grid"
          : controller
            ? "Stick or D-pad to steer  ·  A to weld  ·  B to pause"
            : compact.matches
              ? "Tap Weld, then steer off the rail"
              : "Arrows / WASD to steer  ·  Space to weld";
    text("hint", alarm || hint);
  };
  // Show the finished deck first. A press after a short beat skips ahead.
  const later = (show: () => void) => {
    const wait = scene.finale();
    if (wait === 0) show();
    else finale = { left: wait, show };
  };
  const change = () => {
    resetInput();
    help = false;
    finale = undefined;
    modal.close();
    const home = state.phase === "Title";
    byId("home").hidden = !home;
    byId("play").hidden = home;
    byId("pause").hidden = home;
    const score = "Score " + digits(state.score) + "   ·   Best " + digits(best);
    const label = "Deck 0" + state.level + "   /   " + (names[state.level - 1] ?? "");
    switch (state.phase) {
      case "Title":
        text("best", digits(best));
        break;
      case "Playing":
        hud();
        break;
      case "Paused":
        message(
          "Paused",
          label,
          "Seal " +
            state.goal +
            "% of the deck. Stay clear of the storm until your wire reaches safe ground.",
          "Resume",
          "End run",
        );
        break;
      case "Clear":
        later(() =>
          message(
            "Deck sealed",
            label,
            state.percent +
              "% secured   ·   " +
              digits(state.score) +
              " points\nUp next   /   " +
              names[state.level],
            "Next deck",
            "End run",
          ),
        );
        break;
      case "Won":
        later(() => message("Orbit restored", "All five decks sealed", score, "Play again", "Main menu"));
        break;
      case "Lost":
        later(() => message("Signal lost", label, score, "Retry", "Main menu"));
        break;
    }
  };
  // A run counts when it is lost, won or ended from a dialog.
  const rank = (prev: View) => {
    const fresh = prev.phase === "Title" || prev.phase === "Lost" || prev.phase === "Won";
    if (state.phase === "Playing" && fresh) games?.started();
    if (state.phase === "Lost" || state.phase === "Won") games?.finished(state.score);
    if (state.phase === "Title" && !fresh) games?.finished(prev.score);
  };
  const animate = (id: string, name: string) => {
    const node = byId(id);
    node.className = "";
    void node.offsetWidth;
    node.className = name;
  };
  const apply = (effects: readonly Effect[]) => {
    const prev = state;
    state = game.view();
    if (state.score > best) {
      best = state.score;
      storage("best", String(best));
    }
    if (state.trail.length > prev.trail.length) sound.wire();
    if (prev.mine.kind === "Countdown") {
      const mine = state.mine;
      if (mine.kind === "Hunting") {
        sound.alarm(true);
        buzz("Mine");
      }
      if (
        mine.kind === "Countdown" &&
        mine.ticks <= 120 &&
        Math.ceil(prev.mine.ticks / 60) > Math.ceil(mine.ticks / 60)
      )
        sound.alarm(false);
    }
    for (const e of effects) {
      sound.play(e);
      scene.react(e, prev, state);
      switch (e.kind) {
        case "Weld":
          text(
            "toast",
            "+" +
              e.points +
              (e.trapped ? "   ·   Spark trapped" : e.cores ? "   ·   Pulse charged" : "   ·   Sealed"),
          );
          animate("toast", "show");
          freeze = 0.07;
          buzz(e.cores || e.trapped ? "Bonus" : "Weld");
          scene.paint(state.level, game.floor(), game.rails(), prev.trail);
          break;
        case "Launch":
          byId("toast").className = "";
          scene.paint(state.level, game.floor(), game.rails(), []);
          break;
        case "Damage":
        case "MineHit":
          animate("flash", "hit");
          freeze = 0.12;
          buzz("Hit");
          text("toast", e.kind === "MineHit" ? "Mine hit   −1" : "Wire broken   −1");
          animate("toast", "show");
          resetInput();
          break;
        case "Pulse":
          animate("flash", "slow");
          buzz("Pulse");
          break;
        case "Lose":
        case "Win":
        case "Clear":
          break;
      }
    }
    if (prev.phase !== state.phase) {
      rank(prev);
      change();
    }
    if (state.phase !== "Title") hud();
  };
  const send = (event: Command) =>
    apply(
      game.send(
        event.kind === "Steer" ? { kind: "Steer", direction: scene.direction(event.direction) } : event,
      ),
    );
  const enter = () => {
    sound.wake();
    if (finale) {
      // Ignore the tail of a frantic tap. Never confirm a dialog that is not on screen yet.
      if (finale.left < scene.finale() - 0.6) finale.left = 0;
      return;
    }
    if (state.phase === "Title") display.start();
    if (state.phase === "Playing" && state.trail.length === 0 && !state.stun) buzz("Arm");
    send({ kind: state.phase === "Playing" ? "Arm" : "Confirm" });
  };
  const back = () => {
    if (help) {
      help = false;
      modal.close();
    } else send({ kind: "Title" });
  };
  const escape = () => {
    if (help) back();
    else if (state.phase === "Playing" || state.phase === "Paused") send({ kind: "Pause" });
  };
  modal.addEventListener("cancel", (e) => {
    e.preventDefault();
    escape();
  });
  bind("sound", mute);
  const expand = () => void display.toggle("Press");
  bind("full", expand);
  bind("expand", expand);
  bind("pause", escape);
  const pulse = () => {
    sound.wake();
    send({ kind: "Pulse" });
  };
  press("weld", enter);
  press("pulse", pulse);
  bind("camera", camera);
  bind("confirm", enter);
  bind("other", back);
  bind("start", enter);
  const guide = () => {
    if (state.phase !== "Title" || help) return;
    help = true;
    message("How to play", "Field guide", "", "Start run", "Back");
  };
  bind("help", guide);
  const pause = () => {
    if (state.phase === "Playing") send({ kind: "Pause" });
  };
  const controls = input(send, buzz, {
    enter,
    camera,
    escape,
    mute,
    fullscreen: display.toggle,
    pulse,
    secondary: () => {
      if (modal.open) back();
      else guide();
    },
    pause,
    wake: sound.wake,
    controller: (active) => {
      controller = active;
      document.body.classList.toggle("controller", active);
      if (help) byId("info").innerHTML = instructions(active);
    },
  });
  resetInput = controls.reset;
  // Browser zoom can crop the controls without changing the WebGL canvas size.
  // Pause once on entry. Let the player choose when to resume.
  const viewport = window.visualViewport;
  const syncZoom = () => {
    const zoomed = (viewport?.scale ?? 1) > 1.01;
    if (zoomed && !document.body.classList.contains("zoomed")) pause();
    document.body.classList.toggle("zoomed", zoomed);
  };
  viewport?.addEventListener("resize", syncZoom);
  syncZoom();
  const leave = () => {
    controls.drop();
    pause();
  };
  window.addEventListener("blur", leave);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) leave();
  });
  void connectGames("arcweld").then((connected) => {
    games = connected;
    if (!games) return;
    byId("scores").append(games.board({ rows: 3 }));
    byId("scores").classList.add("online");
    byId("result").append(games.result());
    if (state.phase !== "Title") games.started();
  });
  change();
  text("label", "Start run");
  byId("start").removeAttribute("disabled");
  const frame = (now: number) => {
    const dt = Math.min(0.12, (now - oldTime) / 1000);
    oldTime = now;
    if (document.hasFocus() && !games?.busy()) controls.poll(state.phase === "Playing" && !state.stun);
    freeze = Math.max(0, freeze - dt);
    if (finale) {
      finale.left -= dt;
      if (finale.left <= 0) {
        const { show } = finale;
        finale = undefined;
        show();
      }
    }
    if (state.phase === "Playing") {
      apply(game.advance(freeze > 0 ? dt * 0.1 : dt));
      sound.beat(state.pulse > 0);
    }
    scene.render(state, dt, steady);
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
};

registerOffline();
run().catch((error: unknown) => {
  console.error(error);
  byId("intro").innerHTML =
    "<h2>Unable to start</h2><p>Check your connection and enable WebGL 2 and WebAssembly, then reload the page.</p>";
});
