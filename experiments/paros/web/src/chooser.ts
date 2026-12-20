// "Who are you?" on the title card: a row of portraits, one per player choice. Picking one is kept
// for the next visit (player.ts) and changes the character before the game starts.

import { PLAYER_CHOICES, type PlayerChoice } from "./player";

const PORTRAITS: Readonly<Record<string, string>> = Object.fromEntries(
  Object.entries(
    import.meta.glob<string>("../../assets/export/models/people/player-*.webp", { query: "?url", import: "default", eager: true }),
  ).map(([path, url]) => [path.slice(path.lastIndexOf("/") + 1, -".webp".length), url]),
);

const STYLE = `
  .who { margin-top: 26px; display: flex; gap: 14px; pointer-events: auto; position: relative; z-index: 30; }
  .who button { width: 84px; height: 84px; padding: 0; border-radius: 50%; overflow: hidden; cursor: pointer;
                border: 3px solid rgba(255,255,255,0.45); background: #a9c3d6 center / cover; opacity: 0.8;
                transition: transform 0.15s, opacity 0.15s, border-color 0.15s; }
  .who button:hover { opacity: 1; }
  .who button.on { border-color: #fff; opacity: 1; transform: scale(1.12); box-shadow: 0 4px 18px rgba(0,0,0,0.35); }
  body.touch .who { margin-top: 14px; }
  body.touch .who button { width: 64px; height: 64px; }
`;

/** Adds the row to the title card. `choose` is called with each new choice. */
export const mountChooser = (title: Element, current: PlayerChoice, choose: (choice: PlayerChoice) => void): void => {
  const style = document.createElement("style");
  style.textContent = STYLE;
  document.head.appendChild(style);

  const row = document.createElement("div");
  row.className = "who";
  row.setAttribute("role", "radiogroup");
  row.setAttribute("aria-label", "Who are you?");
  const buttons = PLAYER_CHOICES.map((choice) => {
    const button = document.createElement("button");
    button.type = "button";
    button.title = choice.label;
    button.setAttribute("role", "radio");
    button.setAttribute("aria-label", choice.label);
    const portrait = PORTRAITS[choice.id];
    if (portrait) button.style.backgroundImage = `url("${portrait}")`;
    row.appendChild(button);
    return { choice, button };
  });
  const mark = (id: string): void =>
    buttons.forEach(({ choice, button }) => {
      button.classList.toggle("on", choice.id === id);
      button.setAttribute("aria-checked", String(choice.id === id));
    });
  buttons.forEach(({ choice, button }) => {
    // Picking is not starting: keep the click and the touch from reaching the game underneath.
    button.addEventListener("pointerdown", (e) => e.stopPropagation());
    button.addEventListener("click", (e) => {
      e.stopPropagation();
      mark(choice.id);
      choose(choice);
      button.blur(); // so Enter starts the game instead of pressing the portrait again
    });
  });
  mark(current.id);
  // Above the start line's hint, below it on the page.
  const start = title.querySelector(".start");
  if (start) start.after(row);
  else title.appendChild(row);
};
