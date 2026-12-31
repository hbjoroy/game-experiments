//! The surveyed shore: quay lines and pier outlines (`seawalls` and `piers` in `world.json` and
//! `base.json`). The terrain raster is 2 m, so on its own a straight quay is a staircase; near a
//! quay line or a pier outline these decide land or water exactly, so the rules agree with the
//! client, which ends the ground on the same line and draws the piers from the same outlines.
//! `osm_to_world.py` (`shore_side`, `ground_at`) and the client (`render/shoreline.ts`) mirror it.

use glam::Vec2;
use serde::Deserialize;

use crate::geom;
use crate::world::{Index, build_index};

/// How far a quay line reaches over the raster: a cell is 2 m, so its corners are at most
/// 1.42 m from its centre, and the converter makes every cell centre within 14 m of a line agree
/// with it.
pub const SHORE_SNAP: f32 = 3.0;

/// Which side of a quay line a point is on. Each line keeps the land on its left and the water on
/// its right, like the OpenStreetMap coastline it may come from.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Side {
    Water,
    Land,
}

/// A pier in the file: an outline (the converter turns every pier into one).
#[derive(Debug, Clone, Deserialize)]
pub(crate) struct PierFile {
    shape: PierShape,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(tag = "kind")]
enum PierShape {
    Area {
        polygon: Vec<Vec2>,
    },
    /// Older files: a centre line and a width. Not used near the surveyed shore.
    Line {
        #[allow(dead_code)]
        points: Vec<Vec2>,
    },
}

/// One answer for a candidate segment: its distance and the side, or `None` when the nearest
/// point is the open end of a line (beyond it the line says nothing).
type Candidate = (f32, Option<Side>);

#[derive(Debug, Clone, PartialEq)]
pub struct Shore {
    quays: Vec<Vec<Vec2>>,
    /// (quay, first point) of every segment, in order; the index lists positions in this.
    segments: Vec<(usize, usize)>,
    segment_index: Index,
    piers: Vec<Vec<Vec2>>,
    pier_index: Index,
}

impl Default for Shore {
    fn default() -> Shore {
        Shore::new(Vec::new(), Vec::new())
    }
}

impl Shore {
    pub(crate) fn from_files(quays: Vec<Vec<Vec2>>, piers: Vec<PierFile>) -> Shore {
        Shore::new(
            quays,
            piers
                .into_iter()
                .filter_map(|p| match p.shape {
                    PierShape::Area { polygon } if polygon.len() >= 3 => Some(polygon),
                    PierShape::Area { .. } | PierShape::Line { .. } => None,
                })
                .collect(),
        )
    }

    pub fn new(quays: Vec<Vec<Vec2>>, piers: Vec<Vec<Vec2>>) -> Shore {
        let segments: Vec<(usize, usize)> = quays
            .iter()
            .enumerate()
            .flat_map(|(q, line)| (0..line.len().saturating_sub(1)).map(move |k| (q, k)))
            .collect();
        // build_index grows each box by its own margin (1.5 m); the rest of the reach here.
        let reach = Vec2::splat(SHORE_SNAP - 1.5);
        let segment_index = build_index(
            &segments
                .iter()
                .map(|&(q, k)| {
                    let (a, b) = (quays[q][k], quays[q][k + 1]);
                    (a.min(b) - reach, a.max(b) + reach)
                })
                .collect::<Vec<_>>(),
        );
        let pier_index = build_index(
            &piers
                .iter()
                .map(|p| {
                    p.iter()
                        .fold((Vec2::INFINITY, Vec2::NEG_INFINITY), |(lo, hi), &q| {
                            (lo.min(q), hi.max(q))
                        })
                })
                .collect::<Vec<_>>(),
        );
        Shore {
            quays,
            segments,
            segment_index,
            piers,
            pier_index,
        }
    }

    /// The quay lines (water on the right of each).
    pub fn quays(&self) -> &[Vec<Vec2>] {
        &self.quays
    }

    /// Whether `p` is on a pier or mole deck.
    pub fn on_pier(&self, p: Vec2) -> bool {
        self.pier_index
            .bucket(p)
            .into_iter()
            .flatten()
            .filter_map(|&i| self.piers.get(i))
            .any(|poly| geom::contains(poly, p))
    }

    /// The side of the nearest quay line within [`SHORE_SNAP`], with its distance; `None` with no
    /// line in reach, or when the nearest point is the open end of a line. At a corner the side
    /// is read against the mean of the two segments' normals, so a point off a convex corner is
    /// water and one in a concave corner land.
    pub fn side(&self, p: Vec2) -> Option<(f32, Side)> {
        let best = self
            .segment_index
            .bucket(p)
            .into_iter()
            .flatten()
            .filter_map(|&s| self.segments.get(s))
            .filter_map(|&(q, k)| self.candidate(q, k, p))
            .fold(None, |best: Option<Candidate>, c| match best {
                Some(b) if c.0 >= b.0 - 1e-6 => Some(b),
                _ => Some(c),
            })?;
        best.1.map(|side| (best.0, side))
    }

    fn candidate(&self, quay: usize, seg: usize, point: Vec2) -> Option<Candidate> {
        let line = self.quays.get(quay)?;
        let (start, end) = (*line.get(seg)?, *line.get(seg + 1)?);
        let along = end - start;
        let len2 = along.length_squared();
        if len2 < 1e-9 {
            return None;
        }
        let at = ((point - start).dot(along) / len2).clamp(0.0, 1.0);
        let dist = point.distance(start + along * at);
        if dist > SHORE_SNAP {
            return None;
        }
        let side = |water: bool| if water { Side::Water } else { Side::Land };
        if at > 0.0 && at < 1.0 {
            return Some((dist, Some(side(along.perp_dot(point - start) < 0.0))));
        }
        let vertex = if at <= 0.0 { seg } else { seg + 1 };
        // The open end of a line: beyond it the line says nothing.
        let (Some(before), Some(corner), Some(after)) = (
            vertex.checked_sub(1).and_then(|i| line.get(i)),
            line.get(vertex),
            line.get(vertex + 1),
        ) else {
            return Some((dist, None));
        };
        // Right normals of both segments, each of unit length, summed.
        let right = |u: Vec2| {
            let n = u.normalize_or_zero();
            Vec2::new(n.y, -n.x)
        };
        let normal = right(*corner - *before) + right(*after - *corner);
        Some((dist, Some(side((point - *corner).dot(normal) > 0.0))))
    }
}
