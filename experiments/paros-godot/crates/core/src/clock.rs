//! Fixed-timestep bookkeeping, as a pure function the shells call each frame.

/// How many fixed simulation steps to run this frame, and the leftover time to carry.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct FixedStep {
    pub steps: u32,
    pub carry: f32,
}

/// Spiral-of-death safe: at most `max_steps` per frame; excess time is dropped.
pub fn fixed_steps(carry: f32, frame_dt: f32, step: f32, max_steps: u32) -> FixedStep {
    let total = carry + frame_dt.clamp(0.0, step * max_steps as f32);
    let steps = ((total / step).floor() as u32).min(max_steps);
    FixedStep {
        steps,
        carry: (total - steps as f32 * step).max(0.0),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accumulates_partial_frames() {
        let a = fixed_steps(0.0, 0.01, 0.016, 5);
        let b = fixed_steps(a.carry, 0.01, 0.016, 5);
        assert_eq!((a.steps, b.steps), (0, 1));
    }

    #[test]
    fn caps_long_frames() {
        assert_eq!(fixed_steps(0.0, 10.0, 0.016, 5).steps, 5);
    }
}
