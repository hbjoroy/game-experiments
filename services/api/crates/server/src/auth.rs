//! Signing in and out.

use axum::extract::{Query, State};
use axum::http::StatusCode;
use axum::response::Redirect;
use axum_extra::extract::{CookieJar, PrivateCookieJar};
use chrono::TimeDelta;
use serde::Deserialize;

use api_core::tag::GamerTag;

use crate::app::App;
use crate::error::ApiError;
use crate::oidc::{Attempt, Greeting};
use crate::session::{self, Player};
use crate::{secrets, store};

/// Added to the address after a sign-in that did not work, for the client to explain.
const FAILED: &str = "#sign-in=failed";

#[derive(Deserialize)]
pub struct Login {
    #[serde(default, rename = "return")]
    return_to: String,
}

/// Only paths on this site. `//evil.example` and `/\evil.example` are other sites to a browser.
fn safe_return(raw: &str) -> String {
    let ours = raw.starts_with('/')
        && !raw.starts_with("//")
        && !raw.starts_with("/api")
        && !raw.contains(['\\', '#'])
        && !raw.chars().any(char::is_control)
        && raw.len() <= 512;
    if ours { raw.to_owned() } else { "/".to_owned() }
}

pub async fn login(
    State(app): State<App>,
    jar: PrivateCookieJar,
    cookies: CookieJar,
    Query(query): Query<Login>,
) -> (PrivateCookieJar, Redirect) {
    let return_to = safe_return(&query.return_to);
    let greeting = match cookies.get(session::SIGNED_OUT) {
        Some(_) => Greeting::AskWho,
        None => Greeting::WelcomeBack,
    };
    let begun = async {
        let (url, attempt) = app.provider.begin(return_to.clone(), greeting).await?;
        anyhow::Ok((url, serde_json::to_string(&attempt)?))
    };
    match begun.await {
        Ok((url, attempt)) => (
            jar.add(session::cookie(
                session::ATTEMPT,
                attempt,
                TimeDelta::minutes(30),
            )),
            Redirect::to(url.as_str()),
        ),
        Err(error) => {
            tracing::error!("starting a sign-in: {error:#}");
            (jar, Redirect::to(&format!("{return_to}{FAILED}")))
        }
    }
}

#[derive(Deserialize)]
pub struct Callback {
    #[serde(default)]
    code: String,
    #[serde(default)]
    state: String,
}

async fn complete(app: &App, attempt: &Attempt, callback: Callback) -> anyhow::Result<String> {
    anyhow::ensure!(
        attempt.state == callback.state,
        "the state does not match: another sign-in was started"
    );
    anyhow::ensure!(!callback.code.is_empty(), "cancelled at the provider");
    let identity = app.provider.finish(attempt, callback.code).await?;
    let suggested = GamerTag::suggest(&identity.user_name);
    let player = store::sign_in(&app.db, &identity.issuer, &identity.subject, &suggested).await?;
    let cookie = secrets::session_id()?;
    let refresh_token = identity
        .refresh_token
        .map(|token| app.secrets.encrypt(&token))
        .transpose()?;
    store::open_session(
        &app.db,
        &secrets::digest(&cookie),
        player,
        refresh_token.as_deref(),
        session::expiry(),
    )
    .await?;
    Ok(cookie)
}

pub async fn callback(
    State(app): State<App>,
    private: PrivateCookieJar,
    jar: CookieJar,
    Query(query): Query<Callback>,
) -> (PrivateCookieJar, CookieJar, Redirect) {
    let attempt = private
        .get(session::ATTEMPT)
        .and_then(|cookie| serde_json::from_str::<Attempt>(cookie.value()).ok());
    let private = private.remove(session::cookie(
        session::ATTEMPT,
        String::new(),
        TimeDelta::zero(),
    ));
    let Some(attempt) = attempt else {
        return (private, jar, Redirect::to(&format!("/{FAILED}")));
    };
    match complete(&app, &attempt, query).await {
        Ok(cookie) => (
            private,
            jar.add(session::cookie(session::SESSION, cookie, session::LIFETIME))
                .remove(session::cookie(
                    session::SIGNED_OUT,
                    String::new(),
                    TimeDelta::zero(),
                )),
            Redirect::to(&attempt.return_to),
        ),
        Err(error) => {
            tracing::warn!("a sign-in did not complete: {error:#}");
            let back = format!("{}{FAILED}", attempt.return_to);
            (private, jar, Redirect::to(&back))
        }
    }
}

pub async fn logout(
    State(app): State<App>,
    jar: CookieJar,
    player: Option<Player>,
) -> Result<(StatusCode, CookieJar), ApiError> {
    if let Some(player) = player {
        store::close_session(&app.db, &player.id).await?;
    }
    Ok((StatusCode::NO_CONTENT, forget(jar)))
}

pub fn forget(jar: CookieJar) -> CookieJar {
    jar.remove(session::cookie(
        session::SESSION,
        String::new(),
        TimeDelta::zero(),
    ))
    .add(session::cookie(
        session::SIGNED_OUT,
        "1".to_owned(),
        session::LIFETIME,
    ))
}

#[cfg(test)]
mod tests {
    use super::safe_return;

    #[test]
    fn returns_only_to_this_site() {
        for ours in ["/arcweld/", "/paros/?at=kastro", "/"] {
            assert_eq!(safe_return(ours), ours);
        }
        for foreign in [
            "",
            "https://evil.example/",
            "//evil.example",
            "/\\evil.example",
            "/a\nb",
            "/api/v1/auth/login",
            "javascript:alert(1)",
        ] {
            assert_eq!(safe_return(foreign), "/", "{foreign:?}");
        }
    }
}
