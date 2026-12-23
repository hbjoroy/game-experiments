// Fonts and colours come from the game: text is inherited, the rest are custom properties the
// game's own stylesheet can set (--games-accent, --games-panel, --games-line, --games-flow).

const shared = `
  :host { --accent: var(--games-accent, #ffd23f); --panel: var(--games-panel, #10141c); --line: var(--games-line, #ffffff2e); }
  * { box-sizing: border-box; }
  h2, h3, p, ol { margin: 0; padding: 0; }
  ol { list-style: none; }
  li { display: flex; align-items: baseline; gap: .6em; min-width: 0; }
  li b { color: var(--accent); font-variant-numeric: tabular-nums; }
  li span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  li em { font-style: normal; font-variant-numeric: tabular-nums; white-space: nowrap; }
  button { font: inherit; letter-spacing: inherit; text-transform: inherit; color: inherit; background: none; border: 0; padding: 0; cursor: pointer; touch-action: manipulation; }
  button:focus-visible, input:focus-visible, .list:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
  .link { text-decoration: underline; text-underline-offset: .25em; text-decoration-color: var(--line); text-align: left; }
  .link:hover { color: var(--accent); text-decoration-color: currentColor; }
  .action { background: var(--accent); color: #14120c; font-weight: 700; padding: .65em 1.1em; border-radius: 4px; }
  .action:hover { filter: brightness(1.12); }
  .danger { color: #ff8d8d; } .action.danger { background: #d93a3a; color: #fff; }
`;

export const boardStyle = `${shared}
  :host { display: block; font-size: 14px; line-height: 1.5; }
  :host([hidden]) { display: none; }
  h3 { font: inherit; font-weight: 700; color: var(--accent); margin-bottom: .35em; }
  ol { display: flex; flex-direction: var(--games-flow, column); gap: .2em 1.8em; }
  li span { flex: 0 1 auto; max-width: 12em; }
  li em { margin-left: var(--games-push, auto); }
  li.me span { text-decoration: underline; text-decoration-color: var(--accent); text-underline-offset: .25em; }
  footer { display: flex; flex-wrap: wrap; gap: .3em 1.4em; margin-top: .6em; }
  footer button { min-height: 24px; max-width: 100%; }
  .tag { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .news { margin-top: .4em; }
`;

export const resultStyle = `${shared}
  :host { display: block; min-height: var(--games-result-height, 0); }
  div { display: flex; flex-wrap: wrap; align-items: center; justify-content: var(--games-align, center); gap: .4em 1.2em; }
  strong { color: var(--accent); }
`;

export const dialogStyle = `${shared}
  :host { display: contents; }
  dialog { width: min(30rem, calc(100vw - 24px)); max-height: min(44rem, calc(100dvh - 24px)); padding: 0; border: 1px solid var(--line); border-radius: 8px;
           background: var(--panel); color: var(--games-ink, #f2f5f7); font-size: 16px; line-height: 1.5; text-align: left; overflow: hidden; touch-action: manipulation; }
  dialog[open] { display: flex; flex-direction: column; }
  dialog::backdrop { background: #000000b0; }
  .body { display: flex; flex-direction: column; min-height: 0; padding: 20px 22px; gap: 14px; overflow: auto; }
  form { display: flex; flex-direction: column; gap: 14px; }
  header { display: flex; justify-content: space-between; align-items: center; gap: 1em; }
  h2 { font: inherit; font-weight: 700; font-size: 1.35em; line-height: 1.2; }
  .close { font-size: 28px; line-height: 1; width: 44px; height: 44px; margin: -8px -12px -8px 0; }
  nav { display: flex; gap: 20px; border-bottom: 1px solid var(--line); }
  nav button { padding: .4em 0; border-bottom: 3px solid transparent; margin-bottom: -1px; }
  nav button[aria-selected=true] { border-color: var(--accent); }
  .list { overflow: auto; overscroll-behavior: contain; touch-action: pan-y; min-height: 9rem; flex: 1 1 auto; }
  .list li { padding: .42em .6em; border-radius: 4px; }
  .list li b { min-width: 2.2em; } .list li span { flex: 1; }
  .list li.me { background: color-mix(in srgb, var(--accent) 20%, var(--panel)); position: sticky; bottom: 0; top: 0; }
  .empty { padding: 2.5em 0; text-align: center; }
  footer { display: flex; flex-wrap: wrap; align-items: center; gap: .6em 1.4em; }
  footer .link { min-height: 32px; } footer .danger { margin-left: auto; } footer .action.danger { margin-left: 0; }
  label { display: grid; gap: .35em; }
  input { font: inherit; font-size: 18px; color: inherit; background: #ffffff14; border: 1px solid var(--games-field, #ffffff70); border-radius: 4px; padding: .55em .7em; width: 100%; user-select: text; -webkit-user-select: text; }
  .problem { color: #ff9f9f; } .problem:empty { display: none; }
  @media (max-height: 460px) { .body { padding: 12px 18px; gap: 8px; } .list { min-height: 5rem; } }
`;
