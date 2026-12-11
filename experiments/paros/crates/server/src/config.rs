//! Start-up configuration, read from environment variables through a lookup function so that
//! parsing stays pure and testable.
//!
//! | Variable | Default | Meaning |
//! |----------|---------|---------|
//! | `PORT` | `8080` | TCP port, on all interfaces |
//! | `BASE_PATH` | `/paros` | URL prefix everything is served under |
//! | `WEB_DIR` | `web/dist` | the built client (`index.html`, `assets/`) |
//! | `WORLD_DIR` | `<WEB_DIR>/world` | the stream files (`manifest.json`, tiles, ...) |

use std::net::{Ipv4Addr, SocketAddr};
use std::path::PathBuf;

pub const DEFAULT_PORT: u16 = 8080;
pub const DEFAULT_BASE_PATH: &str = "/paros";
pub const DEFAULT_WEB_DIR: &str = "web/dist";

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Config {
    pub addr: SocketAddr,
    pub base: BasePath,
    pub web_dir: PathBuf,
    pub world_dir: PathBuf,
}

/// A URL prefix such as `/paros`: leading slash, no trailing slash, at least one segment, and
/// only characters that are literal in an axum route (so it can be spliced into one).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct BasePath(String);

#[derive(Debug, thiserror::Error, PartialEq, Eq)]
pub enum ConfigError {
    #[error("PORT must be a number from 1 to 65535, got {0:?}")]
    Port(String),
    #[error(
        "BASE_PATH must look like /name (segments of letters, digits, '-', '_', '.'), got {0:?}"
    )]
    BasePath(String),
}

impl BasePath {
    pub fn parse(raw: &str) -> Result<Self, ConfigError> {
        let trimmed = raw.trim().trim_end_matches('/');
        let valid_segment = |s: &str| {
            !s.is_empty()
                && s != "."
                && s != ".."
                && s.chars()
                    .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
        };
        trimmed
            .strip_prefix('/')
            .filter(|rest| rest.split('/').all(valid_segment))
            .map(|_| Self(trimmed.to_owned()))
            .ok_or_else(|| ConfigError::BasePath(raw.to_owned()))
    }

    pub fn as_str(&self) -> &str {
        &self.0
    }
}

/// Pure: the configuration for the given environment (`var` looks a variable up).
pub fn from_env(var: impl Fn(&str) -> Option<String>) -> Result<Config, ConfigError> {
    let port = var("PORT").map_or(Ok(DEFAULT_PORT), |raw| {
        raw.trim()
            .parse::<u16>()
            .ok()
            .filter(|p| *p != 0)
            .ok_or(ConfigError::Port(raw))
    })?;
    let base = BasePath::parse(&var("BASE_PATH").unwrap_or_else(|| DEFAULT_BASE_PATH.to_owned()))?;
    let web_dir = var("WEB_DIR").map_or_else(|| PathBuf::from(DEFAULT_WEB_DIR), PathBuf::from);
    let world_dir = var("WORLD_DIR").map_or_else(|| web_dir.join("world"), PathBuf::from);
    Ok(Config {
        addr: SocketAddr::from((Ipv4Addr::UNSPECIFIED, port)),
        base,
        web_dir,
        world_dir,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn env(pairs: &[(&str, &str)]) -> impl Fn(&str) -> Option<String> {
        let owned: Vec<(String, String)> = pairs
            .iter()
            .map(|(k, v)| ((*k).to_owned(), (*v).to_owned()))
            .collect();
        move |key| owned.iter().find(|(k, _)| k == key).map(|(_, v)| v.clone())
    }

    #[test]
    fn defaults() {
        let config = from_env(env(&[])).unwrap();
        assert_eq!(config.addr, "0.0.0.0:8080".parse().unwrap());
        assert_eq!(config.base.as_str(), "/paros");
        assert_eq!(config.web_dir, PathBuf::from("web/dist"));
        assert_eq!(config.world_dir, PathBuf::from("web/dist/world"));
    }

    #[test]
    fn overrides() {
        let config = from_env(env(&[
            ("PORT", "9000"),
            ("BASE_PATH", "/games/paros/"),
            ("WEB_DIR", "/srv/www"),
        ]))
        .unwrap();
        assert_eq!(config.addr.port(), 9000);
        assert_eq!(config.base.as_str(), "/games/paros");
        assert_eq!(config.world_dir, PathBuf::from("/srv/www/world"));
        let config = from_env(env(&[("WORLD_DIR", "/data/world")])).unwrap();
        assert_eq!(config.world_dir, PathBuf::from("/data/world"));
    }

    #[test]
    fn rejects_bad_values() {
        assert_eq!(
            from_env(env(&[("PORT", "http")])),
            Err(ConfigError::Port("http".into()))
        );
        assert!(from_env(env(&[("PORT", "0")])).is_err());
        for raw in [
            "", "/", "paros", "/a//b", "/..", "/{file}", "/a b", "/x/./y",
        ] {
            assert!(BasePath::parse(raw).is_err(), "{raw:?} accepted");
        }
    }
}
