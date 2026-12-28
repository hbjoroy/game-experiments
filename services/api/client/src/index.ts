// The browser client of the games API, served as /api/client.js. A game loads it at run time, so
// games need no dependency on it and every game gets a new version at once.
//
//   const { connect } = await import("/api/client.js");
//   const games = await connect("arcweld");          // undefined when there is no leaderboard
//   home.append(games.board({ rows: 3 }));           // the front page board
//   dialog.append(games.result());                   // what became of the last run
//   games.started(); games.finished(12300);
//   if (games.busy()) return;                        // one of our screens is open: ignore pads

import { signIn } from "./api";
import { createScreens, isolate, type Screens } from "./dialog";
import { frontPage, result as resultHtml } from "./render";
import { createStore, type Store } from "./state";
import { boardStyle, resultStyle } from "./style";

export type Games = {
  readonly board: (options?: { readonly rows?: number }) => HTMLElement;
  readonly result: () => HTMLElement;
  readonly started: () => void;
  readonly finished: (score: number) => void;
  readonly busy: () => boolean;
};

const mount = (name: string, style: string, store: Store, screens: Screens, html: () => string): HTMLElement => {
  const host = document.createElement(name);
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `<style>${style}</style><div></div>`;
  const body = root.querySelector("div") as HTMLElement;
  let drawn = "";
  const draw = (): void => {
    const next = html();
    if (next === drawn) return;
    drawn = next;
    body.innerHTML = next;
  };
  isolate(host);
  body.addEventListener("click", (event) => {
    const target = event.target instanceof Element ? event.target.closest<HTMLElement>("[data-do]") : null;
    if (!target) return;
    target.blur();
    switch (target.dataset.do) {
      case "open":
        return screens.leaderboard();
      case "tag":
        return screens.tag();
      case "sign-in":
        return signIn();
      case "send":
        return void store.send();
    }
  });
  store.subscribe(draw);
  draw();
  return host;
};

const FAILED = "#sign-in=failed";

export const connect = async (game: string): Promise<Games | undefined> => {
  const store = createStore(game);
  if (!(await store.load())) return undefined;
  const screens = createScreens(store);
  if (location.hash === FAILED) {
    history.replaceState(history.state, "", location.pathname + location.search);
    store.notify("You were not signed in. Try again when you like.");
  }
  if (store.get()?.me.kind === "New") screens.tag();
  return {
    board: ({ rows = 5 } = {}) =>
      mount("games-board", boardStyle, store, screens, () => {
        const state = store.get();
        return state ? frontPage(state, rows) : "";
      }),
    result: () =>
      mount("games-result", resultStyle, store, screens, () => {
        const state = store.get();
        return state ? resultHtml(state.run, state.board.format) : "";
      }),
    started: store.started,
    finished: (score) => void store.finished(score),
    busy: screens.open,
  };
};
