//! The router. Everything is under `/api`, where the portal's nginx sends it.
//!
//! | Path | |
//! |------|---|
//! | `GET /healthz` | probes |
//! | `GET /api/client.js` | the browser client every game loads |
//! | `GET /api/v1/auth/login?return=/game/` | to the identity provider and back |
//! | `POST /api/v1/auth/logout` | |
//! | `GET, PUT, DELETE /api/v1/me` | gamer profile |
//! | `GET /api/v1/games/{game}/leaderboard?period=&rows=` | |
//! | `POST /api/v1/games/{game}/runs` | a ticket when play starts |
//! | `POST /api/v1/games/{game}/scores` | the ticket back, with a score |

use std::sync::Arc;
use std::time::Duration;

use axum::Router;
use axum::extract::{FromRef, Request, State};
use axum::http::{HeaderValue, Method, StatusCode, header};
use axum::middleware::{self, Next};
use axum::response::Response;
use axum::routing::{get, post};
use axum_extra::extract::cookie::Key;
use sqlx::PgPool;
use tower_http::limit::RequestBodyLimitLayer;
use tower_http::services::ServeDir;
use tower_http::set_header::SetResponseHeaderLayer;
use tower_http::timeout::TimeoutLayer;

use crate::config::Config;
use crate::error::ApiError;
use crate::oidc::Provider;
use crate::secrets::Secrets;
use crate::{auth, boards, players};

#[derive(Clone)]
pub struct App {
    pub db: PgPool,
    pub secrets: Secrets,
    pub provider: Arc<Provider>,
    pub public_url: Arc<str>,
}

impl App {
    pub fn new(config: &Config, db: PgPool) -> anyhow::Result<Self> {
        Ok(Self {
            db,
            secrets: Secrets::new(&config.secret_key)?,
            provider: Arc::new(Provider::new(config.oidc.clone(), &config.public_url)?),
            public_url: Arc::from(config.public_url.as_str()),
        })
    }
}

impl FromRef<App> for Key {
    fn from_ref(app: &App) -> Self {
        app.secrets.cookies.clone()
    }
}

/// Changes must come from a page on this site. Browsers always send `Origin` with them.
async fn same_origin(
    State(app): State<App>,
    request: Request,
    next: Next,
) -> Result<Response, ApiError> {
    let reads = matches!(*request.method(), Method::GET | Method::HEAD);
    let ours = request
        .headers()
        .get(header::ORIGIN)
        .is_some_and(|origin| origin.as_bytes() == app.public_url.as_bytes());
    if reads || ours {
        Ok(next.run(request).await)
    } else {
        Err(ApiError::ForeignOrigin)
    }
}

pub fn router(config: &Config, app: App) -> Router {
    let v1 = Router::new()
        .route("/auth/login", get(auth::login))
        .route("/auth/callback", get(auth::callback))
        .route("/auth/logout", post(auth::logout))
        .route(
            "/me",
            get(players::me)
                .put(players::rename)
                .delete(players::delete),
        )
        .route("/games/{game}/leaderboard", get(boards::leaderboard))
        .route("/games/{game}/runs", post(boards::start))
        .route("/games/{game}/scores", post(boards::finish))
        .layer(middleware::from_fn_with_state(app.clone(), same_origin))
        .layer(RequestBodyLimitLayer::new(16 * 1024))
        .layer(SetResponseHeaderLayer::overriding(
            header::CACHE_CONTROL,
            HeaderValue::from_static("no-store"),
        ))
        .layer(TimeoutLayer::with_status_code(
            StatusCode::GATEWAY_TIMEOUT,
            Duration::from_secs(25),
        ))
        .with_state(app);
    let files = Router::new()
        .fallback_service(ServeDir::new(&config.web_dir))
        .layer(SetResponseHeaderLayer::overriding(
            header::CACHE_CONTROL,
            HeaderValue::from_static("no-cache"),
        ));
    Router::new()
        .route("/healthz", get(async || "ok\n"))
        .nest("/api/v1", v1)
        .nest("/api", files)
        .layer(SetResponseHeaderLayer::overriding(
            header::X_CONTENT_TYPE_OPTIONS,
            HeaderValue::from_static("nosniff"),
        ))
}
