// Pure: state in, HTML out. Everything a person typed goes through `escape`.

import type { Entry, Format, Leaderboard, Me, Period } from "./api";
import type { Run, State } from "./state";

export const escape = (text: string): string =>
  text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

const spaced = (n: number): string => String(n).replace(/\B(?=(\d{3})+$)/g, "\u00a0");

export const scoreText = (score: number, format: Format): string => {
  switch (format) {
    case "Points":
      return spaced(score);
    case "StarsAndCents": {
      const stars = Math.floor(score / 10_000);
      return `${"★".repeat(stars)}${"☆".repeat(Math.max(0, 5 - stars))} €${((score % 10_000) / 100).toFixed(2)}`;
    }
  }
};

const row = (entry: Entry, format: Format): string =>
  `<li class="${entry.me ? "me" : ""}" value="${entry.rank}"><b>${entry.rank}</b><span>${escape(entry.tag)}</span><em>${scoreText(entry.score, format)}</em></li>`;

/** The listed rows, and the player's own if it is further down. */
const rows = (board: Leaderboard, limit: number): string => {
  const top = board.entries.slice(0, limit);
  const own = board.me && !top.some((entry) => entry.me) ? row(board.me, board.format) : "";
  return top.map((entry) => row(entry, board.format)).join("") + own;
};

const button = (action: string, label: string, kind = "link"): string =>
  `<button type="button" class="${kind}" data-do="${action}">${escape(label)}</button>`;

export const SIGN_IN = "Sign in with bjoroy.me ID";

const place = (rank: number, players: number): string =>
  rank === 1 ? "You lead the board" : `#${spaced(rank)} of ${spaced(players)}`;

const runNews = (run: Run, format: Format): string => {
  switch (run.kind) {
    case "Unsent":
      return "Your last run is not posted yet.";
    case "Posted":
      return run.outcome.kind === "Unnamed"
        ? ""
        : `Your ${scoreText(run.score, format)} is posted. ${place(run.outcome.rank, run.outcome.players)}.`;
    default:
      return "";
  }
};

/** The board on a game's front page. */
export const frontPage = ({ me, board, run, notice }: State, limit: number): string => {
  const list = board.entries.length > 0 ? `<ol>${rows(board, limit)}</ol>` : `<p>No scores yet. Set the first one.</p>`;
  const account = (() => {
    switch (me.kind) {
      case "Guest":
        return button("sign-in", run.kind === "Waiting" ? `Sign in to post ${scoreText(run.score, board.format)}` : "Sign in");
      case "New":
        return button("tag", "Choose your gamer tag");
      case "Player":
        return button("tag", `Playing as ${me.tag}`, "link tag");
    }
  })();
  const news = notice || runNews(run, board.format);
  return `<h3>Leaderboard</h3>${list}<footer>${button("open", "Full leaderboard")}${account}</footer>${news ? `<p class="news" role="status">${escape(news)}</p>` : ""}`;
};

/** What became of the run, for a game's own "game over" screen. */
export const result = (run: Run, format: Format): string => {
  switch (run.kind) {
    case "None":
      return "";
    case "Posting":
      return `<p>Posting your score…</p>`;
    case "Waiting":
      return button("sign-in", `Sign in to post ${scoreText(run.score, format)}`, "action");
    case "Unsent":
      return `<p>${escape(run.message)}</p>${button("send", "Try again")}`;
    case "Refused":
      return `<p>${escape(run.message)}</p>`;
    case "Posted":
      switch (run.outcome.kind) {
        case "Unnamed":
          return button("tag", "Choose a gamer tag to join the board", "action");
        case "Best":
          return `<p><strong>New personal best</strong> ${place(run.outcome.rank, run.outcome.players)}</p>${button("open", "Full leaderboard")}`;
        case "Counted":
          return `<p>Your best is still ${scoreText(run.outcome.best, format)}. ${place(run.outcome.rank, run.outcome.players)}</p>${button("open", "Full leaderboard")}`;
      }
  }
};

/** What decides the order, where it is not simply the highest number. */
const rule = (format: Format): string => {
  switch (format) {
    case "Points":
      return "";
    case "StarsAndCents":
      return `<p>Most stars first, then the most money left.</p>`;
  }
};

export type Listing = { readonly kind: "Loading" } | { readonly kind: "Failed" } | { readonly kind: "Ready"; readonly board: Leaderboard };

const tab = (period: Period, label: string, current: Period): string =>
  `<button type="button" role="tab" data-do="${period}" aria-selected="${period === current}">${label}</button>`;

/** The full leaderboard screen. */
export const fullBoard = (title: string, period: Period, listing: Listing, me: Me): string => {
  const list = (() => {
    switch (listing.kind) {
      case "Loading":
        return `<p class="empty">Loading…</p>`;
      case "Failed":
        return `<p class="empty">The leaderboard can't be reached right now.</p>`;
      case "Ready":
        return listing.board.entries.length > 0
          ? `${rule(listing.board.format)}<ol>${rows(listing.board, listing.board.entries.length)}</ol>`
          : `<p class="empty">${period === "week" ? "Nobody has played this week yet." : "No scores yet. Set the first one."}</p>`;
    }
  })();
  const account = (() => {
    switch (me.kind) {
      case "Guest":
        return button("sign-in", SIGN_IN, "action");
      case "New":
        return button("tag", "Choose your gamer tag", "action");
      case "Player":
        return `<span>Playing as <b>${escape(me.tag)}</b></span>${button("tag", "Edit profile")}${button("sign-out", "Sign out")}`;
    }
  })();
  return `<header><h2>${escape(title)}</h2><button type="button" class="close" data-do="close" aria-label="Close">×</button></header>
<nav role="tablist">${tab("all-time", "All time", period)}${tab("week", "Last 7 days", period)}</nav>
<div class="list" tabindex="0" role="tabpanel">${list}</div><footer>${account}</footer>`;
};

/** Choosing a tag for the first time, or changing it. */
export const tagForm = (me: Me): string => {
  const first = me.kind !== "Player";
  const value = me.kind === "New" ? me.suggestion : me.kind === "Player" ? me.tag : "";
  return `<form><h2>${first ? "Choose your gamer tag" : "Your profile"}</h2>
<p>${first ? "This is the name other players see on every leaderboard." : "Other players see this name on every leaderboard."}</p>
<label>Gamer tag<input name="tag" value="${escape(value)}" minlength="3" maxlength="20" required autocomplete="nickname" autocapitalize="words" spellcheck="false" enterkeyhint="done"></label>
<p class="problem" role="alert"></p>
<footer><button type="submit" class="action">${first ? "Use this tag" : "Save"}</button>${button("close", first ? "Later" : "Cancel")}${first ? "" : button("delete", "Delete profile", "link danger")}</footer></form>`;
};

export const deleteForm = (): string => `<h2>Delete your profile?</h2>
<p>This removes your gamer tag and all your scores in every game. It can't be undone. Your bjoroy.me ID stays as it is.</p>
<p class="problem" role="alert"></p>
<footer>${button("delete-now", "Delete everything", "action danger")}${button("tag", "Keep it")}</footer>`;
