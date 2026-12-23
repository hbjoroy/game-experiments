//! The API over a real Postgres, without the identity provider: sessions are opened straight in
//! the store. Every test gets its own empty database.
//!
//! ```sh
//! DATABASE_URL=postgres://postgres:postgres@localhost/postgres cargo test -- --include-ignored
//! ```
#![allow(clippy::expect_used)]

use api_core::tag::GamerTag;
use api_server::{app, config, secrets, session, store};
use axum::Router;
use axum::body::{Body, to_bytes};
use axum::http::{Method, Request, StatusCode, header};
use chrono::{TimeDelta, Utc};
use serde_json::{Value, json};
use sqlx::PgPool;
use tower::ServiceExt;
use uuid::Uuid;

const SITE: &str = "https://games.example.test";

struct Api {
    router: Router,
    db: PgPool,
}

/// Who is asking: nobody, or the holder of a session cookie.
type Cookie<'a> = Option<&'a str>;

impl Api {
    fn new(db: PgPool) -> Self {
        let config = config::from_env(|key| {
            let value = match key {
                "DATABASE_URL" => "postgres://unused",
                "SECRET_KEY" => "a test key that is long enough to use",
                "OIDC_ISSUER" => "https://id.example.test/application/o/games/",
                "OIDC_CLIENT_SECRET" => "unused",
                "PUBLIC_URL" => SITE,
                _ => return None,
            };
            Some(value.to_owned())
        })
        .expect("the test configuration is complete");
        let app = app::App::new(&config, db.clone()).expect("the app starts");
        Self {
            router: app::router(&config, app),
            db,
        }
    }

    /// Somebody who just came back from the identity provider.
    async fn sign_in(&self, name: &str) -> String {
        let cookie = secrets::session_id().expect("randomness");
        let player = store::sign_in(&self.db, "test", name, &GamerTag::suggest(name))
            .await
            .expect("signed in");
        let id = secrets::digest(&cookie);
        store::open_session(&self.db, &id, player, None, session::expiry())
            .await
            .expect("a session");
        cookie
    }

    async fn named(&self, name: &str) -> String {
        let cookie = self.sign_in(name).await;
        let (status, _) = self
            .call(Method::PUT, "/me", Some(&cookie), &json!({ "tag": name }))
            .await;
        assert_eq!(status, StatusCode::OK);
        cookie
    }

    async fn send(
        &self,
        method: Method,
        path: &str,
        cookie: Cookie<'_>,
        origin: &str,
        body: &Value,
    ) -> (StatusCode, Value) {
        let request = Request::builder()
            .method(method)
            .uri(format!("/api/v1{path}"))
            .header(header::ORIGIN, origin)
            .header(header::CONTENT_TYPE, "application/json")
            .header(
                header::COOKIE,
                format!("{}={}", session::SESSION, cookie.unwrap_or_default()),
            )
            .body(Body::from(body.to_string()))
            .expect("a request");
        let response = self
            .router
            .clone()
            .oneshot(request)
            .await
            .expect("an answer");
        let status = response.status();
        let bytes = to_bytes(response.into_body(), 1 << 20).await.expect("body");
        (
            status,
            serde_json::from_slice(&bytes).unwrap_or(Value::Null),
        )
    }

    async fn call(
        &self,
        method: Method,
        path: &str,
        cookie: Cookie<'_>,
        body: &Value,
    ) -> (StatusCode, Value) {
        self.send(method, path, cookie, SITE, body).await
    }

    async fn get(&self, path: &str, cookie: Cookie<'_>) -> Value {
        self.call(Method::GET, path, cookie, &Value::Null).await.1
    }

    async fn ticket(&self) -> String {
        let (_, started) = self
            .call(Method::POST, "/games/arcweld/runs", None, &Value::Null)
            .await;
        started["ticket"].as_str().expect("a ticket").to_owned()
    }

    async fn post(&self, cookie: Cookie<'_>, ticket: &str, score: i64) -> (StatusCode, Value) {
        let body = json!({ "ticket": ticket, "score": score });
        self.call(Method::POST, "/games/arcweld/scores", cookie, &body)
            .await
    }

    async fn play(&self, cookie: &str, score: i64) -> Value {
        self.post(Some(cookie), &self.ticket().await, score).await.1
    }
}

#[sqlx::test]
#[ignore = "needs Postgres: set DATABASE_URL"]
async fn a_board_holds_the_best_run_of_each_player(db: PgPool) {
    let api = Api::new(db);
    let (ada, bob) = (api.named("Ada").await, api.named("Bob").await);
    assert_eq!(
        api.play(&ada, 300).await,
        json!({ "kind": "Best", "rank": 1, "players": 1 })
    );
    assert_eq!(
        api.play(&bob, 500).await,
        json!({ "kind": "Best", "rank": 1, "players": 2 })
    );
    assert_eq!(
        api.play(&ada, 100).await,
        json!({ "kind": "Counted", "rank": 2, "players": 2, "best": 300 })
    );

    let board = api
        .get("/games/arcweld/leaderboard?rows=1", Some(&ada))
        .await;
    assert_eq!(board["entries"].as_array().map(Vec::len), Some(1));
    assert_eq!(board["entries"][0]["tag"], "Bob");
    // The visitor's own place comes along even when it is below the listed rows.
    assert_eq!(
        (&board["me"]["rank"], &board["me"]["score"]),
        (&json!(2), &json!(300))
    );
}

#[sqlx::test]
#[ignore = "needs Postgres: set DATABASE_URL"]
async fn a_run_counts_once_and_only_within_reason(db: PgPool) {
    let api = Api::new(db);
    let ada = api.named("Ada").await;
    let ticket = api.ticket().await;
    assert_eq!(
        api.post(None, &ticket, 300).await.0,
        StatusCode::UNAUTHORIZED
    );
    for unbelievable in [-1, 0, 90_000] {
        let (status, _) = api.post(Some(&ada), &ticket, unbelievable).await;
        assert_eq!(status, StatusCode::UNPROCESSABLE_ENTITY, "{unbelievable}");
    }
    assert_eq!(api.post(Some(&ada), &ticket, 300).await.0, StatusCode::OK);
    // The same run again, as after a lost answer: accepted, and changes nothing.
    assert_eq!(api.post(Some(&ada), &ticket, 4_000).await.0, StatusCode::OK);
    let board = api.get("/games/arcweld/leaderboard", None).await;
    assert_eq!(board["entries"][0]["score"], 300);
}

#[sqlx::test]
#[ignore = "needs Postgres: set DATABASE_URL"]
async fn the_weekly_board_forgets(db: PgPool) {
    let api = Api::new(db);
    let ada = api.named("Ada").await;
    api.play(&ada, 300).await;
    sqlx::query("update scores set achieved_at = now() - interval '8 days'")
        .execute(&api.db)
        .await
        .expect("time passes");
    api.play(&ada, 100).await;
    let week = api
        .get("/games/arcweld/leaderboard?period=week", None)
        .await;
    let ever = api.get("/games/arcweld/leaderboard", None).await;
    assert_eq!(week["entries"][0]["score"], 100);
    assert_eq!(ever["entries"][0]["score"], 300);
}

#[sqlx::test]
#[ignore = "needs Postgres: set DATABASE_URL"]
async fn gamer_tags_are_unique_and_private_until_chosen(db: PgPool) {
    let api = Api::new(db);
    api.named("Ada Mode").await;
    let other = api.sign_in("ada_mode").await;
    assert_eq!(
        api.get("/me", Some(&other)).await,
        json!({ "kind": "New", "suggestion": "ada_mode 2" })
    );
    // The score is kept, but no board shows a name its owner has not agreed to.
    assert_eq!(api.play(&other, 700).await, json!({ "kind": "Unnamed" }));
    let board = api.get("/games/arcweld/leaderboard", None).await;
    assert_eq!(board["entries"], json!([]));

    let wish = |tag: &str| json!({ "tag": tag });
    let (status, _) = api
        .call(Method::PUT, "/me", Some(&other), &wish("ADA-MODE"))
        .await;
    assert_eq!(status, StatusCode::CONFLICT);
    let (status, _) = api
        .call(Method::PUT, "/me", Some(&other), &wish("Countess"))
        .await;
    assert_eq!(status, StatusCode::OK);
    let board = api.get("/games/arcweld/leaderboard", None).await;
    assert_eq!(board["entries"][0]["tag"], "Countess");
}

#[sqlx::test]
#[ignore = "needs Postgres: set DATABASE_URL"]
async fn signing_out_and_deleting(db: PgPool) {
    let api = Api::new(db);
    let ada = api.named("Ada").await;
    let elsewhere = api.sign_in("Ada").await;
    api.play(&ada, 300).await;
    let guest = json!({ "kind": "Guest" });

    let (status, _) = api
        .call(Method::POST, "/auth/logout", Some(&ada), &Value::Null)
        .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    assert_eq!(api.get("/me", Some(&ada)).await, guest);
    assert_eq!(api.get("/me", Some(&elsewhere)).await["kind"], "Player");

    let (status, _) = api
        .call(Method::DELETE, "/me", Some(&elsewhere), &Value::Null)
        .await;
    assert_eq!(status, StatusCode::NO_CONTENT);
    assert_eq!(api.get("/me", Some(&elsewhere)).await, guest);
    let board = api.get("/games/arcweld/leaderboard", None).await;
    assert_eq!(board["players"], 0);
}

#[sqlx::test]
#[ignore = "needs Postgres: set DATABASE_URL"]
async fn other_sites_cannot_act_for_a_player(db: PgPool) {
    let api = Api::new(db);
    let ada = api.named("Ada").await;
    let body = json!({ "tag": "Hacked" });
    let (status, _) = api
        .send(
            Method::PUT,
            "/me",
            Some(&ada),
            "https://evil.example",
            &body,
        )
        .await;
    assert_eq!(status, StatusCode::FORBIDDEN);
    assert_eq!(api.get("/me", Some(&ada)).await["tag"], "Ada");
}

#[sqlx::test]
#[ignore = "needs Postgres: set DATABASE_URL"]
async fn one_tab_gets_to_check_the_account(db: PgPool) {
    let api = Api::new(db);
    let cookie = api.sign_in("Ada").await;
    let id = secrets::digest(&cookie);
    let session = store::session(&api.db, &id)
        .await
        .expect("a query")
        .expect("a session");
    let claim = || {
        store::claim_check(
            &api.db,
            &id,
            session.checked_at,
            Utc::now() + TimeDelta::days(90),
        )
    };
    let claims = [claim().await, claim().await].map(|c| c.expect("a query"));
    assert_eq!(claims, [true, false]);
    assert!(
        store::session(&api.db, &secrets::digest(&Uuid::new_v4().to_string()))
            .await
            .expect("a query")
            .is_none()
    );
}
