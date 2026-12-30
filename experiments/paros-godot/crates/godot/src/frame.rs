//! Pure conversions between the rules' frame and Godot's.
//!
//! The rules use metres with `x` east, `y` north, `z` up. Godot (and glTF) use `x` east, `y` up,
//! `z` south. A heading, radians counter-clockwise from east, is the same angle about Godot's `y`.

#![forbid(unsafe_code)]

/// A point of the rules in Godot's axes.
pub const fn to_godot([x, y, z]: [f32; 3]) -> [f32; 3] {
    [x, z, -y]
}

/// Between the positions before and after the latest fixed step, for smooth motion at any
/// frame rate.
pub fn between(before: [f32; 3], after: [f32; 3], alpha: f32) -> [f32; 3] {
    std::array::from_fn(|i| before[i] + (after[i] - before[i]) * alpha)
}

/// The compass direction of a stick or WASD push (`right`, `forward`, each -1..=1) under a camera
/// whose view points along `yaw` (radians counter-clockwise from east).
pub fn steer(right: f32, forward: f32, yaw: f32) -> [f32; 2] {
    let (sin, cos) = yaw.sin_cos();
    let length = right.hypot(forward).max(1.0);
    [
        (cos * forward + sin * right) / length,
        (sin * forward - cos * right) / length,
    ]
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::f32::consts::FRAC_PI_2;

    fn near(a: [f32; 2], b: [f32; 2]) -> bool {
        a.iter().zip(b).all(|(x, y)| (x - y).abs() < 1e-6)
    }

    #[test]
    fn north_is_into_the_screen_and_up_is_up() {
        assert!(
            to_godot([1.0, 2.0, 3.0])
                .iter()
                .zip([1.0, 3.0, -2.0])
                .all(|(a, b)| (a - b).abs() < f32::EPSILON)
        );
    }

    #[test]
    fn forward_follows_the_camera() {
        assert!(near(steer(0.0, 1.0, 0.0), [1.0, 0.0]));
        assert!(near(steer(0.0, 1.0, FRAC_PI_2), [0.0, 1.0]));
        // Looking east, right is south.
        assert!(near(steer(1.0, 0.0, 0.0), [0.0, -1.0]));
    }

    #[test]
    fn a_diagonal_is_no_faster_than_straight_ahead() {
        let [x, y] = steer(1.0, 1.0, 0.7);
        assert!((x.hypot(y) - 1.0).abs() < 1e-6);
        // A gentle push stays gentle.
        let [x, y] = steer(0.0, 0.3, 0.7);
        assert!((x.hypot(y) - 0.3).abs() < 1e-6);
    }
}
