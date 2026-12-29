//! Everything secret comes from one `SECRET_KEY`: a separate key per purpose, derived by HMAC.

use axum_extra::extract::cookie::Key;
use base64::{Engine, engine::general_purpose::URL_SAFE_NO_PAD};
use chacha20poly1305::aead::{Aead, KeyInit, OsRng};
use chacha20poly1305::{AeadCore, ChaCha20Poly1305, Nonce};
use hmac::{Hmac, Mac};
use rand::TryRngCore;
use sha2::{Digest, Sha256};

const NONCE: usize = 12;

#[derive(Clone)]
pub struct Secrets {
    /// Encrypts the short-lived cookie that remembers a sign-in in progress.
    pub cookies: Key,
    /// Signs run tickets.
    pub tickets: [u8; 32],
    tokens: ChaCha20Poly1305,
}

fn derive(secret: &str, purpose: &str) -> anyhow::Result<[u8; 32]> {
    let mac = <Hmac<Sha256> as Mac>::new_from_slice(secret.as_bytes())?;
    Ok(mac
        .chain_update(purpose.as_bytes())
        .finalize()
        .into_bytes()
        .into())
}

impl Secrets {
    pub fn new(secret: &str) -> anyhow::Result<Self> {
        Ok(Self {
            cookies: Key::from(
                &[
                    derive(secret, "cookie-signing")?,
                    derive(secret, "cookie-encryption")?,
                ]
                .concat(),
            ),
            tickets: derive(secret, "tickets")?,
            tokens: ChaCha20Poly1305::new(&derive(secret, "refresh-tokens")?.into()),
        })
    }

    pub fn encrypt(&self, token: &str) -> anyhow::Result<Vec<u8>> {
        let nonce = ChaCha20Poly1305::generate_nonce(&mut OsRng);
        let sealed = self
            .tokens
            .encrypt(&nonce, token.as_bytes())
            .map_err(|_| anyhow::anyhow!("encrypting a refresh token"))?;
        Ok([nonce.as_slice(), &sealed].concat())
    }

    /// `None` if it was encrypted with another `SECRET_KEY` or damaged.
    pub fn decrypt(&self, sealed: &[u8]) -> Option<String> {
        let (nonce, body) = sealed.split_at_checked(NONCE)?;
        self.tokens
            .decrypt(Nonce::from_slice(nonce), body)
            .ok()
            .and_then(|bytes| String::from_utf8(bytes).ok())
    }
}

/// A new session id for the cookie: 256 random bits.
pub fn session_id() -> anyhow::Result<String> {
    let mut bytes = [0_u8; 32];
    rand::rngs::OsRng.try_fill_bytes(&mut bytes)?;
    Ok(URL_SAFE_NO_PAD.encode(bytes))
}

/// What the database stores instead of the session id.
pub fn digest(session_id: &str) -> Vec<u8> {
    Sha256::digest(session_id.as_bytes()).to_vec()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tokens_survive_the_round_trip_and_nothing_else_does() {
        let secrets = Secrets::new(&"a".repeat(32)).unwrap();
        let sealed = secrets.encrypt("refresh-me").unwrap();
        assert_eq!(secrets.decrypt(&sealed).as_deref(), Some("refresh-me"));
        assert_ne!(sealed, secrets.encrypt("refresh-me").unwrap());
        let other = Secrets::new(&"b".repeat(32)).unwrap();
        assert_eq!(other.decrypt(&sealed), None);
        assert_eq!(secrets.decrypt(&sealed[1..]), None);
        assert_eq!(secrets.decrypt(&[]), None);
    }

    #[test]
    fn session_ids_are_long_and_never_repeat() {
        let (a, b) = (session_id().unwrap(), session_id().unwrap());
        assert_eq!(a.len(), 43);
        assert_ne!(a, b);
        assert_ne!(digest(&a), digest(&b));
    }
}
