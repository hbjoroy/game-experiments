//! A run ticket: proof of when a run started. The game asks for one when play begins and hands it
//! back with the score. Tickets are signed, so the server stores nothing until a score arrives,
//! and guests can play first and sign in afterwards.

use base64::{Engine, engine::general_purpose::URL_SAFE_NO_PAD};
use hmac::{Hmac, Mac};
use sha2::Sha256;
use uuid::Uuid;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Ticket {
    /// Also the id of the score, so sending the same run twice counts once.
    pub run: Uuid,
    pub game: String,
    pub started_ms: i64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, thiserror::Error)]
#[error("the run ticket is not valid")]
pub struct BadTicket;

fn mac(key: &[u8; 32], payload: &str) -> Option<Hmac<Sha256>> {
    <Hmac<Sha256> as Mac>::new_from_slice(key)
        .ok()
        .map(|mac| mac.chain_update(payload.as_bytes()))
}

impl Ticket {
    /// `<run>.<game>.<started>.<signature>`
    pub fn seal(&self, key: &[u8; 32]) -> Result<String, BadTicket> {
        let payload = format!("{}.{}.{}", self.run.simple(), self.game, self.started_ms);
        let signature = mac(key, &payload).ok_or(BadTicket)?.finalize().into_bytes();
        Ok(format!("{payload}.{}", URL_SAFE_NO_PAD.encode(signature)))
    }

    pub fn open(sealed: &str, key: &[u8; 32]) -> Result<Self, BadTicket> {
        let (payload, signature) = sealed.rsplit_once('.').ok_or(BadTicket)?;
        let signature = URL_SAFE_NO_PAD.decode(signature).map_err(|_| BadTicket)?;
        mac(key, payload)
            .ok_or(BadTicket)?
            .verify_slice(&signature)
            .map_err(|_| BadTicket)?;
        let [run, game, started] = payload
            .split('.')
            .collect::<Vec<_>>()
            .try_into()
            .map_err(|_| BadTicket)?;
        Ok(Self {
            run: Uuid::try_parse(run).map_err(|_| BadTicket)?,
            game: game.to_owned(),
            started_ms: started.parse().map_err(|_| BadTicket)?,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const KEY: [u8; 32] = [7; 32];

    fn ticket() -> Ticket {
        Ticket {
            run: Uuid::from_u128(42),
            game: "air-pocket".into(),
            started_ms: 1_766_000_000_000,
        }
    }

    #[test]
    fn opens_what_it_sealed() {
        let sealed = ticket().seal(&KEY).unwrap();
        assert_eq!(Ticket::open(&sealed, &KEY), Ok(ticket()));
    }

    #[test]
    fn refuses_anything_changed() {
        let sealed = ticket().seal(&KEY).unwrap();
        assert_eq!(Ticket::open(&sealed, &[8; 32]), Err(BadTicket));
        for forged in [
            sealed.replace("air-pocket", "arcweld"),
            sealed.replace("1766", "1666"),
            sealed.trim_end_matches(|c: char| c != '.').to_owned(),
            String::new(),
            "a.b.c.d".to_owned(),
        ] {
            assert_eq!(Ticket::open(&forged, &KEY), Err(BadTicket), "{forged}");
        }
    }
}
