//! `api_server`: the shared service of games.bjoroy.me. It signs players in with their bjoroy.me
//! ID (Authentik, `OpenID` Connect), keeps their gamer profile and runs the leaderboards.
//!
//! The browser only ever holds one opaque, `HttpOnly` session cookie. The identity provider's
//! tokens stay here: the refresh token is stored encrypted and used about once a day to check that
//! the account still exists, so an active player never has to sign in again.
//!
//! - [`config`]: environment variables
//! - [`secrets`]: keys derived from `SECRET_KEY`, token encryption, session ids
//! - [`oidc`]: the conversation with Authentik
//! - [`store`]: every SQL statement
//! - [`session`]: cookies and "who is asking"
//! - [`auth`], [`players`], [`boards`]: the HTTP handlers, one module per feature
//! - [`app`]: the router

pub mod app;
pub mod auth;
pub mod boards;
pub mod config;
pub mod error;
pub mod oidc;
pub mod players;
pub mod secrets;
pub mod session;
pub mod store;
