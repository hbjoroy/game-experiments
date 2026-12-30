//! Plane geometry on building footprints: containment and circle push-out.

use glam::Vec2;

/// Even-odd point-in-polygon test. `poly` is a closed ring without the repeated first point.
pub fn contains(poly: &[Vec2], p: Vec2) -> bool {
    edges(poly)
        .filter(|(a, b)| (a.y > p.y) != (b.y > p.y))
        .filter(|(a, b)| p.x < a.x + (p.y - a.y) * (b.x - a.x) / (b.y - a.y))
        .count()
        % 2
        == 1
}

/// Consecutive edges of a closed ring, including the closing edge.
pub fn edges(poly: &[Vec2]) -> impl Iterator<Item = (Vec2, Vec2)> + '_ {
    poly.iter()
        .copied()
        .zip(poly.iter().copied().cycle().skip(1))
}

/// Closest point to `p` on segment `a`–`b`.
pub fn closest_on_segment(a: Vec2, b: Vec2, p: Vec2) -> Vec2 {
    let ab = b - a;
    let t = ((p - a).dot(ab) / ab.length_squared().max(f32::EPSILON)).clamp(0.0, 1.0);
    a + ab * t
}

/// Closest point on the polygon's boundary to `p`.
pub fn closest_on_boundary(poly: &[Vec2], p: Vec2) -> Option<Vec2> {
    edges(poly)
        .map(|(a, b)| closest_on_segment(a, b, p))
        .min_by(|a, b| a.distance_squared(p).total_cmp(&b.distance_squared(p)))
}

/// How a circle overlaps a polygon: the minimal translation that separates them and the wall's
/// outward normal (pointing from the wall towards the circle).
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Contact {
    pub push: Vec2,
    pub normal: Vec2,
}

/// Separate a circle of `radius` at `p` from `poly`, if they overlap.
pub fn push_out(poly: &[Vec2], p: Vec2, radius: f32) -> Option<Contact> {
    let nearest = closest_on_boundary(poly, p)?;
    let offset = p - nearest;
    let distance = offset.length();
    let inside = contains(poly, p);
    match (inside, distance < radius) {
        (false, false) => None,
        (false, true) => {
            let normal = offset.try_normalize()?;
            Some(Contact {
                push: normal * (radius - distance),
                normal,
            })
        }
        (true, _) => {
            let normal = (-offset).try_normalize()?;
            Some(Contact {
                push: normal * (radius + distance),
                normal,
            })
        }
    }
}

/// Axis-aligned bounds of a point set: `(min, max)`.
pub fn bounds(points: &[Vec2]) -> (Vec2, Vec2) {
    points.iter().fold(
        (Vec2::splat(f32::INFINITY), Vec2::splat(f32::NEG_INFINITY)),
        |(lo, hi), &p| (lo.min(p), hi.max(p)),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn square() -> Vec<Vec2> {
        vec![
            Vec2::new(0.0, 0.0),
            Vec2::new(4.0, 0.0),
            Vec2::new(4.0, 4.0),
            Vec2::new(0.0, 4.0),
        ]
    }

    #[test]
    fn containment() {
        assert!(contains(&square(), Vec2::new(2.0, 2.0)));
        assert!(!contains(&square(), Vec2::new(5.0, 2.0)));
        assert!(!contains(&square(), Vec2::new(-0.1, 3.9)));
    }

    #[test]
    fn push_out_from_outside_points_away_from_wall() {
        let c = push_out(&square(), Vec2::new(4.2, 2.0), 0.5).unwrap();
        assert!((c.normal - Vec2::X).length() < 1e-5);
        assert!((c.push.x - 0.3).abs() < 1e-5);
    }

    #[test]
    fn push_out_from_inside_reaches_nearest_wall() {
        let c = push_out(&square(), Vec2::new(3.8, 2.0), 0.5).unwrap();
        let after = Vec2::new(3.8, 2.0) + c.push;
        assert!((after.x - 4.5).abs() < 1e-4, "{after}");
        assert!((c.normal - Vec2::X).length() < 1e-5);
    }

    #[test]
    fn no_contact_when_clear() {
        assert_eq!(push_out(&square(), Vec2::new(6.0, 2.0), 0.5), None);
    }
}
