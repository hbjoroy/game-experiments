//! Start-up configuration from environment variables, read through a lookup function so parsing
//! stays pure and testable.
//!
//! | Variable | Default | Meaning |
//! |----------|---------|---------|
//! | `DATABASE_URL` | required | `postgres://user:password@host/database` |
//! | `SECRET_KEY` | required | 32 or more random characters; changing it signs everybody out within a day |
//! | `OIDC_ISSUER` | required | e.g. `https://identity.example/application/o/games/` |
//! | `OIDC_CLIENT_ID` | `games` | |
//! | `OIDC_CLIENT_SECRET` | none | only if the provider is set to a confidential client |
//! | `PUBLIC_URL` | `https://games.bjoroy.me` | origin the browser sees, without a path |
//! | `PORT` | `8080` | |
//! | `WEB_DIR` | `client/dist` | the built browser client |

use std::net::{Ipv4Addr, SocketAddr};
use std::path::PathBuf;

#[derive(Clone)]
pub struct Config {
    pub addr: SocketAddr,
    pub database_url: String,
    pub secret_key: String,
    pub public_url: String,
    pub web_dir: PathBuf,
    pub oidc: Oidc,
}

#[derive(Clone)]
pub struct Oidc {
    pub issuer: String,
    pub client_id: String,
    /// `None` for a public client, where PKCE alone protects the sign-in.
    pub client_secret: Option<String>,
}

#[derive(Debug, thiserror::Error, PartialEq, Eq)]
pub enum ConfigError {
    #[error("{0} must be set")]
    Missing(&'static str),
    #[error("SECRET_KEY must be at least 32 characters")]
    ShortSecret,
    #[error("PORT must be a number from 1 to 65535")]
    Port,
}

pub fn from_env(var: impl Fn(&str) -> Option<String>) -> Result<Config, ConfigError> {
    let value = |key: &str| {
        var(key)
            .map(|v| v.trim().to_owned())
            .filter(|v| !v.is_empty())
    };
    let required = |key: &'static str| value(key).ok_or(ConfigError::Missing(key));
    let secret_key = required("SECRET_KEY")?;
    if secret_key.len() < 32 {
        return Err(ConfigError::ShortSecret);
    }
    let port = value("PORT").map_or(Ok(8080), |raw| {
        raw.parse::<u16>()
            .ok()
            .filter(|p| *p != 0)
            .ok_or(ConfigError::Port)
    })?;
    Ok(Config {
        addr: SocketAddr::from((Ipv4Addr::UNSPECIFIED, port)),
        database_url: required("DATABASE_URL")?,
        secret_key,
        public_url: value("PUBLIC_URL")
            .unwrap_or_else(|| "https://games.bjoroy.me".to_owned())
            .trim_end_matches('/')
            .to_owned(),
        web_dir: value("WEB_DIR").map_or_else(|| PathBuf::from("client/dist"), PathBuf::from),
        oidc: Oidc {
            issuer: required("OIDC_ISSUER")?,
            client_id: value("OIDC_CLIENT_ID").unwrap_or_else(|| "games".to_owned()),
            client_secret: value("OIDC_CLIENT_SECRET"),
        },
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn read(without: &str, secret: &str) -> Result<Config, ConfigError> {
        from_env(|key| {
            (key != without)
                .then(|| match key {
                    "SECRET_KEY" => Some(secret.to_owned()),
                    "PUBLIC_URL" => Some("http://localhost:8090/".to_owned()),
                    "PORT" => Some("9000".to_owned()),
                    "DATABASE_URL" | "OIDC_ISSUER" => Some("x".to_owned()),
                    _ => None,
                })
                .flatten()
        })
    }

    #[test]
    fn reads_the_environment() {
        let config = read("", &"k".repeat(32)).ok().unwrap();
        assert_eq!(config.addr.port(), 9000);
        assert_eq!(config.public_url, "http://localhost:8090");
        assert_eq!(config.oidc.client_id, "games");
        assert_eq!(config.oidc.client_secret, None);
    }

    #[test]
    fn says_what_is_missing() {
        let error = |without, secret: &str| read(without, secret).err().unwrap();
        assert_eq!(error("", "short"), ConfigError::ShortSecret);
        for key in ["DATABASE_URL", "OIDC_ISSUER", "SECRET_KEY"] {
            assert_eq!(error(key, &"k".repeat(32)), ConfigError::Missing(key));
        }
    }
}
