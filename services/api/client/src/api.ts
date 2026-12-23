// The HTTP API as types, and one typed fetch. Mirrors crates/server.

export type Period = "all-time" | "week";
export type Format = "Points" | "StarsAndCents";

export type Me =
  | { readonly kind: "Guest" }
  | { readonly kind: "New"; readonly suggestion: string }
  | { readonly kind: "Player"; readonly tag: string; readonly since: string };

export type Entry = {
  readonly rank: number;
  readonly tag: string;
  readonly score: number;
  readonly at: string;
  readonly me: boolean;
};

export type Leaderboard = {
  readonly title: string;
  readonly format: Format;
  readonly period: Period;
  readonly players: number;
  readonly entries: readonly Entry[];
  readonly me: Entry | null;
};

export type Posted =
  | { readonly kind: "Unnamed" }
  | { readonly kind: "Best"; readonly rank: number; readonly players: number }
  | { readonly kind: "Counted"; readonly rank: number; readonly players: number; readonly best: number };

/** `Offline` covers no network and a server that is down. The rest is the server saying no. */
export type Problem =
  | { readonly kind: "Offline"; readonly message: string }
  | { readonly kind: "SignedOut" | "BadTag" | "Refused" | "TooMany" | "Other"; readonly message: string }
  | { readonly kind: "TagTaken"; readonly message: string; readonly suggestion: string };

export type Answer<T> = { readonly ok: true; readonly value: T } | { readonly ok: false; readonly problem: Problem };

const base = "/api/v1";
const offline: Problem = { kind: "Offline", message: "The leaderboard can't be reached right now." };

const problemOf = (body: unknown): Problem => {
  const { kind, message, suggestion } = (body ?? {}) as Partial<Record<"kind" | "message" | "suggestion", string>>;
  const text = message ?? "Something went wrong.";
  switch (kind) {
    case "SignedOut":
    case "BadTag":
    case "Refused":
    case "TooMany":
      return { kind, message: text };
    case "TagTaken":
      return { kind, message: text, suggestion: suggestion ?? "" };
    default:
      return { kind: "Other", message: text };
  }
};

const call = async <T>(method: string, path: string, body?: unknown): Promise<Answer<T>> => {
  try {
    const response = await fetch(base + path, {
      method,
      signal: AbortSignal.timeout(15_000),
      ...(body === undefined
        ? {}
        : { headers: { "content-type": "application/json" }, body: JSON.stringify(body) }),
    });
    if (response.status >= 500) return { ok: false, problem: offline };
    if (response.status === 204) return { ok: true, value: undefined as T };
    const json: unknown = await response.json();
    return response.ok ? { ok: true, value: json as T } : { ok: false, problem: problemOf(json) };
  } catch {
    return { ok: false, problem: offline };
  }
};

export const api = {
  me: () => call<Me>("GET", "/me"),
  rename: (tag: string) => call<Me>("PUT", "/me", { tag }),
  deleteProfile: () => call<void>("DELETE", "/me"),
  signOut: () => call<void>("POST", "/auth/logout"),
  board: (game: string, period: Period, rows: number) =>
    call<Leaderboard>("GET", `/games/${game}/leaderboard?period=${period}&rows=${rows}`),
  start: (game: string) => call<{ readonly ticket: string }>("POST", `/games/${game}/runs`),
  post: (game: string, ticket: string, score: number) =>
    call<Posted>("POST", `/games/${game}/scores`, { ticket, score }),
};

/** Leaves the page. The server brings the player back to exactly here. */
export const signIn = (): void => {
  location.href = `${base}/auth/login?return=${encodeURIComponent(location.pathname + location.search)}`;
};
