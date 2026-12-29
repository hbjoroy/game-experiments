//! Which scores a leaderboard covers.

use serde::{Deserialize, Serialize};

pub const DAY_MS: i64 = 24 * 60 * 60 * 1000;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum Period {
    #[default]
    AllTime,
    /// The last seven days, rolling, so the board is never empty on a Monday morning.
    Week,
}

impl Period {
    /// The oldest moment that counts, in Unix milliseconds.
    #[must_use]
    pub const fn since(self, now_ms: i64) -> i64 {
        match self {
            Period::AllTime => 0,
            Period::Week => now_ms - 7 * DAY_MS,
        }
    }
}

/// How many rows a request gets: what it asked for, within reason.
#[must_use]
pub fn rows(asked: Option<u16>) -> i64 {
    i64::from(asked.unwrap_or(10).clamp(1, 100))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_week_is_seven_rolling_days() {
        assert_eq!(Period::Week.since(10 * DAY_MS), 3 * DAY_MS);
        assert_eq!(Period::AllTime.since(10 * DAY_MS), 0);
    }

    #[test]
    fn rows_stay_within_reason() {
        assert_eq!(
            [None, Some(0), Some(5), Some(9999)].map(rows),
            [10, 1, 5, 100]
        );
    }
}
