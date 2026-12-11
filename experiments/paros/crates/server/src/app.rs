//! The axum router. Handlers are thin: they read the request into the pure functions of
//! [`crate::world`] and [`crate::statics`] and turn the answer back into HTTP.
//!
//! Routes (with the default base path):
//!
//! | Path | Answer |
//! |------|--------|
//! | `/healthz` | 200 `ok` (Kubernetes probes; not logged) |
//! | `/paros` | 301 to `/paros/` |
//! | `/paros/world/<file>` | the world store ([`crate::world::reply`]) |
//! | `/paros/<path>` | the client's static files (`index.html` for `/paros/`) |
//! | anything else | 404 |

use std::path::Path as FsPath;
use std::sync::Arc;

use axum::Router;
use axum::body::Body;
use axum::extract::{Path, Request, State};
use axum::http::{HeaderMap, HeaderName, HeaderValue, StatusCode, Uri, header};
use axum::response::{IntoResponse, Response};
use axum::routing::get;
use tower::ServiceExt;
use tower_http::services::ServeDir;
use tower_http::trace::{DefaultMakeSpan, DefaultOnResponse, TraceLayer};
use tracing::Level;

use crate::config::BasePath;
use crate::statics;
use crate::store::{Encoding, WorldStore};
use crate::world::{self, Meta, WorldReply, WorldRequest};

#[derive(Clone)]
struct AppState {
    base: Arc<str>,
    world: Arc<WorldStore>,
    files: ServeDir,
}

/// The whole service: static client from `web_dir`, world from the shared `world` store.
pub fn router(base: &BasePath, web_dir: &FsPath, world: Arc<WorldStore>) -> Router {
    let state = AppState {
        base: Arc::from(base.as_str()),
        world,
        files: ServeDir::new(web_dir),
    };
    let base = base.as_str();
    Router::new()
        .route(base, get(redirect_to_base))
        .route(&format!("{base}/world/{{file}}"), get(world_file))
        .fallback(static_file)
        // One INFO line per request (method, path, status, latency). Added before /healthz so
        // the probes do not fill the log.
        .layer(
            TraceLayer::new_for_http()
                .make_span_with(DefaultMakeSpan::new().level(Level::INFO))
                .on_request(())
                .on_response(DefaultOnResponse::new().level(Level::INFO)),
        )
        .route("/healthz", get(healthz))
        .with_state(state)
}

async fn healthz() -> &'static str {
    "ok\n"
}

async fn redirect_to_base(State(app): State<AppState>, uri: Uri) -> Response {
    let location = uri.query().map_or_else(
        || format!("{}/", app.base),
        |q| format!("{}/?{q}", app.base),
    );
    (
        StatusCode::MOVED_PERMANENTLY,
        [(header::LOCATION, location)],
    )
        .into_response()
}

async fn world_file(
    State(app): State<AppState>,
    Path(file): Path<String>,
    uri: Uri,
    headers: HeaderMap,
) -> Response {
    let header = |name| {
        headers
            .get(name)
            .and_then(|v: &HeaderValue| v.to_str().ok())
    };
    let request = WorldRequest {
        file: &file,
        query: uri.query(),
        if_none_match: header(header::IF_NONE_MATCH),
        accept_encoding: header(header::ACCEPT_ENCODING),
    };
    world_response(world::reply(&app.world, &request))
}

fn world_response(reply: WorldReply) -> Response {
    match reply {
        WorldReply::NotFound => StatusCode::NOT_FOUND.into_response(),
        WorldReply::NotModified(meta) => {
            (StatusCode::NOT_MODIFIED, headers(&meta, [])).into_response()
        }
        WorldReply::Found {
            meta,
            content_type,
            encoding,
            body,
        } => {
            let content_encoding = match encoding {
                Encoding::Identity => None,
                Encoding::Brotli | Encoding::Gzip => Some(encoding.token()),
            };
            let extra = [
                (header::CONTENT_TYPE, Some(content_type.mime())),
                (header::CONTENT_ENCODING, content_encoding),
            ];
            (headers(&meta, extra), body).into_response()
        }
    }
}

fn headers<const N: usize>(
    meta: &Meta,
    extra: [(HeaderName, Option<&'static str>); N],
) -> HeaderMap {
    let common = [
        (header::CACHE_CONTROL, Some(meta.cache.header_value())),
        (
            header::VARY,
            meta.vary_encoding.then_some("accept-encoding"),
        ),
    ];
    common
        .into_iter()
        .chain(extra)
        .filter_map(|(name, value)| value.map(|v| (name, HeaderValue::from_static(v))))
        .chain(
            HeaderValue::from_str(&meta.etag)
                .ok()
                .map(|v| (header::ETAG, v)),
        )
        .collect()
}

async fn static_file(State(app): State<AppState>, request: Request) -> Response {
    let path = request.uri().path().to_owned();
    match statics::site_path(&app.base, &path) {
        Some(site) if !statics::is_world(site) => serve_static(&app, site, request).await,
        Some(_) | None => StatusCode::NOT_FOUND.into_response(),
    }
}

async fn serve_static(app: &AppState, site: &str, request: Request) -> Response {
    let uri = request
        .uri()
        .query()
        .map_or_else(|| format!("/{site}"), |q| format!("/{site}?{q}"));
    let Ok(uri) = Uri::try_from(uri) else {
        return StatusCode::BAD_REQUEST.into_response();
    };
    // Imperative shell: hand ServeDir the request with the base path taken off.
    let mut request = request;
    *request.uri_mut() = uri;
    let Ok(response) = app.files.clone().oneshot(request).await;
    let cache = statics::cache_for(site);
    let (mut parts, body) = response.into_parts();
    if parts.status.is_success() || parts.status == StatusCode::NOT_MODIFIED {
        parts.headers.insert(
            header::CACHE_CONTROL,
            HeaderValue::from_static(cache.header_value()),
        );
    }
    let location = parts
        .headers
        .get(header::LOCATION)
        .and_then(|v| v.to_str().ok())
        .map(|l| statics::rebase_location(&app.base, l))
        .and_then(|l| HeaderValue::from_str(&l).ok());
    if let Some(location) = location {
        parts.headers.insert(header::LOCATION, location);
    }
    Response::from_parts(parts, Body::new(body))
}
