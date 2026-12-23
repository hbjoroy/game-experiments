//! The gamer profile behind `/v1/me`.

use axum::Json;
use axum::extract::State;
use axum::http::StatusCode;
use axum_extra::extract::CookieJar;
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};

use api_core::tag::GamerTag;

use crate::app::App;
use crate::auth;
use crate::error::ApiError;
use crate::oidc::Refreshed;
use crate::session::{self, Player};
use crate::store;

/// Who the visitor is to the games site.
#[derive(Serialize)]
#[serde(tag = "kind")]
pub enum Me {
    Guest,
    /// Signed in for the first time: choose a gamer tag.
    New {
        suggestion: String,
    },
    Player {
        tag: String,
        since: DateTime<Utc>,
    },
}

/// Ask the identity provider whether the account is still good, and close the session if not. If
/// the provider can't be reached the player stays signed in, and is checked again a day later.
async fn recheck(app: &App, session: &[u8], sealed: &[u8]) -> Result<(), ApiError> {
    // Unreadable means `SECRET_KEY` was changed, which is how to sign everybody out.
    let Some(token) = app.secrets.decrypt(sealed) else {
        return Ok(store::close_session(&app.db, session).await?);
    };
    match app.provider.refresh(token).await? {
        Refreshed::Valid {
            refresh_token: Some(token),
        } => Ok(store::replace_token(&app.db, session, &app.secrets.encrypt(&token)?).await?),
        Refreshed::Valid {
            refresh_token: None,
        } => Ok(()),
        Refreshed::Gone => Ok(store::close_session(&app.db, session).await?),
    }
}

/// Once a day: extend the session, and check the account in the background so nobody waits for
/// it. A closed account is signed out from the next request on.
async fn renew(app: &App, player: &Player) -> Result<(), ApiError> {
    let claimed = store::claim_check(
        &app.db,
        &player.id,
        player.session.checked_at,
        session::expiry(),
    )
    .await?;
    if let (true, Some(sealed)) = (claimed, player.session.refresh_token.clone()) {
        let (app, id) = (app.clone(), player.id.clone());
        tokio::spawn(async move {
            if let Err(error) = recheck(&app, &id, &sealed).await {
                tracing::warn!("checking an account: {error:?}");
            }
        });
    }
    Ok(())
}

pub async fn me(
    State(app): State<App>,
    jar: CookieJar,
    player: Option<Player>,
) -> Result<(CookieJar, Json<Me>), ApiError> {
    let Some(player) = player else {
        return Ok((jar, Json(Me::Guest)));
    };
    let jar = if Utc::now() - player.session.checked_at < session::RECHECK {
        jar
    } else {
        renew(&app, &player).await?;
        jar.add(session::cookie(
            session::SESSION,
            player.cookie,
            session::LIFETIME,
        ))
    };
    let session = player.session;
    let me = match session.tag {
        Some(tag) => Me::Player {
            tag,
            since: session.player_since,
        },
        None => Me::New {
            suggestion: store::free_tag(
                &app.db,
                session.player_id,
                GamerTag::suggest(&session.suggested_tag),
            )
            .await?
            .as_str()
            .to_owned(),
        },
    };
    Ok((jar, Json(me)))
}

#[derive(Deserialize)]
pub struct NewTag {
    tag: String,
}

pub async fn rename(
    State(app): State<App>,
    player: Player,
    Json(body): Json<NewTag>,
) -> Result<Json<Me>, ApiError> {
    let tag = GamerTag::parse(&body.tag)?;
    let id = player.session.player_id;
    if store::set_tag(&app.db, id, &tag).await? {
        Ok(Json(Me::Player {
            tag: tag.as_str().to_owned(),
            since: player.session.player_since,
        }))
    } else {
        let suggestion = store::free_tag(&app.db, id, tag).await?;
        Err(ApiError::TagTaken {
            suggestion: suggestion.as_str().to_owned(),
        })
    }
}

pub async fn delete(
    State(app): State<App>,
    jar: CookieJar,
    player: Player,
) -> Result<(StatusCode, CookieJar), ApiError> {
    store::delete_player(&app.db, player.session.player_id).await?;
    Ok((StatusCode::NO_CONTENT, auth::forget(jar)))
}
