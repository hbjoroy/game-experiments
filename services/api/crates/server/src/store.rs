//! Every SQL statement. Times cross this boundary as `DateTime<Utc>`.

use api_core::tag::GamerTag;
use chrono::{DateTime, Utc};
use sqlx::{FromRow, PgPool};
use uuid::Uuid;

/// Where a player stands: the best run counts, and the earlier of two equal scores wins.
const RANKED: &str = "
    with best as (
        select distinct on (s.player_id) s.player_id, s.run_id, s.score, s.achieved_at, p.tag
        from scores s join players p on p.id = s.player_id
        where s.game = $1 and s.achieved_at >= $2 and p.tag is not null
        order by s.player_id, s.score desc, s.achieved_at
    ), ranked as (
        select row_number() over (order by score desc, achieved_at, run_id) as rank,
               count(*) over () as players, *
        from best
    )
    select rank, players, player_id, run_id, tag, score, achieved_at from ranked
    where rank <= $3 or player_id = $4
    order by rank";

#[derive(Debug, Clone, FromRow)]
pub struct Row {
    pub rank: i64,
    pub players: i64,
    pub player_id: Uuid,
    pub run_id: Uuid,
    pub tag: String,
    pub score: i64,
    pub achieved_at: DateTime<Utc>,
}

#[derive(Debug, Clone, FromRow)]
pub struct Session {
    pub player_id: Uuid,
    pub tag: Option<String>,
    pub suggested_tag: String,
    pub player_since: DateTime<Utc>,
    pub refresh_token: Option<Vec<u8>>,
    pub checked_at: DateTime<Utc>,
}

/// The first `rows` of a board, plus the row of `me` wherever it is.
pub async fn board(
    db: &PgPool,
    game: &str,
    since: DateTime<Utc>,
    rows: i64,
    me: Option<Uuid>,
) -> sqlx::Result<Vec<Row>> {
    sqlx::query_as(RANKED)
        .bind(game)
        .bind(since)
        .bind(rows)
        .bind(me)
        .fetch_all(db)
        .await
}

pub async fn sign_in(
    db: &PgPool,
    issuer: &str,
    subject: &str,
    suggested: &GamerTag,
) -> sqlx::Result<Uuid> {
    sqlx::query_scalar(
        "insert into players (id, issuer, subject, suggested_tag) values ($1, $2, $3, $4)
         on conflict (issuer, subject) do update set suggested_tag = excluded.suggested_tag
         returning id",
    )
    .bind(Uuid::new_v4())
    .bind(issuer)
    .bind(subject)
    .bind(suggested.as_str())
    .fetch_one(db)
    .await
}

pub async fn open_session(
    db: &PgPool,
    id: &[u8],
    player: Uuid,
    refresh_token: Option<&[u8]>,
    expires: DateTime<Utc>,
) -> sqlx::Result<()> {
    sqlx::query("delete from sessions where expires_at < now()")
        .execute(db)
        .await?;
    sqlx::query(
        "insert into sessions (id, player_id, refresh_token, expires_at) values ($1, $2, $3, $4)",
    )
    .bind(id)
    .bind(player)
    .bind(refresh_token)
    .bind(expires)
    .execute(db)
    .await
    .map(drop)
}

pub async fn session(db: &PgPool, id: &[u8]) -> sqlx::Result<Option<Session>> {
    sqlx::query_as(
        "select s.player_id, p.tag, p.suggested_tag, p.created_at as player_since,
                s.refresh_token, s.checked_at
         from sessions s join players p on p.id = s.player_id
         where s.id = $1 and s.expires_at > now()",
    )
    .bind(id)
    .fetch_optional(db)
    .await
}

/// Take the job of re-checking a session. Of several tabs asking at once, exactly one gets
/// `true`, because a refresh token works only once.
pub async fn claim_check(
    db: &PgPool,
    id: &[u8],
    seen: DateTime<Utc>,
    expires: DateTime<Utc>,
) -> sqlx::Result<bool> {
    sqlx::query(
        "update sessions set checked_at = now(), expires_at = $3 where id = $1 and checked_at = $2",
    )
    .bind(id)
    .bind(seen)
    .bind(expires)
    .execute(db)
    .await
    .map(|done| done.rows_affected() == 1)
}

pub async fn replace_token(db: &PgPool, id: &[u8], refresh_token: &[u8]) -> sqlx::Result<()> {
    sqlx::query("update sessions set refresh_token = $2 where id = $1")
        .bind(id)
        .bind(refresh_token)
        .execute(db)
        .await
        .map(drop)
}

pub async fn close_session(db: &PgPool, id: &[u8]) -> sqlx::Result<()> {
    sqlx::query("delete from sessions where id = $1")
        .bind(id)
        .execute(db)
        .await
        .map(drop)
}

/// `false` when somebody else has the tag.
pub async fn set_tag(db: &PgPool, player: Uuid, tag: &GamerTag) -> sqlx::Result<bool> {
    sqlx::query("update players set tag = $2, tag_key = $3 where id = $1")
        .bind(player)
        .bind(tag.as_str())
        .bind(tag.key())
        .execute(db)
        .await
        .map(|_| true)
        .or_else(|error| match error.as_database_error() {
            Some(db_error) if db_error.is_unique_violation() => Ok(false),
            _ => Err(error),
        })
}

/// `tag` itself if it is free (or already this player's), else the first free numbered version.
pub async fn free_tag(db: &PgPool, player: Uuid, tag: GamerTag) -> sqlx::Result<GamerTag> {
    let options = std::iter::once(tag.clone())
        .chain((2..=50).map(|n| tag.numbered(n)))
        .collect::<Vec<_>>();
    let keys = options.iter().map(GamerTag::key).collect::<Vec<_>>();
    let taken = sqlx::query_scalar::<_, String>(
        "select tag_key from players where tag_key = any($1) and id <> $2",
    )
    .bind(&keys)
    .bind(player)
    .fetch_all(db)
    .await?;
    Ok(options
        .into_iter()
        .find(|option| !taken.contains(&option.key()))
        .unwrap_or(tag))
}

/// Removes the player, and with them their sessions and scores.
pub async fn delete_player(db: &PgPool, player: Uuid) -> sqlx::Result<()> {
    sqlx::query("delete from players where id = $1")
        .bind(player)
        .execute(db)
        .await
        .map(drop)
}

pub async fn runs_in_the_last_hour(db: &PgPool, player: Uuid) -> sqlx::Result<i64> {
    sqlx::query_scalar(
        "select count(*) from scores where player_id = $1 and achieved_at > now() - interval '1 hour'",
    )
    .bind(player)
    .fetch_one(db)
    .await
}

/// Sending the same run again changes nothing.
pub async fn add_score(
    db: &PgPool,
    run: Uuid,
    player: Uuid,
    game: &str,
    score: i64,
) -> sqlx::Result<()> {
    sqlx::query(
        "insert into scores (run_id, player_id, game, score) values ($1, $2, $3, $4)
         on conflict (run_id) do nothing",
    )
    .bind(run)
    .bind(player)
    .bind(game)
    .bind(score)
    .execute(db)
    .await
    .map(drop)
}
