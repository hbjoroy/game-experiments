// Who the player is: one of the modelled characters built as player-* (assets/source/people.json).
// The choice is kept in the browser; `?as=<id>` overrides it for one visit.

import type { Look } from "./types";

export type PlayerChoice = {
  /** The model's id (assets/export/models/people/<id>.glb). */
  readonly id: string;
  readonly label: string;
  /** Height, and the stand-in figure's colours until the model has loaded. */
  readonly look: Look;
};

export const PLAYER_CHOICES: readonly PlayerChoice[] = [
  { id: "player-a", label: "Polo and shorts", look: { skin: "#e2bfa3", hair: "#6b4a2f", top: "#f1ece0", bottom: "#3a4a63", build: "Lean", height: 1.8 } },
  { id: "player-b", label: "Camisole and skirt", look: { skin: "#e6c4a8", hair: "#8a6a45", top: "#f4f1ea", bottom: "#3f6f8f", build: "Slight", height: 1.68 } },
  { id: "player-c", label: "T-shirt and cargo", look: { skin: "#dcb696", hair: "#2a2019", top: "#c7553d", bottom: "#b9aa8c", build: "Lean", height: 1.78 } },
  { id: "player-d", label: "Summer dress", look: { skin: "#e3c0a2", hair: "#2b1d14", top: "#e2a53a", bottom: "#e2a53a", build: "Slight", height: 1.7 } },
];

const KEY = "paros.player";

const byId = (id: string | null): PlayerChoice | undefined => PLAYER_CHOICES.find((c) => c.id === id);

const stored = (): string | null => {
  try {
    return window.localStorage.getItem(KEY);
  } catch {
    return null; // storage can be blocked: the default is used
  }
};

export const chosenPlayer = (params: URLSearchParams): PlayerChoice => {
  const fallback = PLAYER_CHOICES[0];
  if (!fallback) throw new Error("no player choices");
  return byId(params.get("as")) ?? byId(stored()) ?? fallback;
};

export const choosePlayer = (id: string): void => {
  try {
    window.localStorage.setItem(KEY, id);
  } catch {
    // not kept: the choice lasts for this visit only
  }
};
