//! Runs, scores and leaderboards.

use axum::Json;
use axum::extract::{Path, Query, State};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use uuid::Uuid;

use api_core::board::{self, Period};
use api_core::game::{self, Format, Game};
use api_core::ticket::Ticket;

use crate::app::App;
use crate::error::ApiError;
use crate::session::Player;
use crate::store;

/// More than anybody can play, few enough to make flooding pointless.
const RUNS_PER_HOUR: i64 = 240;

fn game_named(slug: &str) -> Result<&'static Game, ApiError> {
    game::find(slug).ok_or(ApiError::NoSuchGame)
}

#[derive(Serialize)]
pub struct Entry {
    rank: i64,
    tag: String,
    score: i64,
    at: DateTime<Utc>,
    me: bool,
}

#[derive(Serialize)]
pub struct Leaderboard {
    game: &'static str,
    title: &'static str,
    format: Format,
    period: Period,
    /// Everybody on this board, not only those listed.
    players: i64,
    entries: Vec<Entry>,
    /// The visitor's own place, also when it is far down the list.
    me: Option<Entry>,
}

#[derive(Deserialize)]
pub struct Ask {
    #[serde(default)]
    period: Period,
    rows: Option<u16>,
}

fn entry(row: &store::Row, me: Option<Uuid>) -> Entry {
    Entry {
        rank: row.rank,
        tag: row.tag.clone(),
        score: row.score,
        at: row.achieved_at,
        me: me == Some(row.player_id),
    }
}

pub async fn leaderboard(
    State(app): State<App>,
    Path(slug): Path<String>,
    Query(ask): Query<Ask>,
    player: Option<Player>,
) -> Result<Json<Leaderboard>, ApiError> {
    let game = game_named(&slug)?;
    let me = player.map(|p| p.session.player_id);
    let limit = board::rows(ask.rows);
    let since = DateTime::from_timestamp_millis(ask.period.since(Utc::now().timestamp_millis()))
        .unwrap_or_default();
    let rows = store::board(&app.db, game.slug, since, limit, me).await?;
    Ok(Json(Leaderboard {
        game: game.slug,
        title: game.title,
        format: game.format,
        period: ask.period,
        players: rows.first().map_or(0, |row| row.players),
        me: rows
            .iter()
            .find(|row| me == Some(row.player_id))
            .map(|row| entry(row, me)),
        entries: rows
            .iter()
            .filter(|row| row.rank <= limit)
            .map(|row| entry(row, me))
            .collect(),
    }))
}

#[derive(Serialize)]
pub struct Started {
    ticket: String,
}

/// Open to guests: they can play first and sign in when there is a score worth posting.
pub async fn start(
    State(app): State<App>,
    Path(slug): Path<String>,
) -> Result<Json<Started>, ApiError> {
    let ticket = Ticket {
        run: Uuid::new_v4(),
        game: game_named(&slug)?.slug.to_owned(),
        started_ms: Utc::now().timestamp_millis(),
    };
    let ticket = ticket
        .seal(&app.secrets.tickets)
        .map_err(|e| ApiError::Internal(e.into()))?;
    Ok(Json(Started { ticket }))
}

#[derive(Deserialize)]
pub struct Finished {
    ticket: String,
    score: i64,
}

/// What a posted run did for the player.
#[derive(Serialize)]
#[serde(tag = "kind")]
pub enum Posted {
    /// Saved, but on no board until the player has chosen a gamer tag.
    Unnamed,
    /// The player's best ever.
    Best { rank: i64, players: i64 },
    /// Counted, but `best` still stands.
    Counted { rank: i64, players: i64, best: i64 },
}

pub async fn finish(
    State(app): State<App>,
    Path(slug): Path<String>,
    player: Player,
    Json(body): Json<Finished>,
) -> Result<Json<Posted>, ApiError> {
    let game = game_named(&slug)?;
    let ticket = Ticket::open(&body.ticket, &app.secrets.tickets)
        .map_err(|e| ApiError::Refused(e.to_string()))?;
    game::judge(game, &ticket, body.score, Utc::now().timestamp_millis())
        .map_err(|e| ApiError::Refused(e.to_string()))?;
    let me = player.session.player_id;
    if store::runs_in_the_last_hour(&app.db, me).await? >= RUNS_PER_HOUR {
        return Err(ApiError::TooMany);
    }
    store::add_score(&app.db, ticket.run, me, game.slug, body.score).await?;
    let own = store::board(&app.db, game.slug, DateTime::UNIX_EPOCH, 0, Some(me)).await?;
    Ok(Json(own.first().map_or(Posted::Unnamed, |row| {
        let (rank, players) = (row.rank, row.players);
        if row.run_id == ticket.run {
            Posted::Best { rank, players }
        } else {
            Posted::Counted {
                rank,
                players,
                best: row.score,
            }
        }
    })))
}
