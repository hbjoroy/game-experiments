// The two screens on top of a game: the full leaderboard and the gamer tag. One <dialog>, so
// focus, Escape and the backdrop behave as the browser does them.

import { api, signIn, type Period } from "./api";
import { deleteForm, fullBoard, tagForm, type Listing } from "./render";
import type { Store } from "./state";
import { dialogStyle } from "./style";

export type Screens = { readonly leaderboard: () => void; readonly tag: () => void; readonly open: () => boolean };

const ROWS = 100;

/** Games listen for keys and touches on the whole window. What happens in here is not for them. */
export const isolate = (host: HTMLElement): void =>
  ["keydown", "keyup", "pointerdown", "pointerup", "mousedown", "mouseup", "touchstart", "touchend", "click", "wheel"].forEach((type) =>
    host.addEventListener(type, (event) => event.stopPropagation()),
  );

export const createScreens = (store: Store): Screens => {
  const host = document.createElement("games-screens");
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `<style>${dialogStyle}</style><dialog><div class="body"></div></dialog>`;
  const dialog = root.querySelector("dialog") as HTMLDialogElement;
  const body = root.querySelector(".body") as HTMLElement;
  document.body.append(host);
  isolate(host);
  // Focus can also sit on the page behind the dialog, after a click on the backdrop.
  for (const type of ["keydown", "keyup"] as const)
    window.addEventListener(
      type,
      (event) => {
        if (!dialog.open || event.composedPath().includes(host)) return;
        event.stopImmediatePropagation();
        if (type === "keydown" && event.key === "Escape") dialog.close();
      },
      { capture: true },
    );

  let period: Period = "all-time";
  let listing: Listing = { kind: "Loading" };
  // Answers can arrive late. Only the newest question's answer is drawn.
  let asked = 0;

  const show = (html: string): void => {
    body.innerHTML = html;
    if (!dialog.open) dialog.showModal();
  };
  const problem = (message: string): void => {
    const node = body.querySelector(".problem");
    if (node) node.textContent = message;
  };

  const drawBoard = (): void => {
    const state = store.get();
    if (state) show(fullBoard(state.board.title, period, listing, state.me));
  };
  const leaderboard = async (next: Period): Promise<void> => {
    const mine = ++asked;
    // Keep the old rows up while the other tab loads, so the dialog does not jump.
    if (listing.kind !== "Ready" || !dialog.open) listing = { kind: "Loading" };
    period = next;
    drawBoard();
    const answer = await api.board(store.game, next, ROWS);
    if (mine !== asked || !dialog.open) return;
    listing = answer.ok ? { kind: "Ready", board: answer.value } : { kind: "Failed" };
    drawBoard();
    body.querySelector<HTMLElement>(`[data-do="${next}"]`)?.focus({ preventScroll: true });
  };

  const tag = (): void => {
    const me = store.get()?.me;
    if (!me) return;
    if (me.kind === "Guest") return signIn();
    asked += 1;
    show(tagForm(me));
    const field = body.querySelector("input");
    field?.focus();
    field?.select();
  };

  const save = async (form: HTMLFormElement): Promise<void> => {
    const submit = form.querySelector<HTMLButtonElement>("[type=submit]");
    const field = form.querySelector("input");
    if (!submit || !field) return;
    submit.disabled = true;
    problem("");
    const answer = await api.rename(field.value);
    submit.disabled = false;
    if (answer.ok) {
      dialog.close();
      return store.become(answer.value);
    }
    if (answer.problem.kind === "TagTaken") {
      field.value = answer.problem.suggestion;
      field.focus();
      return problem(`That tag is taken. How about ${answer.problem.suggestion}?`);
    }
    if (answer.problem.kind === "SignedOut") return signIn();
    problem(answer.problem.message);
  };

  const leave = async (action: typeof api.signOut): Promise<void> => {
    const answer = await action();
    if (!answer.ok && answer.problem.kind !== "SignedOut") return problem(answer.problem.message);
    dialog.close();
    await store.become({ kind: "Guest" });
  };

  body.addEventListener("submit", (event) => {
    event.preventDefault();
    if (event.target instanceof HTMLFormElement) void save(event.target);
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) return dialog.close();
    const action = event.target instanceof Element ? event.target.closest<HTMLElement>("[data-do]")?.dataset.do : undefined;
    switch (action) {
      case "all-time":
      case "week":
        return void leaderboard(action);
      case "tag":
        return tag();
      case "close":
        return dialog.close();
      case "sign-in":
        return signIn();
      case "sign-out":
        return void leave(api.signOut);
      case "delete":
        return show(deleteForm());
      case "delete-now":
        return void leave(api.deleteProfile);
    }
  });
  // The browser gives focus back to the button that opened the dialog. In a game the next press
  // of Space should start the game, not open this again.
  dialog.addEventListener("close", () => {
    asked += 1;
    const deepest = (node: Element | null): Element | null =>
      node?.shadowRoot?.activeElement ? deepest(node.shadowRoot.activeElement) : node;
    const focused = deepest(document.activeElement);
    if (focused instanceof HTMLElement) focused.blur();
  });

  return { leaderboard: () => void leaderboard("all-time"), tag, open: () => dialog.open };
};
