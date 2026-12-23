// What the client knows about one game: who is playing, the top of the board, and the last run.

import { api, type Leaderboard, type Me, type Posted } from "./api";

export type Run =
  | { readonly kind: "None" }
  | { readonly kind: "Posting"; readonly score: number }
  | { readonly kind: "Posted"; readonly score: number; readonly outcome: Posted }
  /** Kept on this device until the player signs in. */
  | { readonly kind: "Waiting"; readonly score: number }
  | { readonly kind: "Unsent"; readonly score: number; readonly message: string }
  | { readonly kind: "Refused"; readonly message: string };

export type State = {
  readonly me: Me;
  readonly board: Leaderboard;
  readonly run: Run;
  /** One line of news on the front page, such as a sign-in that was cancelled. */
  readonly notice: string;
};

type Pending = { readonly ticket: string; readonly score: number };

const TOP = 5;
const REFRESH_MS = 30_000;

export type Store = {
  readonly game: string;
  readonly get: () => State | undefined;
  readonly subscribe: (listener: () => void) => void;
  /** Resolves to whether there is a leaderboard at all. */
  readonly load: () => Promise<boolean>;
  readonly refresh: () => Promise<void>;
  readonly started: () => void;
  readonly finished: (score: number) => Promise<void>;
  /** Send the run that waits on this device, if any. */
  readonly send: () => Promise<void>;
  readonly become: (me: Me) => Promise<void>;
  readonly notify: (notice: string) => void;
};

export const createStore = (game: string): Store => {
  const key = `games.unsent.${game}`;
  const listeners = new Set<() => void>();
  let state: State | undefined;
  let loadedAt = 0;
  let ticket: Promise<string | undefined> = Promise.resolve(undefined);

  const set = (patch: Partial<State>): void => {
    if (!state) return;
    state = { ...state, ...patch };
    listeners.forEach((listener) => listener());
  };

  const pending = {
    get: (): Pending | undefined => {
      try {
        const value = JSON.parse(localStorage.getItem(key) ?? "null") as Partial<Pending> | null;
        return typeof value?.ticket === "string" && typeof value.score === "number"
          ? { ticket: value.ticket, score: value.score }
          : undefined;
      } catch {
        return undefined;
      }
    },
    set: (value: Pending | undefined): void => {
      try {
        if (value) localStorage.setItem(key, JSON.stringify(value));
        else localStorage.removeItem(key);
      } catch {
        // Private browsing without storage: the run is simply not kept.
      }
    },
  };

  const refresh = async (): Promise<void> => {
    const board = await api.board(game, "all-time", TOP);
    if (!board.ok) return;
    loadedAt = Date.now();
    set({ board: board.value });
  };

  const post = async ({ ticket: sealed, score }: Pending): Promise<void> => {
    set({ run: { kind: "Posting", score } });
    const answer = await api.post(game, sealed, score);
    if (answer.ok) {
      pending.set(undefined);
      set({ run: { kind: "Posted", score, outcome: answer.value } });
      return refresh();
    }
    const { problem } = answer;
    switch (problem.kind) {
      case "SignedOut":
        return set({ me: { kind: "Guest" }, run: { kind: "Waiting", score } });
      case "Offline":
      case "TooMany":
        return set({ run: { kind: "Unsent", score, message: problem.message } });
      default:
        pending.set(undefined);
        return set({ run: { kind: "Refused", message: problem.message } });
    }
  };

  const send = async (): Promise<void> => {
    const waiting = pending.get();
    if (!waiting || !state) return;
    if (state.me.kind === "Guest") set({ run: { kind: "Waiting", score: waiting.score } });
    else await post(waiting);
  };

  const requestTicket = async (): Promise<string | undefined> => {
    const first = await api.start(game);
    if (first.ok) return first.value.ticket;
    await new Promise((done) => setTimeout(done, 5_000));
    const second = await api.start(game);
    return second.ok ? second.value.ticket : undefined;
  };

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && state && Date.now() - loadedAt > REFRESH_MS) void refresh();
  });

  return {
    game,
    get: () => state,
    subscribe: (listener) => void listeners.add(listener),
    refresh,
    load: async () => {
      const [me, board] = await Promise.all([api.me(), api.board(game, "all-time", TOP)]);
      if (!board.ok) return false;
      loadedAt = Date.now();
      state = {
        me: me.ok ? me.value : { kind: "Guest" },
        board: board.value,
        run: { kind: "None" },
        notice: "",
      };
      listeners.forEach((listener) => listener());
      void send();
      return true;
    },
    started: () => {
      ticket = requestTicket();
      set({ run: { kind: "None" }, notice: "" });
    },
    finished: async (score) => {
      if (!state || score <= 0) return;
      set({ run: { kind: "Posting", score } });
      const sealed = await ticket;
      if (sealed === undefined) {
        return set({ run: { kind: "Refused", message: "This run started offline, so it can't be ranked." } });
      }
      // A guest's best run is the one worth keeping. A signed-in player's is on its way at once.
      const kept = pending.get();
      if (state.me.kind !== "Guest" || !kept || score > kept.score) pending.set({ ticket: sealed, score });
      await send();
    },
    send,
    become: async (me) => {
      set({ me, notice: "" });
      await Promise.all([refresh(), send()]);
      // A run posted before the player had a tag is on the board now: show where.
      const own = state?.board.me;
      if (state?.run.kind === "Posted" && state.run.outcome.kind === "Unnamed" && own) {
        const outcome: Posted = { kind: "Best", rank: own.rank, players: state.board.players };
        set({ run: { ...state.run, outcome } });
      }
    },
    notify: (notice) => set({ notice }),
  };
};
