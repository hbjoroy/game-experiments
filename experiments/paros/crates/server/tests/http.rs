//! The router end to end (`tower::ServiceExt::oneshot`, no socket) against a small temporary
//! web and world directory.
#![allow(clippy::unwrap_used, clippy::expect_used)]

use std::io::Read;
use std::path::PathBuf;
use std::sync::Arc;
use std::sync::atomic::{AtomicU32, Ordering};

use axum::Router;
use axum::body::Body;
use axum::http::{Request, Response, StatusCode, header};
use http_body_util::BodyExt;
use tower::ServiceExt;

use paros_server::config::BasePath;
use paros_server::store::{self, ContentHash};

const CHUNK_JSON: &str = r#"{"buildings":[{"id":1,"kind":"House","footprint":[[0,0],[5,0],[5,5],[0,5]]},{"id":2,"kind":"House","footprint":[[0,0],[5,0],[5,5],[0,5]]}],"trees":[]}"#;
const CHUNK_GLB: &[u8] = b"glTF\x02\x00\x00\x00binary model";

/// A fresh directory: `web/` (index.html, assets/, world/) and a `secret.txt` beside it.
fn fixture() -> PathBuf {
    static NEXT: AtomicU32 = AtomicU32::new(0);
    let root = std::env::temp_dir().join(format!(
        "paros-server-test-{}-{}",
        std::process::id(),
        NEXT.fetch_add(1, Ordering::Relaxed)
    ));
    let _ = std::fs::remove_dir_all(&root);
    let web = root.join("web");
    let world = web.join("world");
    std::fs::create_dir_all(web.join("assets")).unwrap();
    std::fs::create_dir_all(&world).unwrap();
    std::fs::write(root.join("secret.txt"), "secret").unwrap();
    std::fs::write(web.join("index.html"), "<!doctype html><canvas></canvas>").unwrap();
    std::fs::write(web.join("assets/index-abc123.js"), "console.log(1)").unwrap();
    std::fs::write(world.join("manifest.json"), r#"{"tile":128,"tiles":{}}"#).unwrap();
    std::fs::write(world.join("c_0_0.json"), CHUNK_JSON).unwrap();
    std::fs::write(world.join("c_0_0.glb"), CHUNK_GLB).unwrap();
    std::fs::write(world.join("map.png"), b"\x89PNG\r\n").unwrap();
    root
}

/// The router over a fresh fixture; the directory goes when the value is dropped.
struct App {
    router: Router,
    root: PathBuf,
}

impl Drop for App {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.root);
    }
}

fn app() -> App {
    let root = fixture();
    let world = store::load_dir(&root.join("web/world")).unwrap();
    let router = paros_server::app::router(
        &BasePath::parse("/paros").unwrap(),
        &root.join("web"),
        Arc::new(world),
    );
    App { router, root }
}

async fn get(app: &App, uri: &str, headers: &[(header::HeaderName, &str)]) -> Response<Body> {
    let request = headers
        .iter()
        .fold(Request::get(uri), |r, (k, v)| r.header(k, *v))
        .body(Body::empty())
        .unwrap();
    app.router.clone().oneshot(request).await.unwrap()
}

async fn body(response: Response<Body>) -> Vec<u8> {
    response
        .into_body()
        .collect()
        .await
        .unwrap()
        .to_bytes()
        .to_vec()
}

fn header(response: &Response<Body>, name: header::HeaderName) -> Option<&str> {
    response.headers().get(name).map(|v| v.to_str().unwrap())
}

#[tokio::test]
async fn healthz() {
    let response = get(&app(), "/healthz", &[]).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert_eq!(body(response).await, b"ok\n");
}

#[tokio::test]
async fn base_redirects_to_slash() {
    let app = app();
    let response = get(&app, "/paros", &[]).await;
    assert_eq!(response.status(), StatusCode::MOVED_PERMANENTLY);
    assert_eq!(header(&response, header::LOCATION), Some("/paros/"));
    let response = get(&app, "/paros?play", &[]).await;
    assert_eq!(header(&response, header::LOCATION), Some("/paros/?play"));
    // ServeDir's own directory redirect keeps the base path.
    let response = get(&app, "/paros/assets", &[]).await;
    assert_eq!(header(&response, header::LOCATION), Some("/paros/assets/"));
}

#[tokio::test]
async fn index_is_no_cache_and_assets_immutable() {
    let app = app();
    let index = get(&app, "/paros/", &[]).await;
    assert_eq!(index.status(), StatusCode::OK);
    assert_eq!(header(&index, header::CACHE_CONTROL), Some("no-cache"));
    assert!(
        header(&index, header::CONTENT_TYPE)
            .unwrap()
            .starts_with("text/html")
    );
    assert!(
        String::from_utf8(body(index).await)
            .unwrap()
            .contains("<canvas>")
    );
    let index = get(&app, "/paros/index.html?play", &[]).await;
    assert_eq!(header(&index, header::CACHE_CONTROL), Some("no-cache"));
    let asset = get(&app, "/paros/assets/index-abc123.js", &[]).await;
    assert_eq!(asset.status(), StatusCode::OK);
    assert_eq!(
        header(&asset, header::CACHE_CONTROL),
        Some("public, max-age=31536000, immutable")
    );
}

#[tokio::test]
async fn manifest_is_no_cache() {
    let response = get(&app(), "/paros/world/manifest.json", &[]).await;
    assert_eq!(response.status(), StatusCode::OK);
    assert_eq!(header(&response, header::CACHE_CONTROL), Some("no-cache"));
    assert_eq!(
        header(&response, header::CONTENT_TYPE),
        Some("application/json")
    );
    assert_eq!(body(response).await, br#"{"tile":128,"tiles":{}}"#);
}

#[tokio::test]
async fn versioned_chunk_is_immutable_otherwise_no_cache() {
    let app = app();
    let hash = ContentHash::of(CHUNK_GLB);
    let right = get(
        &app,
        &format!("/paros/world/c_0_0.glb?v={}", hash.as_str()),
        &[],
    )
    .await;
    assert_eq!(right.status(), StatusCode::OK);
    assert_eq!(
        header(&right, header::CACHE_CONTROL),
        Some("public, max-age=31536000, immutable")
    );
    assert_eq!(
        header(&right, header::CONTENT_TYPE),
        Some("model/gltf-binary")
    );
    assert_eq!(
        header(&right, header::ETAG),
        Some(format!("\"{}\"", hash.as_str()).as_str())
    );
    assert_eq!(body(right).await, CHUNK_GLB);
    for uri in [
        "/paros/world/c_0_0.glb?v=0000000000",
        "/paros/world/c_0_0.glb",
    ] {
        let response = get(&app, uri, &[]).await;
        assert_eq!(response.status(), StatusCode::OK, "{uri}");
        assert_eq!(
            header(&response, header::CACHE_CONTROL),
            Some("no-cache"),
            "{uri}"
        );
    }
    let png = get(&app, "/paros/world/map.png", &[]).await;
    assert_eq!(header(&png, header::CONTENT_TYPE), Some("image/png"));
}

#[tokio::test]
async fn etag_revalidation_answers_304() {
    let app = app();
    let first = get(&app, "/paros/world/c_0_0.json", &[]).await;
    let etag = header(&first, header::ETAG).unwrap().to_owned();
    let again = get(
        &app,
        "/paros/world/c_0_0.json",
        &[(header::IF_NONE_MATCH, &etag)],
    )
    .await;
    assert_eq!(again.status(), StatusCode::NOT_MODIFIED);
    assert_eq!(header(&again, header::ETAG), Some(etag.as_str()));
    assert_eq!(header(&again, header::CACHE_CONTROL), Some("no-cache"));
    assert_eq!(body(again).await, b"");
    let stale = get(
        &app,
        "/paros/world/c_0_0.json",
        &[(header::IF_NONE_MATCH, "\"0000000000\"")],
    )
    .await;
    assert_eq!(stale.status(), StatusCode::OK);
}

#[tokio::test]
async fn json_is_compressed_when_accepted() {
    let app = app();
    let br = get(
        &app,
        "/paros/world/c_0_0.json",
        &[(header::ACCEPT_ENCODING, "gzip, deflate, br")],
    )
    .await;
    assert_eq!(header(&br, header::CONTENT_ENCODING), Some("br"));
    assert_eq!(header(&br, header::VARY), Some("accept-encoding"));
    let text = {
        let bytes = body(br).await;
        let mut out = String::new();
        brotli::Decompressor::new(&bytes[..], 4096)
            .read_to_string(&mut out)
            .unwrap();
        out
    };
    assert_eq!(text, CHUNK_JSON);

    let gz = get(
        &app,
        "/paros/world/c_0_0.json",
        &[(header::ACCEPT_ENCODING, "gzip")],
    )
    .await;
    assert_eq!(header(&gz, header::CONTENT_ENCODING), Some("gzip"));
    let text = {
        let bytes = body(gz).await;
        let mut out = String::new();
        flate2::read::GzDecoder::new(&bytes[..])
            .read_to_string(&mut out)
            .unwrap();
        out
    };
    assert_eq!(text, CHUNK_JSON);

    let plain = get(&app, "/paros/world/c_0_0.json", &[]).await;
    assert_eq!(header(&plain, header::CONTENT_ENCODING), None);
    let glb = get(
        &app,
        "/paros/world/c_0_0.glb",
        &[(header::ACCEPT_ENCODING, "gzip, br")],
    )
    .await;
    assert_eq!(header(&glb, header::CONTENT_ENCODING), None);
}

#[tokio::test]
async fn unknown_files_are_404() {
    let app = app();
    for uri in [
        "/paros/world/c_9_9.json",
        "/paros/world/",
        "/paros/missing.html",
        "/air-pocket/",
        "/",
    ] {
        assert_eq!(
            get(&app, uri, &[]).await.status(),
            StatusCode::NOT_FOUND,
            "{uri}"
        );
    }
}

#[tokio::test]
async fn path_traversal_is_refused() {
    let app = app();
    for uri in [
        "/paros/../secret.txt",
        "/paros/%2e%2e/secret.txt",
        "/paros/..%2fsecret.txt",
        "/paros/world/..%2f..%2fsecret.txt",
        "/paros/world/%2e%2e%2f%2e%2e%2fsecret.txt",
        "/paros/world/../index.html",
        "/paros/assets/../../secret.txt",
    ] {
        let response = get(&app, uri, &[]).await;
        let status = response.status();
        let bytes = body(response).await;
        assert!(status.is_client_error(), "{uri}: {status}");
        assert!(
            !String::from_utf8_lossy(&bytes).contains("secret"),
            "{uri} leaked"
        );
    }
}
