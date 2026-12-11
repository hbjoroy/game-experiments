//! The paros game server: serves the web client and the streamed world (`docs/streaming.md`)
//! under one base path (`/paros/` by default), exactly where the nginx image served them.
//!
//! Functional core, imperative shell:
//!
//! - [`config`]: start-up settings from the environment (pure, takes a lookup function).
//! - [`store`]: the world as an immutable in-memory store, built once at start from the stream
//!   directory (hashes and gzip/brotli variants computed up front) and shared by every connection
//!   through an `Arc`. Only [`store::load_dir`] touches the file system.
//! - [`world`]: what response a world request gets (cache policy, `ETag` match, encoding, content
//!   type): a pure function of the store and the request.
//! - [`statics`]: path and cache rules for the client's static files (pure).
//! - [`app`]: the axum router; handlers only translate HTTP to and from the pure functions.
//!
//! # Multi-user (planned, not implemented)
//!
//! What is decided, so the code above leaves room for it:
//!
//! - **One process per game.** Games stay separate; this server knows only paros.
//! - **One chunk store for all connections.** The [`store::WorldStore`] is immutable and shared;
//!   a player costs no copy of the world.
//! - **A WebSocket per player at `<base>/live`.** Per player the server keeps only a position and
//!   an area of interest: the same 3×3 / 5×5 tile sets the client streams by. Entity updates are
//!   grouped per tile and sent to the players interested in that tile.
//! - **The server is the referee**: it runs the same `paros_core` rules as the client, fed with
//!   the players' inputs.
//! - **Interiors** are another layer on the same store, keyed by building id and fetched at the
//!   door.

pub mod app;
pub mod config;
pub mod statics;
pub mod store;
pub mod world;
