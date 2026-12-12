//! A tiny, pure, deterministic RNG (`SplitMix64`).
//!
//! Every draw consumes the generator and returns the next one, so randomness flows through
//! state like any other value. Swap for `rand_chacha` if an experiment needs more.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize)]
pub struct Rng(u64);

impl Rng {
    pub const fn new(seed: u64) -> Self {
        Self(seed)
    }

    pub const fn next_u64(self) -> (u64, Self) {
        let state = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let z = (state ^ (state >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        let z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        (z ^ (z >> 31), Self(state))
    }

    /// Uniform in `[0, 1)`.
    pub fn next_f32(self) -> (f32, Self) {
        let (bits, next) = self.next_u64();
        ((bits >> 40) as f32 / (1_u64 << 24) as f32, next)
    }

    /// Uniform in `[lo, hi)`.
    pub fn range_f32(self, lo: f32, hi: f32) -> (f32, Self) {
        let (unit, next) = self.next_f32();
        (lo + unit * (hi - lo), next)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn same_seed_same_sequence() {
        let draw = |seed| {
            std::iter::successors(Some(Rng::new(seed).next_u64()), |(_, r)| Some(r.next_u64()))
                .take(5)
                .map(|(v, _)| v)
                .collect::<Vec<_>>()
        };
        assert_eq!(draw(42), draw(42));
        assert_ne!(draw(42), draw(43));
    }

    #[test]
    fn unit_range() {
        let values: Vec<f32> =
            std::iter::successors(Some(Rng::new(7).next_f32()), |(_, r)| Some(r.next_f32()))
                .take(1000)
                .map(|(v, _)| v)
                .collect();
        assert!(values.iter().all(|v| (0.0..1.0).contains(v)));
    }
}
