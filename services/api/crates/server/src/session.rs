//! Cookies, and who is asking.

use axum::extract::{FromRequestParts, OptionalFromRequestParts};
use axum::http::request::Parts;
use axum_extra::extract::CookieJar;
use axum_extra::extract::cookie::{Cookie, SameSite};
use chrono::{DateTime, TimeDelta, Utc};

use crate::app::App;
use crate::error::ApiError;
use crate::{secrets, store};

/// `__Host-` makes the browser insist on HTTPS, this exact host and the whole site.
pub const SESSION: &str = "__Host-games-session";
pub const ATTEMPT: &str = "__Host-games-sign-in";
/// Left behind by signing out. The identity provider still remembers the player, so without it
/// the next sign-in would be the same person again, on a computer that may be shared.
pub const SIGNED_OUT: &str = "__Host-games-signed-out";

/// Signed in until this long after the last visit. Matches the refresh token in Authentik.
pub const LIFETIME: TimeDelta = TimeDelta::days(90);
/// How often an active session is checked with the identity provider.
pub const RECHECK: TimeDelta = TimeDelta::hours(24);

/// `Lax`, not `Strict`: coming back from the sign-in page must already count as signed in.
pub fn cookie(name: &'static str, value: String, lifetime: TimeDelta) -> Cookie<'static> {
    Cookie::build((name, value))
        .path("/")
        .secure(true)
        .http_only(true)
        .same_site(SameSite::Lax)
        .max_age(time::Duration::seconds(lifetime.num_seconds()))
        .build()
}

pub fn expiry() -> DateTime<Utc> {
    Utc::now() + LIFETIME
}

/// A signed-in player. As an `Option`, a guest is `None`.
pub struct Player {
    pub cookie: String,
    pub id: Vec<u8>,
    pub session: store::Session,
}

async fn find(parts: &Parts, app: &App) -> Result<Option<Player>, ApiError> {
    let jar = CookieJar::from_headers(&parts.headers);
    let Some(cookie) = jar.get(SESSION).map(|c| c.value().to_owned()) else {
        return Ok(None);
    };
    let id = secrets::digest(&cookie);
    Ok(store::session(&app.db, &id).await?.map(|session| Player {
        cookie,
        id,
        session,
    }))
}

impl FromRequestParts<App> for Player {
    type Rejection = ApiError;

    async fn from_request_parts(parts: &mut Parts, app: &App) -> Result<Self, ApiError> {
        find(parts, app).await?.ok_or(ApiError::SignedOut)
    }
}

impl OptionalFromRequestParts<App> for Player {
    type Rejection = ApiError;

    async fn from_request_parts(parts: &mut Parts, app: &App) -> Result<Option<Self>, ApiError> {
        find(parts, app).await
    }
}
