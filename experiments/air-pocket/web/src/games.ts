// The shared leaderboard and sign-in of games.bjoroy.me (services/api). It is loaded at run time
// from the site itself, so this game has no build dependency on it. Anywhere else, or when the
// service is down, `connectGames` gives `undefined` and the game plays exactly as without it.

export type Games = {
  /** The compact board for the front page. Signing in and the full leaderboard open from it. */
  readonly board: (options?: { readonly rows?: number }) => HTMLElement;
  /** What became of the last run, for the "game over" screen. */
  readonly result: () => HTMLElement;
  readonly started: () => void;
  readonly finished: (score: number) => void;
  /** One of its screens covers the game: leave controllers alone. Keys and touches never get here. */
  readonly busy: () => boolean;
};

type Client = { readonly connect: (game: string) => Promise<Games | undefined> };

export const connectGames = async (game: string): Promise<Games | undefined> => {
  if (!location.pathname.startsWith(`/${game}/`)) return undefined;
  try {
    const url = new URL("/api/client.js", location.origin).href;
    const client = (await import(/* @vite-ignore */ url)) as Client;
    return await client.connect(game);
  } catch {
    return undefined;
  }
};
