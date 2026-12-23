use crate::rules::{index, position};
use glam::Vec2;
use serde::Serialize;
use std::f32::consts::TAU;

// How close a wire cell may be to the middle of an arm before the arm cuts it.
const ARM_WIDTH: f32 = 0.3;
const CURLED: f32 = 1.1;
const FLARE_PERIOD: f32 = 4.4;

/// Only the large storm decides which side of a cut stays open. Sparks can be trapped.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum Breed {
    Storm,
    Spark,
}

/// `arms` holds the tip of each tentacle, already cut short by sealed plates. The renderer
/// draws the same tips that the rules test, so an arm that looks clear of the wire is clear.
#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Storm {
    pub breed: Breed,
    pub pos: Vec2,
    pub velocity: Vec2,
    pub flare: f32,
    pub arms: Vec<Vec2>,
    #[serde(skip)]
    age: f32,
}

impl Storm {
    pub(crate) fn new(breed: Breed, pos: Vec2, velocity: Vec2) -> Self {
        Self {
            breed,
            pos,
            velocity,
            flare: 0.,
            arms: vec![],
            age: 0.,
        }
    }

    pub(crate) fn advance(self, floor: &[u8], level: usize, dt: f32) -> Self {
        let body = bounce(self, floor, dt);
        let age = body.age + dt;
        let flare = flare(age);
        Self {
            age,
            flare,
            arms: arms(body.breed, body.pos, age, flare, level, floor),
            ..body
        }
    }

    pub(crate) fn touches(&self, cell: usize) -> bool {
        let point = position(cell);
        let radius = match self.breed {
            Breed::Storm => 0.94,
            Breed::Spark => 0.75,
        };
        self.pos.distance_squared(point) <= radius * radius
            || self
                .arms
                .iter()
                .any(|&tip| segment_distance(self.pos, tip, point) <= ARM_WIDTH)
    }
}

/// The longest an arm gets on a deck, when fully fanned out.
pub(crate) fn reach(breed: Breed, level: usize) -> f32 {
    let scale = match breed {
        Breed::Storm => 1.,
        Breed::Spark => 0.72,
    };
    scale * (1.25 + 0.25 * level.saturating_sub(1) as f32)
}

// Curled for most of each period. Then the arms ease out, hold, and ease back in.
fn flare(age: f32) -> f32 {
    let t = age.rem_euclid(FLARE_PERIOD);
    let ramp = ((t - 2.) / 0.7).min((FLARE_PERIOD - t) / 0.6);
    let x = ramp.clamp(0., 1.);
    x * x * (3. - 2. * x)
}

fn arms(breed: Breed, pos: Vec2, age: f32, flare: f32, level: usize, floor: &[u8]) -> Vec<Vec2> {
    let longest = reach(breed, level);
    let (count, spin, curled) = match breed {
        Breed::Storm => (5 + level.saturating_sub(1) / 2, 0.9, CURLED),
        Breed::Spark => (3 + level / 3, -1.3, CURLED * 0.72),
    };
    let length = curled + (longest - curled).max(0.) * flare;
    (0..count)
        .map(|i| {
            let direction = Vec2::from_angle(age * spin + TAU * i as f32 / count as f32);
            grow(pos, direction, length, floor)
        })
        .collect()
}

// Walk outwards in steps shorter than a cell and stop on the first sealed plate. The rim
// is always solid, so a sample can never leave the deck.
fn grow(pos: Vec2, direction: Vec2, length: f32, floor: &[u8]) -> Vec2 {
    const STEP: f32 = 0.2;
    let samples = (length / STEP).ceil() as usize;
    (1..=samples)
        .map(|i| pos + direction * (i as f32 * STEP).min(length))
        .find(|&point| floor[index(point)] != 0)
        .unwrap_or(pos + direction * length)
}

fn segment_distance(from: Vec2, to: Vec2, point: Vec2) -> f32 {
    let along = to - from;
    let t = (point - from).dot(along) / along.length_squared().max(f32::EPSILON);
    point.distance(from + along * t.clamp(0., 1.))
}

// Axis-separated steps are smaller than a cell. Even a diagonal bounce cannot
// leak through a welded corner.
fn bounce(storm: Storm, floor: &[u8], dt: f32) -> Storm {
    [Vec2::X, Vec2::Y].into_iter().fold(storm, |body, axis| {
        let along = body.velocity * axis;
        let pos = body.pos + along * dt;
        if floor[index(pos)] == 0 {
            Storm { pos, ..body }
        } else {
            Storm {
                velocity: body.velocity - 2. * along,
                ..body
            }
        }
    })
}
