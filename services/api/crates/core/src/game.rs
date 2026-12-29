//! The catalogue: every game with a leaderboard, how its scores read and what is believable.
//! Adding a game is one entry here.

use serde::Serialize;

use crate::ticket::Ticket;

/// How a client writes a score.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum Format {
    /// Plain points: `12 300`.
    Points,
    /// `stars × 10 000 + euro cents left`: more stars first, then the thriftier day.
    StarsAndCents,
}

/// The fastest an honest run can score. A quick sanity check, not proof: see the README.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Limits {
    pub highest: i64,
    /// Points a run may have from its very first second.
    pub head_start: i64,
    pub per_second: i64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Game {
    /// Also the path of the game on the site.
    pub slug: &'static str,
    pub title: &'static str,
    pub format: Format,
    pub limits: Limits,
}

pub const GAMES: &[Game] = &[
    Game {
        slug: "air-pocket",
        title: "Air Pocket",
        format: Format::Points,
        // A cavern is worth about 5 000 (its air counts for most) and takes 15 seconds or more.
        // Laps go on for ever, so only the pace is limited in practice.
        limits: Limits {
            highest: 10_000_000,
            head_start: 500,
            per_second: 400,
        },
    },
    Game {
        slug: "arcweld",
        title: "Arcweld",
        format: Format::Points,
        // Five decks of at most 925 cells at 10 points, plus sparks and gold cells.
        limits: Limits {
            highest: 150_000,
            head_start: 5_000,
            per_second: 1_000,
        },
    },
    Game {
        slug: "paros",
        title: "Paros",
        format: Format::StarsAndCents,
        // Five stars with all 40 euros left. Nobody walks that day in under half a minute.
        limits: Limits {
            highest: 54_000,
            head_start: 0,
            per_second: 1_800,
        },
    },
];

/// A ticket is good for a day, so a guest has time to sign in and a phone to come back online.
pub const TICKET_LIFETIME_MS: i64 = 24 * 60 * 60 * 1000;

#[derive(Debug, Clone, Copy, PartialEq, Eq, thiserror::Error)]
pub enum Refusal {
    #[error("the run ticket belongs to another game")]
    OtherGame,
    #[error("the run ticket has expired")]
    Expired,
    #[error("no run can score that")]
    Unbelievable,
}

#[must_use]
pub fn find(slug: &str) -> Option<&'static Game> {
    GAMES.iter().find(|game| game.slug == slug)
}

/// Whether `score` could come from the run on the ticket.
pub fn judge(game: &Game, ticket: &Ticket, score: i64, now_ms: i64) -> Result<(), Refusal> {
    let elapsed = now_ms - ticket.started_ms;
    let Limits {
        highest,
        head_start,
        per_second,
    } = game.limits;
    match () {
        () if ticket.game != game.slug => Err(Refusal::OtherGame),
        () if !(0..=TICKET_LIFETIME_MS).contains(&elapsed) => Err(Refusal::Expired),
        () if !(1..=highest).contains(&score) => Err(Refusal::Unbelievable),
        () if score > head_start + per_second * elapsed / 1000 => Err(Refusal::Unbelievable),
        () => Ok(()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use uuid::Uuid;

    const START: i64 = 1_766_000_000_000;

    fn after(slug: &str, seconds: i64, score: i64) -> Result<(), Refusal> {
        let ticket = Ticket {
            run: Uuid::nil(),
            game: "arcweld".into(),
            started_ms: START,
        };
        judge(find(slug).unwrap(), &ticket, score, START + seconds * 1000)
    }

    #[test]
    fn slugs_are_unique_and_fit_a_ticket() {
        for (i, game) in GAMES.iter().enumerate() {
            assert!(!game.slug.contains('.'));
            assert!(GAMES.iter().skip(i + 1).all(|g| g.slug != game.slug));
        }
        assert_eq!(find("pong"), None);
    }

    #[test]
    fn a_plausible_run_counts() {
        assert_eq!(after("arcweld", 60, 12_300), Ok(()));
        assert_eq!(after("arcweld", 3, 4_000), Ok(()));
    }

    #[test]
    fn an_implausible_one_does_not() {
        assert_eq!(after("arcweld", 3, 90_000), Err(Refusal::Unbelievable));
        assert_eq!(after("arcweld", 9_000, 150_001), Err(Refusal::Unbelievable));
        assert_eq!(after("arcweld", 60, 0), Err(Refusal::Unbelievable));
        assert_eq!(after("arcweld", 60, -5), Err(Refusal::Unbelievable));
    }

    #[test]
    fn tickets_expire_and_stay_with_their_game() {
        assert_eq!(after("arcweld", 86_401, 100), Err(Refusal::Expired));
        assert_eq!(after("arcweld", -1, 100), Err(Refusal::Expired));
        assert_eq!(after("paros", 60, 100), Err(Refusal::OtherGame));
    }
}
