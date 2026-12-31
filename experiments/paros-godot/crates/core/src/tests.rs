//! Rule tests on a tiny hand-made world, plus sanity checks on the real Parikia data.

use std::collections::BTreeMap;

use glam::{Vec2, Vec3Swizzles};
use proptest::prelude::*;
use serde_json::{Value, json};

use crate::movement::{RADIUS, STEP_UP, SWIM_Z, WALK_SPEED};
use crate::{
    Activity, BarrierKind, ChunkId, Contact, Cover, Effect, Event, Explore, Familiarity, Ground,
    Motion, Pace, PersonId, Phase, PlaceId, QUAY_LEVEL, SEA_LEVEL, State, TreeKind, VehicleKind,
    World, WorldError, init, start, update, update_all,
};
use crate::{Berth, BoatKind, CRADLE, RoofPartKind};

const DT: f32 = 1.0 / 60.0;

/// Height of the test world's hill: flat (0 m) north of y = -25, rising 0.3 m per metre southwards.
fn hill(y: f32) -> f32 {
    (-25.0 - y).max(0.0) * 0.3
}

/// 100 × 100 m: land west of x = 30, sea east of it, a hill in the south.
/// The hill is scrub, grass and pine wood (west to east); a beach sits on the northern shore. A
/// courtyard (x -50..-46) and a garden (x -46..-42) lie at y 30..34 in the west.
/// A: house 0..6 × 0..6, 3.55 m. B: garden wall 10..12 × 0..6, 1.2 m. C: house 0..6 × 8..14.
/// A pine stands at (-15, 8), an olive at (-30, 8). A car is parked at (18, 20) facing east, a
/// van at (18, 30) facing north and a scooter at (24, 30) facing east. A 2 m hedge runs along
/// x = -20 from y = 12 to 24, a 1 m garden wall along y = 40 from x = 0 to 12, and a kerb along
/// x = -10 from y = -10 to -2. D: a house -48..-36 × -12..-2, 6 m, with a roof terrace: a 0.3 m
/// parapet 0.95 m high all round and a rooftop room -46..-40 × -6..-3 standing 2.6 m. A Norfolk
/// pine stands at (-30, 18). A varka floats at (40, -10) bow east, a 13 m yacht at (40, 10) bow
/// north, and a caique is hauled out on land at (-30, 46).
pub(crate) fn test_world() -> World {
    World::from_json(&test_world_json()).expect("test world parses")
}

fn test_world_json() -> String {
    let rows: Vec<String> = (0..50)
        .map(|r| match r {
            0..10 => "[3,20,4,10,6,10,0,10]",
            40..42 => "[9,2,10,2,1,36,0,10]",
            45..50 => "[1,35,5,5,0,10]",
            _ => "[1,40,0,10]",
        })
        .map(str::to_string)
        .collect();
    // 21 × 21 nodes, 5 m apart, centimetres above -50 m.
    let heights: Vec<u8> = (0..21)
        .flat_map(|j| (0..21).map(move |_| hill(-50.0 + 5.0 * j as f32)))
        .flat_map(|h| (((h + 50.0) * 100.0).round() as u16).to_le_bytes())
        .collect();
    let elevation = crate::world::base64_encode(&heights);
    format!(
        r#"{{
        "bounds": {{ "min": [-50, -50], "max": [50, 50] }},
        "terrain": {{ "cell": 2, "origin": [-50, -50], "cols": 50, "rows": 50, "runs": [{}] }},
        "elevation": {{ "cell": 5, "origin": [-50, -50], "cols": 21, "rows": 21, "offset": -50, "scale": 0.01,
          "data": "{elevation}" }},
        "buildings": [
          {{ "id": 1, "kind": "House", "top": 3.55, "footprint": [[0,0],[6,0],[6,6],[0,6]] }},
          {{ "id": 2, "kind": "House", "top": 1.2, "footprint": [[10,0],[12,0],[12,6],[10,6]] }},
          {{ "id": 3, "kind": "House", "top": 3.55, "footprint": [[0,8],[6,8],[6,14],[0,14]] }},
          {{ "id": 4, "kind": "House", "top": 6.0, "footprint": [[-48,-12],[-36,-12],[-36,-2],[-48,-2]],
            "parts": [
              {{ "kind": "Parapet", "top": 6.95, "footprint": [[-48,-12],[-36,-12],[-36,-11.7],[-48,-11.7]] }},
              {{ "kind": "Parapet", "top": 6.95, "footprint": [[-36.3,-12],[-36,-12],[-36,-2],[-36.3,-2]] }},
              {{ "kind": "Parapet", "top": 6.95, "footprint": [[-48,-2.3],[-36,-2.3],[-36,-2],[-48,-2]] }},
              {{ "kind": "Parapet", "top": 6.95, "footprint": [[-48,-12],[-47.7,-12],[-47.7,-2],[-48,-2]] }},
              {{ "kind": "Rooftop", "top": 8.6, "footprint": [[-46,-6],[-40,-6],[-40,-3],[-46,-3]] }}
            ] }}
        ],
        "trees": [
          {{ "kind": "Pine", "pos": [-15, 8], "trunk": 0.25 }},
          {{ "kind": "Olive", "pos": [-30, 8], "trunk": 0.3 }},
          {{ "kind": "Palm", "pos": [-40, 8], "trunk": 0.24 }},
          {{ "kind": "Tamarisk", "pos": [-40, 20], "trunk": 0.2 }},
          {{ "kind": "Broadleaf", "pos": [-25, 30], "trunk": 0.5 }},
          {{ "kind": "Araucaria", "pos": [-30, 18], "trunk": 0.35, "height": 21 }}
        ],
        "boats": [
          {{ "id": "varka", "kind": "Varka", "berth": "Afloat", "pos": [40, -10], "heading": 0, "length": 5.5 }},
          {{ "id": "yacht", "kind": "Yacht", "berth": "Afloat", "pos": [40, 10], "heading": 1.5707964, "length": 13 }},
          {{ "id": "hauled", "kind": "Caique", "berth": "Ashore", "pos": [-30, 46], "heading": 0, "length": 9 }}
        ],
        "vehicles": [
          {{ "id": "car", "kind": "Car", "pos": [18, 20], "heading": 0 }},
          {{ "id": "van", "kind": "Van", "pos": [18, 30], "heading": 1.5707964 }},
          {{ "id": "scooter", "kind": "Scooter", "pos": [24, 30], "heading": 0 }}
        ],
        "barriers": [
          {{ "id": "hedge", "kind": "Hedge", "height": 2.0, "points": [[-20, 12], [-20, 24]] }},
          {{ "id": "wall", "kind": "Wall", "height": 1.0, "points": [[0, 40], [12, 40]] }},
          {{ "id": "kerb", "kind": "Kerb", "height": 0.2, "points": [[-10, -10], [-10, -2]] }}
        ],
        "places": [ {{ "id": "plaza", "name": "Plaza", "pos": [-20, -20], "radius": 5 }} ],
        "people": [ {{ "id": "ana", "name": "Ana", "pos": [-10, 0], "facing": 0,
          "lines": {{ "stranger": ["a", "b"], "acquainted": ["c"], "friend": ["d"] }} }} ],
        "spawn": {{ "pos": [-5, 3], "facing": 0 }}
      }}"#,
        rows.join(",")
    )
}

const WORLD_JSON: &str = include_str!("../../../assets/source/world.json");

pub(crate) fn real_world() -> World {
    World::from_json(WORLD_JSON).expect("world.json parses")
}

pub(crate) fn exploring_at(world: &World, x: f32, y: f32, z: f32) -> State {
    let (state, _) = update(world, init(1), Event::Start);
    map_explore(state, |e| Explore {
        player: crate::Player {
            pos: glam::Vec3::new(x, y, z),
            ..e.player
        },
        ..e
    })
}

pub(crate) fn map_explore(state: State, f: impl FnOnce(Explore) -> Explore) -> State {
    match state.phase {
        Phase::Exploring(e) => State {
            phase: Phase::Exploring(f(e)),
            ..state
        },
        Phase::Title => state,
    }
}

pub(crate) fn explore(state: &State) -> &Explore {
    match &state.phase {
        Phase::Exploring(e) => e,
        Phase::Title => panic!("not exploring"),
    }
}

/// Hold a movement for `seconds`, returning the final state and every effect.
fn hold(world: &World, state: State, dir: Vec2, pace: Pace, seconds: f32) -> (State, Vec<Effect>) {
    let steps = (seconds / DT) as usize;
    let events = std::iter::once(Event::Move {
        x: dir.x,
        y: dir.y,
        pace,
    })
    .chain(std::iter::repeat_n(Event::Tick { dt: DT }, steps));
    update_all(world, state, events)
}

/// Like [`hold`], but returns the player after every tick.
fn trace(
    world: &World,
    state: State,
    dir: Vec2,
    pace: Pace,
    seconds: f32,
) -> (Vec<crate::Player>, Vec<Effect>) {
    let (state, _) = update(
        world,
        state,
        Event::Move {
            x: dir.x,
            y: dir.y,
            pace,
        },
    );
    let steps = (seconds / DT) as usize;
    let (_, path, effects) = (0..steps).fold(
        (state, Vec::new(), Vec::new()),
        |(state, path, effects), _| {
            let (state, new) = update(world, state, Event::Tick { dt: DT });
            let player = explore(&state).player;
            (
                state,
                path.into_iter().chain([player]).collect(),
                effects.into_iter().chain(new).collect(),
            )
        },
    );
    (path, effects)
}

fn tree_of(world: &World, kind: TreeKind) -> crate::Tree {
    *world
        .trees()
        .find(|t| t.kind == kind)
        .expect("test world has one of each tree")
}

fn vehicle_of(world: &World, kind: VehicleKind) -> crate::Vehicle {
    world
        .vehicles()
        .find(|v| v.kind == kind)
        .cloned()
        .expect("test world has one of each vehicle")
}

pub(crate) fn inside_any_wall(world: &World, p: glam::Vec3) -> bool {
    let in_building = world
        .buildings()
        .any(|b| b.top > p.z + STEP_UP && crate::geom::contains(&b.footprint, p.xy()));
    let in_vehicle = world.vehicles().any(|v| {
        world.vehicle_top(v) > p.z + STEP_UP && crate::geom::contains(&v.footprint, p.xy())
    });
    let in_barrier = world.barrier_pieces().any(|b| {
        b.contact() == Contact::Solid
            && world.barrier_top(b) > p.z + STEP_UP
            && crate::geom::contains(&b.footprint, p.xy())
    });
    let in_part = world.buildings().any(|b| {
        b.parts
            .iter()
            .any(|r| r.top > p.z + STEP_UP && crate::geom::contains(&r.footprint, p.xy()))
    });
    let in_boat = world
        .boats()
        .any(|b| world.boat_top(b) > p.z + STEP_UP && crate::geom::contains(&b.footprint, p.xy()));
    let ground = world.land_height(p.xy());
    let in_trunk = world.trees().any(|t| {
        p.z < ground + t.trunk_height() && p.xy().distance(t.pos) < RADIUS + t.trunk - 0.02
    });
    in_building || in_vehicle || in_barrier || in_trunk || in_part || in_boat
}

// --- phases --------------------------------------------------------------------------------

#[test]
fn title_waits_for_start() {
    let world = test_world();
    let (state, effects) = update_all(
        &world,
        init(3),
        [Event::Tick { dt: DT }, Event::Jump, Event::Interact],
    );
    assert_eq!(state.phase, Phase::Title);
    assert_eq!(effects, vec![]);
    let (state, effects) = update(&world, state, Event::Start);
    assert_eq!(effects, vec![Effect::Started]);
    assert_eq!(explore(&state).player.pos.xy(), Vec2::new(-5.0, 3.0));
}

// --- movement ------------------------------------------------------------------------------

#[test]
fn walls_stop_a_jog() {
    let world = test_world();
    let state = exploring_at(&world, -3.0, 3.0, 0.0);
    let (state, _) = hold(&world, state, Vec2::X, Pace::Run, 3.0);
    let p = explore(&state).player;
    assert!(
        matches!(p.motion, Motion::Grounded { .. }),
        "{:?}",
        p.motion
    );
    assert!(
        (p.pos.x - (0.0 - RADIUS)).abs() < 0.05,
        "stopped at the wall: {}",
        p.pos
    );
    assert_eq!(p.pos.z, 0.0);
}

#[test]
fn sprinting_at_a_wall_climbs_onto_the_roof() {
    let world = test_world();
    let state = exploring_at(&world, -3.0, 3.0, 0.0);
    let (path, effects) = trace(&world, state, Vec2::X, Pace::Sprint, 4.0);
    assert!(effects.contains(&Effect::StartedClimbing));
    assert!(
        path.iter()
            .any(|p| matches!(p.motion, Motion::Grounded { .. }) && (p.pos.z - 3.55).abs() < 1e-4),
        "never stood on the roof"
    );
}

#[test]
fn low_walls_are_vaulted_at_a_jog() {
    let world = test_world();
    let state = exploring_at(&world, 8.0, 3.0, 0.0);
    let (path, _) = trace(&world, state, Vec2::X, Pace::Run, 2.0);
    assert!(
        path.iter()
            .any(|p| matches!(p.motion, Motion::Mantling { .. })),
        "vaulted"
    );
    assert!(
        path.last().is_some_and(|p| p.pos.x > 12.0),
        "got past the wall"
    );
}

#[test]
fn sprinting_off_a_roof_leaps_the_alley() {
    let world = test_world();
    // On roof A, running north across the 2 m gap to roof C.
    let state = exploring_at(&world, 3.0, 1.0, 3.55);
    let (state, effects) = hold(&world, state, Vec2::Y, Pace::Sprint, 1.6);
    let p = explore(&state).player;
    assert!(effects.contains(&Effect::Jumped), "auto-leap: {effects:?}");
    assert!(p.pos.y > 8.0, "made it across: {}", p.pos);
    assert!((p.pos.z - 3.55).abs() < 1e-4, "landed on roof C: {}", p.pos);
}

#[test]
fn jumping_lands_again() {
    let world = test_world();
    let state = exploring_at(&world, -20.0, 0.0, 0.0);
    let (state, effects) = update_all(
        &world,
        state,
        std::iter::once(Event::Jump).chain(std::iter::repeat_n(Event::Tick { dt: DT }, 90)),
    );
    assert_eq!(effects.first(), Some(&Effect::Jumped));
    assert!(effects.iter().any(|e| matches!(e, Effect::Landed { .. })));
    assert_eq!(explore(&state).player.pos.z, 0.0);
}

#[test]
fn the_sea_is_for_swimming_and_the_quay_climbs_out() {
    let world = test_world();
    let state = exploring_at(&world, 28.0, -20.0, 0.0);
    let (state, effects) = hold(&world, state, Vec2::X, Pace::Run, 2.0);
    assert!(effects.contains(&Effect::Splashed));
    let p = explore(&state).player;
    assert_eq!(p.motion, Motion::Swimming);
    assert_eq!(world.ground_at(p.pos.xy()), Ground::Sea);
    assert_eq!(p.pos.z, SWIM_Z);
    let (state, _) = hold(&world, state, -Vec2::X, Pace::Run, 6.0);
    let p = explore(&state).player;
    assert!(
        matches!(p.motion, Motion::Grounded { .. }),
        "{:?}",
        p.motion
    );
    assert_eq!(p.pos.z, 0.0);
}

#[test]
fn teleporting_onto_a_roof_lands_on_it() {
    let world = test_world();
    let state = exploring_at(&world, -20.0, 0.0, 0.0);
    let (state, _) = update(
        &world,
        state,
        Event::Teleport {
            x: 3.0,
            y: 3.0,
            below: None,
        },
    );
    let (state, _) = update_all(
        &world,
        state,
        std::iter::repeat_n(Event::Tick { dt: DT }, 60),
    );
    let p = explore(&state).player;
    assert!(matches!(p.motion, Motion::Grounded { .. }));
    assert!((p.pos.z - 3.55).abs() < 1e-4, "{}", p.pos);
}

// --- topography ---------------------------------------------------------------------------

#[test]
fn tree_trunks_are_solid_and_you_slip_round_them() {
    let world = test_world();
    let pine = tree_of(&world, TreeKind::Pine);
    let state = exploring_at(&world, -22.0, 8.1, 0.0);
    let (path, _) = trace(&world, state, Vec2::X, Pace::Run, 3.0);
    let closest = path
        .iter()
        .map(|p| p.pos.xy().distance(pine.pos))
        .fold(f32::INFINITY, f32::min);
    assert!(
        closest >= RADIUS + pine.trunk - 0.01,
        "went through the trunk ({closest})"
    );
    let end = path.last().expect("ticks ran").pos;
    assert!(end.x > pine.pos.x + 2.0, "stuck behind the tree at {end}");
}

#[test]
fn you_can_jump_over_an_olive_trunk_but_not_a_pine() {
    let world = test_world();
    let olive = tree_of(&world, TreeKind::Olive);
    let pine = tree_of(&world, TreeKind::Pine);
    let blocked = |tree: crate::Tree, z: f32| {
        let state = exploring_at(&world, tree.pos.x, tree.pos.y + 0.1, z);
        let (state, _) = update(&world, state, Event::Tick { dt: DT });
        explore(&state).player.pos.xy().distance(tree.pos) > 0.2
    };
    assert!(blocked(olive, 0.0), "olive trunk at the ground");
    assert!(!blocked(olive, 2.0), "above the olive trunk");
    assert!(blocked(pine, 2.0), "pine trunk is tall");
}

#[test]
fn palms_are_tall_and_tamarisks_low() {
    let world = test_world();
    let palm = tree_of(&world, TreeKind::Palm);
    let tamarisk = tree_of(&world, TreeKind::Tamarisk);
    assert_eq!(
        (palm.kind, tamarisk.kind),
        (TreeKind::Palm, TreeKind::Tamarisk)
    );
    let blocked = |tree: crate::Tree, z: f32| {
        let state = exploring_at(&world, tree.pos.x, tree.pos.y + 0.1, z);
        let (state, _) = update(&world, state, Event::Tick { dt: DT });
        explore(&state).player.pos.xy().distance(tree.pos) > 0.2
    };
    assert!(blocked(palm, 4.0), "a palm trunk is a tall bare pole");
    assert!(blocked(tamarisk, 0.0), "tamarisk trunk at the ground");
    assert!(
        !blocked(tamarisk, 2.0),
        "above the tamarisk trunk, in its feathery crown"
    );
}

// --- the Norfolk pine, boats, roof terraces ----------------------------------------------------

#[test]
fn the_norfolk_pine_has_a_tall_bare_trunk() {
    let world = test_world();
    let pine = tree_of(&world, TreeKind::Araucaria);
    assert_eq!(pine.trunk_height(), 4.0);
    let blocked = |z: f32| {
        let state = exploring_at(&world, pine.pos.x, pine.pos.y + 0.1, z);
        let (state, _) = update(&world, state, Event::Tick { dt: DT });
        explore(&state).player.pos.xy().distance(pine.pos) > 0.2
    };
    assert!(blocked(0.0), "trunk at the ground");
    assert!(blocked(3.0), "still bare trunk at 3 m");
    assert!(!blocked(4.5), "in the lowest whorl");
}

fn boat_of(world: &World, id: &str) -> crate::Boat {
    world
        .boats()
        .find(|b| b.id == id)
        .cloned()
        .expect("test world has the boat")
}

#[test]
fn a_boat_hull_is_pointed_at_the_bow_and_sized_by_its_kind() {
    let world = test_world();
    let varka = boat_of(&world, "varka");
    assert_eq!((varka.kind, varka.berth), (BoatKind::Varka, Berth::Afloat));
    let (min, max) = varka.bounds();
    assert!(
        (max.x - min.x - 5.5).abs() < 1e-3,
        "length {}",
        max.x - min.x
    );
    assert!((max.y - min.y - 2.0).abs() < 1e-3, "beam {}", max.y - min.y);
    assert!(
        (varka.footprint[0] - Vec2::new(42.75, -10.0)).length() < 1e-4,
        "bow"
    );
    // A 13 m yacht is the yacht's reference hull; turned north, its bow points north.
    let yacht = boat_of(&world, "yacht");
    assert!((yacht.scale() - 1.0).abs() < 1e-6);
    assert!((yacht.footprint[0] - Vec2::new(40.0, 16.5)).length() < 1e-3);
}

#[test]
fn you_can_stand_on_a_boat_deck_at_its_freeboard() {
    let world = test_world();
    let varka = boat_of(&world, "varka");
    let deck = world.boat_top(&varka);
    assert!((deck - (SEA_LEVEL + 0.6)).abs() < 1e-4, "deck at {deck}");
    let state = exploring_at(&world, varka.pos.x, varka.pos.y, 2.0);
    let (state, _) = hold(&world, state, Vec2::ZERO, Pace::Walk, 1.0);
    let p = explore(&state).player;
    assert!(
        matches!(p.motion, Motion::Grounded { .. }),
        "{:?}",
        p.motion
    );
    assert!((p.pos.z - deck).abs() < 1e-4, "{}", p.pos);
}

#[test]
fn a_swimmer_is_pushed_round_a_hull() {
    let world = test_world();
    let varka = boat_of(&world, "varka");
    let state = exploring_at(&world, 40.0, -14.0, 0.0);
    let state = map_explore(state, |e| Explore {
        player: crate::Player {
            pos: glam::Vec3::new(40.0, -14.0, SWIM_Z),
            motion: Motion::Swimming,
            ..e.player
        },
        ..e
    });
    let (path, _) = trace(&world, state, Vec2::Y, Pace::Run, 4.0);
    assert!(
        path.iter()
            .all(|p| !crate::geom::contains(&varka.footprint, p.pos.xy())),
        "swam through the hull"
    );
}

#[test]
fn a_hauled_out_boat_stands_on_its_cradle() {
    let world = test_world();
    let caique = boat_of(&world, "hauled");
    assert_eq!(caique.berth, Berth::Ashore);
    let hull = BoatKind::Caique.hull();
    let expected = world.land_height(caique.pos) + CRADLE + hull.draft + hull.deck;
    assert!((world.boat_top(&caique) - expected).abs() < 1e-4);
    // Too high to vault at a jog: walking into its side stops you.
    let state = exploring_at(&world, -30.0, 43.0, 0.0);
    let (state, _) = hold(&world, state, Vec2::Y, Pace::Walk, 3.0);
    let p = explore(&state).player;
    assert!(
        !crate::geom::contains(&caique.footprint, p.pos.xy()),
        "{}",
        p.pos
    );
}

#[test]
fn a_roof_terrace_parapet_keeps_a_walker_in_and_a_runner_hops_onto_it() {
    let world = test_world();
    let home = world.buildings().find(|b| b.id == 4).expect("house D");
    assert_eq!(
        home.parts
            .iter()
            .filter(|p| p.kind == RoofPartKind::Parapet)
            .count(),
        4
    );
    // Walking west across the terrace stops at the parapet's inner face.
    let state = exploring_at(&world, -38.0, -9.0, 6.0);
    let (state, _) = hold(&world, state, -Vec2::X, Pace::Walk, 8.0);
    let p = explore(&state).player;
    assert!(
        (p.pos.z - 6.0).abs() < 1e-4,
        "still on the terrace: {}",
        p.pos
    );
    assert!(
        p.pos.x > -47.7 + RADIUS - 0.02,
        "walked through the parapet: {}",
        p.pos
    );
    // Jogging at it, you hop up onto its top.
    let state = exploring_at(&world, -38.0, -9.0, 6.0);
    let (path, _) = trace(&world, state, -Vec2::X, Pace::Run, 4.0);
    assert!(
        path.iter()
            .any(|p| matches!(p.motion, Motion::Grounded { .. }) && (p.pos.z - 6.95).abs() < 1e-3),
        "never stood on the parapet"
    );
}

#[test]
fn a_rooftop_room_is_solid_and_climbed_from_the_terrace() {
    let world = test_world();
    assert_eq!(
        world.roof_under(Vec2::new(-43.0, -4.5), f32::MAX),
        Some(8.6)
    );
    let state = exploring_at(&world, -43.0, -9.0, 6.0);
    let (path, effects) = trace(&world, state, Vec2::Y, Pace::Sprint, 4.0);
    assert!(effects.contains(&Effect::StartedClimbing));
    assert!(
        path.iter()
            .any(|p| matches!(p.motion, Motion::Grounded { .. }) && (p.pos.z - 8.6).abs() < 1e-3),
        "never stood on the studio's roof"
    );
}

#[test]
fn climbing_the_street_wall_of_a_terrace_house_gets_you_onto_the_terrace() {
    let world = test_world();
    // Sprint at the south facade (y = -12) from the street.
    let state = exploring_at(&world, -42.0, -15.0, 0.0);
    let (path, effects) = trace(&world, state, Vec2::Y, Pace::Sprint, 6.0);
    assert!(effects.contains(&Effect::StartedClimbing));
    assert!(
        path.iter()
            .any(|p| matches!(p.motion, Motion::Grounded { .. })
                && (p.pos.z - 6.0).abs() < 1e-3
                && (-11.7..-2.3).contains(&p.pos.y)),
        "never stood on the terrace floor"
    );
}

// --- parked vehicles -------------------------------------------------------------------------

#[test]
fn walking_into_a_parked_car_stops_you() {
    let world = test_world();
    let car = vehicle_of(&world, VehicleKind::Car);
    // From the south, walking north into its flank (1.78 m wide, so its side is at y = 19.11).
    let state = exploring_at(&world, 18.0, 16.0, 0.0);
    let (path, _) = trace(&world, state, Vec2::Y, Pace::Walk, 4.0);
    let side = car.pos.y - VehicleKind::Car.size().y / 2.0;
    assert!(
        path.iter().all(|p| p.pos.y <= side - RADIUS + 0.02),
        "walked into the car"
    );
    let end = path.last().expect("ticks ran").pos;
    assert!((end.y - (side - RADIUS)).abs() < 0.05, "stopped at {end}");
    assert_eq!(end.z, 0.0, "still on the ground");
    // And from the front: the bonnet is solid too.
    let state = exploring_at(&world, 24.0, 20.0, 0.0);
    let (state, _) = hold(&world, state, -Vec2::X, Pace::Walk, 4.0);
    let p = explore(&state).player;
    assert!(
        (p.pos.x - (car.pos.x + 2.1 + RADIUS)).abs() < 0.05,
        "stopped at the bonnet: {}",
        p.pos
    );
}

#[test]
fn you_can_vault_onto_a_car_and_stand_on_its_roof() {
    let world = test_world();
    let car = vehicle_of(&world, VehicleKind::Car);
    let roof = world.vehicle_top(&car);
    assert!((roof - 1.5).abs() < 1e-4, "roof at {roof}");
    assert_eq!(world.roof_under(car.pos, f32::MAX), Some(roof));
    // Jogging at its flank vaults onto the roof (it is lower than VAULT_HEIGHT).
    let state = exploring_at(&world, 18.0, 16.0, 0.0);
    let (path, _) = trace(&world, state, Vec2::Y, Pace::Run, 2.0);
    assert!(
        path.iter()
            .any(|p| matches!(p.motion, Motion::Mantling { .. })),
        "vaulted"
    );
    let on_roof = path
        .iter()
        .find(|p| matches!(p.motion, Motion::Grounded { .. }) && (p.pos.z - roof).abs() < 1e-4);
    assert!(on_roof.is_some(), "never stood on the roof");
    // Teleported onto it, you stay up there.
    let state = exploring_at(&world, car.pos.x, car.pos.y, roof);
    let (state, _) = hold(&world, state, Vec2::ZERO, Pace::Walk, 1.0);
    let p = explore(&state).player;
    assert!(matches!(p.motion, Motion::Grounded { .. }));
    assert!((p.pos.z - roof).abs() < 1e-4, "{}", p.pos);
}

#[test]
fn a_van_is_climbed_not_vaulted() {
    let world = test_world();
    let van = vehicle_of(&world, VehicleKind::Van);
    let roof = world.vehicle_top(&van);
    assert!(roof > crate::movement::VAULT_HEIGHT);
    // Facing north, so its flank is at x = 18 - 0.93: jogging east only bumps into it.
    let state = exploring_at(&world, 14.0, 30.0, 0.0);
    let (jog, _) = trace(&world, state.clone(), Vec2::X, Pace::Run, 2.0);
    assert!(jog.iter().all(|p| p.pos.z < 0.01), "a jog does not get up");
    let (sprint, effects) = trace(&world, state, Vec2::X, Pace::Sprint, 3.0);
    assert!(effects.contains(&Effect::StartedClimbing));
    assert!(
        sprint
            .iter()
            .any(|p| matches!(p.motion, Motion::Grounded { .. }) && (p.pos.z - roof).abs() < 1e-4),
        "never stood on the van"
    );
}

#[test]
fn a_scooter_is_small() {
    let world = test_world();
    let scooter = vehicle_of(&world, VehicleKind::Scooter);
    let size = VehicleKind::Scooter.size();
    assert!(size.x * size.y < 1.5, "footprint {size}");
    assert!(size.z < crate::movement::VAULT_HEIGHT);
    // Solid where it stands...
    let state = exploring_at(&world, scooter.pos.x - 2.0, scooter.pos.y, 0.0);
    let (state, _) = hold(&world, state, Vec2::X, Pace::Walk, 3.0);
    let p = explore(&state).player;
    assert!(
        p.pos.x < scooter.pos.x - size.x / 2.0,
        "walked into it: {}",
        p.pos
    );
    // ...but a metre to its side you walk straight past.
    let state = exploring_at(&world, scooter.pos.x - 2.0, scooter.pos.y + 0.35 + 1.0, 0.0);
    let (state, _) = hold(&world, state, Vec2::X, Pace::Walk, 3.0);
    let p = explore(&state).player;
    assert!(
        p.pos.x > scooter.pos.x + 2.0,
        "blocked beside it: {}",
        p.pos
    );
}

#[test]
fn a_vehicle_footprint_is_its_rectangle_turned_to_its_heading() {
    let v = crate::Vehicle::new(
        "v".into(),
        VehicleKind::Car,
        Vec2::new(10.0, 5.0),
        std::f32::consts::FRAC_PI_2,
    );
    let (min, max) = v.bounds();
    assert!(
        (max - min - Vec2::new(1.78, 4.2)).length() < 1e-4,
        "{min} {max}"
    );
    // The first two corners are the front.
    assert!(v.footprint[0].y > 7.0 && v.footprint[1].y > 7.0);
}

#[test]
fn a_chunk_without_vehicles_still_loads() {
    let (base, _) = split_world(&test_world_json());
    let world = World::from_json(&base).expect("base parses");
    assert_eq!(world.vehicles().count(), 0, "streamed: nothing yet");
    let id = ChunkId { i: 0, j: 0 };
    let old =
        r#"{ "buildings": [], "trees": [ { "kind": "Pine", "pos": [5, 5], "trunk": 0.2 } ] }"#;
    let world = world.with_chunk(id, old).expect("chunk without vehicles");
    assert_eq!((world.trees().count(), world.vehicles().count()), (1, 0));
    let with = r#"{ "vehicles": [ { "id": "a", "kind": "Van", "pos": [5, 9], "heading": 0 } ] }"#;
    let world = world.with_chunk(id, with).expect("chunk with a vehicle");
    assert_eq!(world.vehicles().count(), 1);
    assert!(world.roof_under(Vec2::new(5.0, 9.0), f32::MAX).is_some());
    let world = world.without_chunk(id);
    assert_eq!(world.vehicles().count(), 0);
    assert_eq!(world.roof_under(Vec2::new(5.0, 9.0), f32::MAX), None);
}

// --- surveyed walls, hedges and kerbs ----------------------------------------------------------

#[test]
fn a_hedge_stops_you_like_a_wall() {
    let world = test_world();
    // Walking east at the hedge along x = -20 (1 m thick, so its west face is at x = -20.5).
    let state = exploring_at(&world, -24.0, 18.0, 0.0);
    let (path, _) = trace(&world, state, Vec2::X, Pace::Walk, 4.0);
    let face = -20.0 - BarrierKind::Hedge.thickness() / 2.0;
    assert!(
        path.iter().all(|p| p.pos.x <= face - RADIUS + 0.02),
        "walked into the hedge"
    );
    let end = path.last().expect("ticks ran").pos;
    assert!((end.x - (face - RADIUS)).abs() < 0.05, "stopped at {end}");
    // Past its end you walk on by.
    let state = exploring_at(&world, -24.0, 27.0, 0.0);
    let (state, _) = hold(&world, state, Vec2::X, Pace::Walk, 4.0);
    assert!(explore(&state).player.pos.x > -18.0, "blocked past the end");
}

#[test]
fn a_garden_wall_is_vaulted_and_stood_on() {
    let world = test_world();
    let piece = world
        .barrier_pieces()
        .find(|b| b.kind == BarrierKind::Wall)
        .expect("the test wall");
    let top = world.barrier_top(piece);
    assert!((top - 1.0).abs() < 1e-4, "top at {top}");
    assert_eq!(world.roof_under(Vec2::new(6.0, 40.0), f32::MAX), Some(top));
    let state = exploring_at(&world, 6.0, 36.0, 0.0);
    let (path, _) = trace(&world, state, Vec2::Y, Pace::Run, 2.0);
    assert!(
        path.iter()
            .any(|p| matches!(p.motion, Motion::Mantling { .. })),
        "vaulted"
    );
}

#[test]
fn a_kerb_is_stepped_over() {
    let world = test_world();
    let kerb = world
        .barrier_pieces()
        .find(|b| b.kind == BarrierKind::Kerb)
        .expect("the test kerb");
    assert_eq!(kerb.contact(), Contact::StepOver);
    assert_eq!(world.roof_under(Vec2::new(-10.0, -6.0), f32::MAX), None);
    let state = exploring_at(&world, -14.0, -6.0, 0.0);
    let (state, _) = hold(&world, state, Vec2::X, Pace::Walk, 6.0);
    assert!(explore(&state).player.pos.x > -7.0, "the kerb stopped you");
}

#[test]
fn a_long_barrier_is_cut_into_short_pieces() {
    let world = test_world();
    let hedge: Vec<_> = world
        .barrier_pieces()
        .filter(|b| b.kind == BarrierKind::Hedge)
        .collect();
    // 12 m long, pieces of at most BARRIER_PIECE (2 m): six of them, end to end.
    assert_eq!(hedge.len(), 6);
    let sizes: Vec<Vec2> = hedge
        .iter()
        .map(|b| {
            let (min, max) = crate::geom::bounds(&b.footprint);
            max - min
        })
        .collect();
    assert!(
        sizes
            .iter()
            .all(|s| (*s - Vec2::new(1.0, crate::BARRIER_PIECE)).length() < 1e-4),
        "{sizes:?}"
    );
}

#[test]
fn a_chunk_with_barriers_loads_and_unloads() {
    let (base, _) = split_world(&test_world_json());
    let world = World::from_json(&base).expect("base parses");
    assert_eq!(world.barrier_pieces().count(), 0, "streamed: nothing yet");
    let id = ChunkId { i: 0, j: 0 };
    let with = r#"{ "barriers": [ { "id": "w", "kind": "Wall", "height": 2.0, "points": [[5, 5], [5, 9]] } ] }"#;
    let world = world.with_chunk(id, with).expect("chunk with a wall");
    assert!(world.roof_under(Vec2::new(5.0, 7.0), f32::MAX).is_some());
    let world = world.without_chunk(id);
    assert_eq!(world.roof_under(Vec2::new(5.0, 7.0), f32::MAX), None);
    let broken =
        r#"{ "barriers": [ { "id": "w", "kind": "Wall", "height": 2.0, "points": [[5, 5]] } ] }"#;
    assert!(matches!(
        World::from_json(&base)
            .expect("base")
            .with_chunk(id, broken),
        Err(WorldError::Barrier(_))
    ));
}

#[test]
fn a_broadleaf_trunk_is_stout_and_you_can_leap_into_its_crown() {
    let world = test_world();
    let tree = tree_of(&world, TreeKind::Broadleaf);
    let blocked = |z: f32| {
        let state = exploring_at(&world, tree.pos.x, tree.pos.y + 0.1, z);
        let (state, _) = update(&world, state, Event::Tick { dt: DT });
        explore(&state).player.pos.xy().distance(tree.pos) > 0.4
    };
    assert!(blocked(0.0), "at the ground");
    assert!(blocked(2.0), "the trunk forks above head height");
    assert!(!blocked(3.0), "above the fork, in the crown");
}

#[test]
fn land_cover_is_decoded() {
    let world = test_world();
    let at = |x, y| world.ground_at(Vec2::new(x, y));
    assert_eq!(at(-40.0, -45.0), Ground::Land(Cover::Scrub));
    assert_eq!(at(0.0, -45.0), Ground::Land(Cover::Grass));
    assert_eq!(at(20.0, -45.0), Ground::Land(Cover::Wood));
    assert_eq!(at(25.0, 45.0), Ground::Land(Cover::Sand));
    assert_eq!(at(-5.0, 3.0), Ground::Land(Cover::Paved));
    assert_eq!(at(-48.0, 31.0), Ground::Land(Cover::Courtyard));
    assert_eq!(at(-44.0, 31.0), Ground::Land(Cover::Garden));
    assert_eq!(at(40.0, 0.0), Ground::Sea);
    assert_eq!(at(400.0, 0.0), Ground::Sea, "off the map");
}

#[test]
fn elevation_is_decoded_and_interpolated() {
    let world = test_world();
    assert!(world.land_height(Vec2::new(0.0, 0.0)).abs() < 0.01);
    assert!((world.land_height(Vec2::new(-20.0, -50.0)) - 7.5).abs() < 0.01);
    assert!((world.land_height(Vec2::new(-20.0, -37.5)) - hill(-37.5)).abs() < 0.01);
}

#[test]
fn walking_uphill_and_down_follows_the_ground() {
    let world = test_world();
    let state = exploring_at(&world, -20.0, -24.0, 0.0);
    let (up, _) = trace(&world, state, -Vec2::Y, Pace::Run, 4.0);
    let start_down = exploring_at(&world, -20.0, -48.0, hill(-48.0));
    let (down, _) = trace(&world, start_down, Vec2::Y, Pace::Sprint, 3.0);
    [up, down].iter().flatten().for_each(|p| {
        assert!(
            matches!(p.motion, Motion::Grounded { .. }),
            "left the ground at {}: {:?}",
            p.pos,
            p.motion
        );
        assert!(
            (p.pos.z - hill(p.pos.y)).abs() < 0.06,
            "feet {} vs ground {}",
            p.pos.z,
            hill(p.pos.y)
        );
    });
}

// --- people and places ----------------------------------------------------------------------

#[test]
fn conversations_make_friends() {
    let world = test_world();
    let ana = PersonId(0);
    let state = exploring_at(&world, -11.5, 0.0, 0.0);
    let (state, effects) = update(&world, state, Event::Interact);
    assert_eq!(effects, vec![Effect::ConversationStarted { person: ana }]);
    assert_eq!(
        explore(&state).activity,
        Activity::Talking {
            person: ana,
            line: 0
        }
    );
    // Two stranger lines: one more press shows the second, the next ends it.
    let (state, effects) = update_all(&world, state, [Event::Interact, Event::Interact]);
    assert_eq!(
        effects,
        vec![Effect::ConversationEnded {
            person: ana,
            familiarity: Familiarity::Acquainted
        }]
    );
    let talk = [Event::Interact, Event::Interact];
    let (state, _) = update_all(&world, state, talk);
    assert_eq!(explore(&state).familiarity, vec![Familiarity::Friend]);
    let (state, _) = update_all(&world, state, talk);
    assert_eq!(explore(&state).familiarity, vec![Familiarity::Friend]);
}

#[test]
fn walking_away_ends_the_conversation_without_progress() {
    let world = test_world();
    let state = exploring_at(&world, -11.5, 0.0, 0.0);
    let (state, _) = update(&world, state, Event::Interact);
    let (state, effects) = update(
        &world,
        state,
        Event::Move {
            x: -1.0,
            y: 0.0,
            pace: Pace::Run,
        },
    );
    assert_eq!(explore(&state).activity, Activity::Roaming);
    assert_eq!(
        effects,
        vec![Effect::ConversationEnded {
            person: PersonId(0),
            familiarity: Familiarity::Stranger
        }]
    );
}

#[test]
fn nobody_to_talk_to_far_away() {
    let world = test_world();
    let state = exploring_at(&world, -30.0, 0.0, 0.0);
    let (state, effects) = update(&world, state, Event::Interact);
    assert_eq!(effects, vec![]);
    assert_eq!(explore(&state).activity, Activity::Roaming);
}

#[test]
fn places_are_discovered_once() {
    let world = test_world();
    let state = exploring_at(&world, -20.0, -17.0, 0.0);
    let ticks = std::iter::repeat_n(Event::Tick { dt: DT }, 30);
    let (state, effects) = update_all(&world, state, ticks.clone());
    assert_eq!(effects, vec![Effect::Discovered { place: PlaceId(0) }]);
    let (state, effects) = update_all(&world, state, ticks);
    assert_eq!(effects, vec![]);
    assert_eq!(explore(&state).journal, vec![PlaceId(0)]);
}

// --- the real map ---------------------------------------------------------------------------

#[test]
fn parikia_loads_and_everyone_stands_somewhere_sensible() {
    let world = real_world();
    assert!(
        world.buildings().count() > 300,
        "{} buildings",
        world.buildings().count()
    );
    let open_ground = |p: Vec2| {
        matches!(world.ground_at(p), Ground::Land(_))
            && !world
                .buildings()
                .any(|b| crate::geom::contains(&b.footprint, p))
    };
    assert!(open_ground(world.spawn.pos), "spawn at {}", world.spawn.pos);
    // Parikia climbs gently from the beach and the harbour: everything between the sand at the
    // water and the hills, never under the sea.
    let heights: Vec<f32> = (0..200)
        .map(|i| world.land_height(Vec2::new(-500.0 + i as f32 * 5.0, -400.0 + i as f32 * 4.0)))
        .collect();
    assert!(
        heights.iter().all(|h| (SEA_LEVEL + 0.2..80.0).contains(h)),
        "{heights:?}"
    );
    // From the windmill on the harbour the town climbs south-east into the hills.
    let climb: Vec<f32> = (0..=40)
        .map(|i| {
            world.land_height(Vec2::new(-97.0, 80.0) + Vec2::new(497.0, -780.0) * (i as f32 / 40.0))
        })
        .collect();
    assert!(
        climb[0] < 2.0 && climb[40] > 30.0,
        "there are hills: {climb:?}"
    );
    world.buildings().for_each(|b| {
        let corner_ground = b
            .footprint
            .iter()
            .map(|&p| world.land_height(p))
            .fold(f32::NEG_INFINITY, f32::max);
        assert!(
            b.top > corner_ground + 1.0,
            "building {} roof below the slope",
            b.id
        );
    });
    world.people.iter().for_each(|p| {
        assert!(open_ground(p.pos), "{} stands at {}", p.name, p.pos);
    });
    assert!(
        world.trees().count() > 300,
        "{} trees",
        world.trees().count()
    );
    world.trees().for_each(|t| {
        assert!(open_ground(t.pos), "tree in a building at {}", t.pos);
        assert!(
            matches!(world.ground_at(t.pos), Ground::Land(_)),
            "tree in the sea at {}",
            t.pos
        );
    });
    world.places.iter().for_each(|p| {
        assert!(
            p.pos.cmpge(world.min).all() && p.pos.cmple(world.max).all(),
            "{} is off the map",
            p.name
        );
    });
    let kinds = |k: TreeKind| world.trees().filter(|t| t.kind == k).count();
    assert!(kinds(TreeKind::Palm) > 30, "palms along the seafront");
    assert!(
        kinds(TreeKind::Tamarisk) > 10,
        "tamarisks behind the beaches"
    );
    assert!(
        kinds(TreeKind::Broadleaf) >= 2,
        "the surveyed shade trees by Little Green Rocket and in the courtyard"
    );
    let misplaced = [
        "little-green-rocket",
        "cava-tassos",
        "akropolis-rental",
        "nemobar",
        "hops-colors",
        "mikro-cafe",
        "polos-shop",
        "polos-tours",
        "vanilla",
    ]
    .into_iter()
    .filter(|id| {
        !world
            .places
            .iter()
            .any(|p| p.id == *id && open_ground(p.pos))
    })
    .collect::<Vec<_>>();
    assert!(
        misplaced.is_empty(),
        "not outside their doors: {misplaced:?}"
    );
}

#[test]
fn parikia_has_its_parked_cars_on_open_ground() {
    let world = real_world();
    let count = world.vehicles().count();
    assert!(count > 80, "{count} vehicles");
    world.vehicles().for_each(|v| {
        let corners = v.footprint.iter().copied().chain([v.pos]);
        corners.for_each(|p| {
            assert!(
                !matches!(world.ground_at(p), Ground::Sea),
                "{} stands in the sea",
                v.id
            );
            assert!(
                !world
                    .buildings_near(p)
                    .any(|b| crate::geom::contains(&b.footprint, p)),
                "{} is inside a building",
                v.id
            );
        });
        assert!(
            (world.roof_under(v.pos, f32::MAX).unwrap_or(0.0) - world.vehicle_top(v)).abs() < 1e-4,
            "{} roof",
            v.id
        );
    });
}

#[test]
fn parikia_has_its_surveyed_hedges_round_the_start() {
    let world = real_world();
    let solid: Vec<_> = world
        .barrier_pieces()
        .filter(|b| b.contact() == Contact::Solid)
        .collect();
    let spawn = world.spawn.pos;
    let hedges: Vec<_> = solid
        .iter()
        .filter(|b| b.kind == BarrierKind::Hedge)
        .collect();
    assert!(!hedges.is_empty(), "no hedges");
    assert!(
        hedges
            .iter()
            .all(|b| b.footprint.iter().all(|c| c.distance(spawn) < 150.0)),
        "a surveyed hedge far from the surveyed area"
    );
    // The player does not start inside one, and nothing parked or planted stands in one.
    assert!(
        solid
            .iter()
            .all(|b| !crate::geom::contains(&b.footprint, spawn)),
        "spawn inside a hedge or wall"
    );
    world.vehicles().for_each(|v| {
        assert!(
            solid
                .iter()
                .all(|b| !crate::geom::contains(&b.footprint, v.pos)),
            "{} parked in a hedge or wall",
            v.id
        );
    });
}

/// Every mapped and surveyed path of the real world as (centre line, half width). Core has no
/// paths (the client draws them), so the tests read them from world.json.
fn real_paths() -> Vec<(Vec<Vec2>, f32)> {
    let world: Value = serde_json::from_str(WORLD_JSON).expect("world parses");
    world["paths"]
        .as_array()
        .expect("paths")
        .iter()
        .map(|p| {
            let points = p["points"]
                .as_array()
                .expect("points")
                .iter()
                .map(point)
                .collect();
            let half = p["width"].as_f64().expect("width") as f32 / 2.0;
            (points, half)
        })
        .collect()
}

fn segment_distance(p: Vec2, a: Vec2, b: Vec2) -> f32 {
    let ab = b - a;
    let t = ((p - a).dot(ab) / ab.length_squared().max(1e-9)).clamp(0.0, 1.0);
    p.distance(a + ab * t)
}

/// Distance between a segment and a convex polygon: 0 where they touch or overlap.
fn segment_polygon_distance(a: Vec2, b: Vec2, poly: &[Vec2]) -> f32 {
    let crosses = |p: Vec2, q: Vec2| {
        let side = |o: Vec2, d: Vec2, x: Vec2| d.perp_dot(x - o);
        let (d1, d2) = (side(a, b - a, p), side(a, b - a, q));
        let (d3, d4) = (side(p, q - p, a), side(p, q - p, b));
        d1 * d2 < 0.0 && d3 * d4 < 0.0
    };
    let edges = || {
        poly.iter()
            .zip(poly.iter().cycle().skip(1))
            .take(poly.len())
    };
    if crate::geom::contains(poly, a) || edges().any(|(&p, &q)| crosses(p, q)) {
        return 0.0;
    }
    edges()
        .map(|(&p, &q)| {
            segment_distance(p, a, b)
                .min(segment_distance(a, p, q))
                .min(segment_distance(b, p, q))
        })
        .fold(f32::MAX, f32::min)
}

/// A path segment: its ends and half its width.
type Segment = (Vec2, Vec2, f32);

#[test]
fn parikia_keeps_walls_and_hedges_off_its_streets() {
    // The converter clips every wall, hedge and kerb at the edge of a road, street, lane or
    // steps (no hedge stands in the street any more), so none reaches into a path's surface.
    let world = real_world();
    let paths = real_paths();
    // Path segments bucketed by 16 m cell, so each piece only meets the segments around it.
    let bucket = |p: Vec2| ((p.x / 16.0).floor() as i32, (p.y / 16.0).floor() as i32);
    let segments: BTreeMap<(i32, i32), Vec<Segment>> = paths
        .iter()
        .flat_map(|(points, half)| points.windows(2).map(move |w| (w[0], w[1], *half)))
        .fold(BTreeMap::new(), |mut acc, (a, b, half)| {
            let reach = Vec2::splat(half + 2.0);
            let (lo, hi) = (bucket(a.min(b) - reach), bucket(a.max(b) + reach));
            (lo.0..=hi.0)
                .flat_map(|i| (lo.1..=hi.1).map(move |j| (i, j)))
                .for_each(|k| acc.entry(k).or_insert_with(Vec::new).push((a, b, half)));
            acc
        });
    let pieces: Vec<_> = world.barrier_pieces().collect();
    assert!(pieces.len() > 50, "{} barrier pieces", pieces.len());
    let on_street: Vec<Vec2> = pieces
        .iter()
        .filter(|piece| {
            segments.get(&bucket(piece.centre)).is_some_and(|near| {
                near.iter().any(|&(a, b, half)| {
                    segment_polygon_distance(a, b, &piece.footprint) < half - 0.05
                })
            })
        })
        .map(|piece| piece.centre)
        .collect();
    assert!(
        on_street.is_empty(),
        "barriers on a street at {on_street:?}"
    );
}

#[test]
fn every_public_lane_stays_walkable_from_the_start() {
    // A 1 m grid over the 600 m around the start: cells on a path's surface. Walls, hedges and
    // kerbs must not take a single one of them, and the lanes reachable from the start on foot
    // are the same with the barriers as without them.
    let world = real_world();
    let spawn = world.spawn.pos;
    let (size, origin) = (600_usize, spawn - Vec2::splat(300.0));
    let centre = |i: usize, j: usize| origin + Vec2::new(i as f32 + 0.5, j as f32 + 0.5);
    let lane = real_paths()
        .iter()
        .fold(vec![false; size * size], |acc, (points, half)| {
            points.windows(2).fold(acc, |mut acc, w| {
                let (lo, hi) = (
                    w[0].min(w[1]) - *half - origin,
                    w[0].max(w[1]) + *half - origin,
                );
                let range =
                    |a: f32, b: f32| (a.max(0.0) as usize)..((b.max(0.0) as usize + 1).min(size));
                range(lo.y, hi.y).for_each(|j| {
                    range(lo.x, hi.x).for_each(|i| {
                        if segment_distance(centre(i, j), w[0], w[1]) <= *half {
                            acc[j * size + i] = true;
                        }
                    });
                });
                acc
            })
        });
    let in_building = |p: Vec2| {
        world
            .buildings_near(p)
            .any(|b| crate::geom::contains(&b.footprint, p))
    };
    let in_barrier = |p: Vec2| {
        world
            .barriers_near(p)
            .any(|b| crate::geom::contains(&b.footprint, p))
    };
    let open: Vec<bool> = (0..size * size)
        .map(|k| lane[k] && !in_building(centre(k % size, k / size)))
        .collect();
    let taken: Vec<Vec2> = (0..size * size)
        .filter(|&k| open[k] && in_barrier(centre(k % size, k / size)))
        .map(|k| centre(k % size, k / size))
        .collect();
    assert!(
        taken.is_empty(),
        "a wall or hedge stands on a lane at {taken:?}"
    );
    // Flood the open lane cells from the cell nearest the start.
    let start = (0..size * size)
        .filter(|&k| open[k])
        .min_by(|&a, &b| {
            let d = |k: usize| centre(k % size, k / size).distance(spawn);
            d(a).total_cmp(&d(b))
        })
        .expect("a lane near the start");
    let reach = |blocked: &dyn Fn(usize) -> bool| -> usize {
        let mut seen = vec![false; size * size];
        let mut stack = vec![start];
        let mut count = 0;
        while let Some(k) = stack.pop() {
            if seen[k] || !open[k] || blocked(k) {
                continue;
            }
            seen[k] = true;
            count += 1;
            let (i, j) = (k % size, k / size);
            stack.extend(
                [
                    (i > 0).then(|| k - 1),
                    (i + 1 < size).then(|| k + 1),
                    (j > 0).then(|| k - size),
                    (j + 1 < size).then(|| k + size),
                ]
                .into_iter()
                .flatten(),
            );
        }
        count
    };
    let without = reach(&|_| false);
    let with = reach(&|k| in_barrier(centre(k % size, k / size)));
    let lanes = open.iter().filter(|&&o| o).count();
    assert_eq!(with, without, "barriers cut lanes off");
    assert!(
        without as f32 > 0.85 * lanes as f32,
        "only {without} of {lanes} lane cells reachable from the start"
    );
}

#[test]
fn parikia_has_walled_yards_and_gardens_between_its_houses() {
    let world = real_world();
    let spawn = world.spawn.pos;
    let cells: Vec<Ground> = (0..150)
        .flat_map(|i| (0..150).map(move |j| (i, j)))
        .map(|(i, j)| world.ground_at(spawn + Vec2::new(i as f32, j as f32) * 2.0 - 150.0))
        .collect();
    let count = |c: Cover| cells.iter().filter(|&&g| g == Ground::Land(c)).count();
    assert!(
        count(Cover::Courtyard) > 200,
        "{} courtyard cells",
        count(Cover::Courtyard)
    );
    assert!(
        count(Cover::Garden) > 200,
        "{} garden cells",
        count(Cover::Garden)
    );
    let walls = world
        .barrier_pieces()
        .filter(|b| b.kind == BarrierKind::Wall && b.centre.distance(spawn) < 150.0)
        .count();
    assert!(walls > 100, "{walls} pieces of yard wall near the start");
    // Along the start street from the harbour road on the home side: the Trata building (OSM 1474966083,
    // two units) and the stub (OSM 1474966084), both one storey, then the home. OSM has them on
    // layer -1, which once left them out.
    let height_at = |p: Vec2| {
        world
            .buildings_near(p)
            .find(|b| crate::geom::contains(&b.footprint, p))
            .map(|b| b.top - world.land_height(p))
    };
    let wrong: Vec<String> = [
        ("Trata, NW unit", Vec2::new(369.3, 203.0)),
        ("Trata, SE unit", Vec2::new(374.9, 197.3)),
        ("the stub", Vec2::new(384.0, 186.0)),
    ]
    .into_iter()
    .filter_map(|(name, p)| match height_at(p) {
        Some(h) if (2.5..5.0).contains(&h) => None,
        Some(h) => Some(format!("{name} is {h} m tall, not one storey")),
        None => Some(format!("{name} at {p} is missing")),
    })
    .collect();
    assert!(wrong.is_empty(), "{wrong:?}");
    // The home's front door opens straight onto the street: no wall, hedge or yard in front of
    // its facade (from (387.7, 175.8) to (397.3, 166.6), the street to the south-west; the corners
    // are left out, the 2 m terrain cells there reach into the side passages).
    let (a, b) = (Vec2::new(387.7, 175.8), Vec2::new(397.3, 166.6));
    let out = Vec2::new(-(b - a).y, (b - a).x).normalize() * -1.0;
    let front: Vec<Vec2> = (1..20)
        .flat_map(|i| {
            (0..=6).map(move |k| a + (b - a) * (i as f32 / 20.0) + out * (k as f32 * 0.5))
        })
        .collect();
    assert!(
        front.iter().all(|&p| !matches!(
            world.ground_at(p),
            Ground::Land(Cover::Courtyard | Cover::Garden)
        )),
        "a yard in front of the home"
    );
    let in_front = world
        .barrier_pieces()
        .filter(|w| front.iter().any(|&p| w.centre.distance(p) < 1.0))
        .count();
    assert_eq!(in_front, 0, "walls or hedges in front of the home");
}

#[test]
fn parikia_has_every_kind_of_ground() {
    let world = real_world();
    let size = world.max - world.min;
    let samples: Vec<Ground> = (0..(size.x / 2.0) as usize)
        .flat_map(|i| (0..(size.y / 2.0) as usize).map(move |j| (i, j)))
        .map(|(i, j)| world.ground_at(world.min + Vec2::new(i as f32, j as f32) * 2.0 + 1.0))
        .collect();
    let share =
        |g: Ground| samples.iter().filter(|&&s| s == g).count() as f32 / samples.len() as f32;
    let missing: Vec<Cover> = [
        Cover::Paved,
        Cover::Scrub,
        Cover::Grass,
        Cover::Sand,
        Cover::Wood,
        Cover::Rock,
        Cover::Dirt,
        Cover::Courtyard,
        Cover::Garden,
    ]
    .into_iter()
    // The unpaved lots are a few hundred square metres in a town of square kilometres.
    .filter(|&c| share(Ground::Land(c)) < if c == Cover::Dirt { 1e-5 } else { 0.001 })
    .collect();
    assert!(missing.is_empty(), "no {missing:?}");
    assert!(
        share(Ground::Land(Cover::Scrub)) > 0.15,
        "the hills are scrub"
    );
    // The pine grove beside Ekatontapiliani is tagged as forest.
    let church = world
        .places
        .iter()
        .find(|p| p.id == "ekatontapiliani")
        .expect("story has the church");
    let grove = (0..40)
        .flat_map(|i| (0..40).map(move |j| Vec2::new(i as f32, j as f32) * 5.0 - 100.0))
        .any(|d| world.ground_at(church.pos + d) == Ground::Land(Cover::Wood));
    assert!(grove, "pines near the church");
}

#[test]
fn parikia_meets_the_sea_at_quay_height() {
    let world = real_world();
    let at = |x: f32, y: f32| world.land_height(Vec2::new(x, y));
    // Harbour edges: the north quay by the ferry, the port square by the windmill, the quay east of
    // the ferry pier, the marina quay below the start. The quay is about a metre above the water.
    let off: Vec<(f32, f32, f32)> = [
        (-150.0, 120.0),
        (-120.0, 95.0),
        (60.0, 110.0),
        (120.0, 111.0),
        (335.0, 228.0),
    ]
    .into_iter()
    .map(|(x, y)| (x, y, at(x, y)))
    .filter(|&(_, _, h)| !(QUAY_LEVEL - 0.05..2.0).contains(&h))
    .collect();
    assert!(off.is_empty(), "harbour edges off quay height: {off:?}");
    // Every pier deck is at quay level: the client draws piers flat there.
    let size = world.max - world.min;
    let decks: Vec<(Vec2, f32)> = (0..(size.x / 2.0) as usize)
        .flat_map(|i| (0..(size.y / 2.0) as usize).map(move |j| (i, j)))
        .map(|(i, j)| world.min + Vec2::new(i as f32, j as f32) * 2.0 + 1.0)
        .filter(|&p| world.ground_at(p) == Ground::Pier)
        .map(|p| (p, world.land_height(p)))
        .collect();
    assert!(decks.len() > 500, "{} pier samples", decks.len());
    let off: Vec<_> = decks
        .iter()
        .filter(|(_, h)| (h - QUAY_LEVEL).abs() > 0.15)
        .collect();
    assert!(off.is_empty(), "pier decks off quay level: {off:?}");
    // From the start to the marina the harbour plain falls gently: no bank of ground at the quay.
    let start = world.spawn.pos;
    let towards_sea = Vec2::new(-1.0, 1.0).normalize();
    let walk: Vec<f32> = (0..9)
        .map(|k| world.land_height(start + towards_sea * (k as f32 * 10.0)))
        .collect();
    assert!(
        (2.0..4.5).contains(&walk[0]),
        "the start is {} m up",
        walk[0]
    );
    assert!(
        walk.windows(2).all(|w| (w[0] - w[1]).abs() < 0.8),
        "steps on the way to the quay: {walk:?}"
    );
    assert!(walk[8] < 1.6, "the marina quay is {} m up", walk[8]);
    // The rocky coast south-west of the town keeps its cliffs, the Kastro its rise.
    assert!(
        at(-680.0, -575.0) > 7.0,
        "SW cliff top {}",
        at(-680.0, -575.0)
    );
    let kastro = world
        .places
        .iter()
        .find(|p| p.id == "kastro")
        .expect("story has the Kastro");
    let around = (0..8)
        .map(|k| k as f32 * std::f32::consts::FRAC_PI_4)
        .map(|a| world.land_height(kastro.pos + Vec2::new(a.cos(), a.sin()) * 60.0))
        .sum::<f32>()
        / 8.0;
    assert!(
        world.land_height(kastro.pos) > around + 1.5,
        "the Kastro ({} m) is a rise above its surroundings ({around} m)",
        world.land_height(kastro.pos)
    );
}

#[test]
fn the_start_is_a_short_stroll() {
    let world = real_world();
    let (state, _) = update(&world, init(9), Event::Start);
    let (state, _) = hold(&world, state, Vec2::new(-1.0, -0.4), Pace::Run, 5.0);
    let p = explore(&state).player;
    assert!(p.pos.is_finite());
    assert!(!inside_any_wall(&world, p.pos));
}

// --- streaming ----------------------------------------------------------------------------

fn point(v: &Value) -> Vec2 {
    let n = |i: usize| v[i].as_f64().expect("coordinate") as f32;
    Vec2::new(n(0), n(1))
}

/// Split a full `world.json` the way the asset pipeline does: `base.json` (no buildings, trees or
/// vehicles) and one `{ "buildings", "trees", "vehicles" }` chunk per tile of their anchors, order
/// kept.
fn split_world(text: &str) -> (String, BTreeMap<ChunkId, String>) {
    let world: Value = serde_json::from_str(text).expect("world parses");
    let list = |key: &str| world[key].as_array().cloned().unwrap_or_default();
    let anchor = |b: &Value| {
        let corners: Vec<Vec2> = b["footprint"]
            .as_array()
            .expect("footprint")
            .iter()
            .map(point)
            .collect();
        corners.iter().copied().sum::<Vec2>() / corners.len() as f32
    };
    let tiles = list("buildings")
        .into_iter()
        .map(|b| (ChunkId::of(anchor(&b)), ("buildings", b)))
        .chain(
            list("trees")
                .into_iter()
                .map(|t| (ChunkId::of(point(&t["pos"])), ("trees", t))),
        )
        .chain(
            list("vehicles")
                .into_iter()
                .map(|v| (ChunkId::of(point(&v["pos"])), ("vehicles", v))),
        )
        .chain(
            list("boats")
                .into_iter()
                .map(|v| (ChunkId::of(point(&v["pos"])), ("boats", v))),
        )
        .chain(list("barriers").into_iter().map(|b| {
            let points: Vec<Vec2> = b["points"]
                .as_array()
                .expect("points")
                .iter()
                .map(point)
                .collect();
            let anchor = points.iter().copied().sum::<Vec2>() / points.len() as f32;
            (ChunkId::of(anchor), ("barriers", b))
        }))
        .fold(
            BTreeMap::<ChunkId, Value>::new(),
            |mut tiles, (id, (key, item))| {
                let chunk = tiles.entry(id).or_insert_with(
                    || json!({ "buildings": [], "trees": [], "vehicles": [], "barriers": [], "boats": [] }),
                );
                chunk[key].as_array_mut().expect("list").push(item);
                tiles
            },
        );
    let base = world
        .as_object()
        .expect("object")
        .iter()
        .filter(|(k, _)| {
            !matches!(
                k.as_str(),
                "buildings" | "trees" | "vehicles" | "barriers" | "boats"
            )
        })
        .map(|(k, v)| (k.clone(), v.clone()))
        .collect::<serde_json::Map<_, _>>();
    (
        Value::Object(base).to_string(),
        tiles
            .into_iter()
            .map(|(id, c)| (id, c.to_string()))
            .collect(),
    )
}

/// Load these tiles into a world, `{}` for tiles without a chunk file (as the client does).
fn load(
    world: World,
    chunks: &BTreeMap<ChunkId, String>,
    ids: impl IntoIterator<Item = ChunkId>,
) -> World {
    ids.into_iter().fold(world, |w, id| {
        w.with_chunk(id, chunks.get(&id).map_or("{}", String::as_str))
            .expect("chunk parses")
    })
}

fn near_ids(world: &World, p: Vec2) -> Vec<i64> {
    let ids: Vec<i64> = world.buildings_near(p).map(|b| b.id).collect();
    let mut sorted = ids;
    sorted.sort_unstable();
    sorted
}

#[test]
fn a_streamed_world_answers_like_the_whole_one() {
    let whole = real_world();
    let (base, chunks) = split_world(WORLD_JSON);
    let streamed = World::from_json(&base).expect("base parses");
    assert_eq!(streamed.buildings().count(), 0);
    assert!(!streamed.ready_at(streamed.spawn.pos));
    let streamed = load(streamed, &chunks, chunks.keys().copied());
    assert_eq!(streamed.buildings().count(), whole.buildings().count());
    assert_eq!(streamed.trees().count(), whole.trees().count());
    assert_eq!(streamed.vehicles().count(), whole.vehicles().count());
    assert_eq!(
        streamed.barrier_pieces().count(),
        whole.barrier_pieces().count()
    );
    let size = whole.max - whole.min;
    let samples = (0..(size.x / 3.0) as usize)
        .flat_map(|i| (0..(size.y / 3.0) as usize).map(move |j| (i, j)))
        .map(|(i, j)| whole.min + Vec2::new(i as f32, j as f32) * 3.0 + 0.5);
    let checked = samples
        .inspect(|&p| {
            assert_eq!(near_ids(&streamed, p), near_ids(&whole, p), "near {p}");
            assert_eq!(
                streamed.roof_under(p, f32::MAX),
                whole.roof_under(p, f32::MAX),
                "roof at {p}"
            );
            assert_eq!(
                streamed.trees_near(p).count(),
                whole.trees_near(p).count(),
                "trees near {p}"
            );
        })
        .count();
    assert!(checked > 10_000, "{checked} samples");
    // The chunk indexes miss nothing: the same roofs as looking at every building.
    let coarse = (0..(size.x / 11.0) as usize)
        .flat_map(|i| (0..(size.y / 11.0) as usize).map(move |j| (i, j)))
        .map(|(i, j)| whole.min + Vec2::new(i as f32, j as f32) * 11.0 + 0.5);
    coarse.for_each(|p| {
        let every = whole
            .buildings()
            .filter(|b| p.cmpge(b.min).all() && p.cmple(b.max).all())
            .filter(|b| crate::geom::contains(&b.footprint, p))
            .map(|b| b.top)
            .chain(
                whole
                    .vehicles()
                    .filter(|v| crate::geom::contains(&v.footprint, p))
                    .map(|v| whole.vehicle_top(v)),
            )
            .chain(
                whole
                    .barrier_pieces()
                    .filter(|b| {
                        b.contact() == Contact::Solid && crate::geom::contains(&b.footprint, p)
                    })
                    .map(|b| whole.barrier_top(b)),
            )
            .chain(
                whole
                    .boats()
                    .filter(|b| crate::geom::contains(&b.footprint, p))
                    .map(|b| whole.boat_top(b)),
            )
            .chain(
                whole
                    .buildings()
                    .flat_map(|b| b.parts.iter())
                    .filter(|r| crate::geom::contains(&r.footprint, p))
                    .map(|r| r.top),
            )
            .reduce(f32::max);
        assert_eq!(whole.roof_under(p, f32::MAX), every, "roof at {p}");
    });
}

#[test]
fn every_real_footprint_stays_within_the_tiles_around_its_anchor() {
    let world = real_world();
    world.buildings().for_each(|b| {
        let home = ChunkId::of(b.anchor());
        let reach = |p: Vec2| {
            let c = ChunkId::of(p);
            (c.i - home.i).abs() <= 1 && (c.j - home.j).abs() <= 1
        };
        assert!(
            reach(b.min) && reach(b.max),
            "building {} spans too far",
            b.id
        );
    });
}

#[test]
fn ready_once_the_three_by_three_is_loaded() {
    let (base, chunks) = split_world(WORLD_JSON);
    let world = World::from_json(&base).expect("base parses");
    let spawn = world.spawn.pos;
    let around: Vec<ChunkId> = ChunkId::of(spawn).around().collect();
    assert_eq!(around.len(), 9);
    let (last, first) = around.split_last().expect("nine tiles");
    let world = load(world, &chunks, first.iter().copied());
    assert!(!world.ready_at(spawn), "one tile is still missing");
    let world = load(world, &chunks, [*last]);
    assert!(world.ready_at(spawn));
    assert!(
        real_world().ready_at(Vec2::new(1.0e5, -1.0e5)),
        "a whole world is always ready"
    );
}

#[test]
fn dropping_a_chunk_removes_its_buildings() {
    let (base, chunks) = split_world(WORLD_JSON);
    let world = World::from_json(&base).expect("base parses");
    let spawn = world.spawn.pos;
    let world = load(world, &chunks, ChunkId::of(spawn).around());
    let (id, b) = ChunkId::of(spawn)
        .around()
        .find_map(|id| {
            let chunk: Value = serde_json::from_str(chunks.get(&id)?).ok()?;
            chunk["buildings"]
                .get(0)
                .map(|b| (id, b["id"].as_i64().expect("id")))
        })
        .expect("a building near the spawn");
    assert!(world.buildings().any(|x| x.id == b));
    let world = world.without_chunk(id);
    assert!(!world.buildings().any(|x| x.id == b));
    assert!(!world.chunk_ids().any(|c| c == id));
    assert!(!world.ready_at(spawn));
}

#[test]
fn a_footprint_across_a_tile_border_is_found_from_the_neighbour() {
    let base = {
        let mut world: Value = serde_json::from_str(&test_world_json()).expect("test world");
        let object = world.as_object_mut().expect("object");
        object.remove("buildings");
        object.remove("trees");
        object.remove("vehicles");
        world.to_string()
    };
    let world = World::from_json(&base).expect("base parses");
    assert!(world.buildings().next().is_none());
    // Anchored at x = -3 (tile -1), reaching 4 m into tile 0.
    let chunk = r#"{ "buildings": [ { "id": 7, "kind": "House", "top": 4.0,
        "footprint": [[-10,30],[4,30],[4,40],[-10,40]] } ] }"#;
    let p = Vec2::new(2.0, 35.0);
    assert_eq!(ChunkId::of(p), ChunkId { i: 0, j: 0 });
    let world = world
        .with_chunk(ChunkId { i: -1, j: 0 }, chunk)
        .expect("chunk parses");
    assert_eq!(near_ids(&world, p), vec![7]);
    assert_eq!(world.roof_under(p, 10.0), Some(4.0));
    // Loading it again replaces rather than duplicates.
    let world = world
        .with_chunk(ChunkId { i: -1, j: 0 }, chunk)
        .expect("chunk parses");
    assert_eq!(world.buildings().count(), 1);
}

#[test]
fn an_empty_chunk_loads_and_a_broken_one_is_an_error() {
    let (base, _) = split_world(&test_world_json());
    let world = World::from_json(&base).expect("base parses");
    let id = ChunkId { i: 3, j: -2 };
    let world = world.with_chunk(id, "{}").expect("empty chunk");
    assert_eq!(world.chunk_ids().collect::<Vec<_>>(), vec![id]);
    assert_eq!(world.buildings().count() + world.trees().count(), 0);
    assert!(matches!(
        world.with_chunk(id, "{ \"buildings\": 3 }"),
        Err(WorldError::Chunk {
            id: ChunkId { i: 3, j: -2 },
            ..
        })
    ));
}

// --- invariants -----------------------------------------------------------------------------

fn arb_event() -> impl Strategy<Value = Event> {
    prop_oneof![
        6 => Just(Event::Tick { dt: DT }),
        2 => (-1.0f32..1.0, -1.0f32..1.0, prop_oneof![Just(Pace::Walk), Just(Pace::Run), Just(Pace::Sprint)])
            .prop_map(|(x, y, pace)| Event::Move { x, y, pace }),
        1 => Just(Event::Jump),
        1 => Just(Event::Drop),
        1 => Just(Event::Interact),
        1 => (0u8..5).prop_map(|index| Event::Choose { index }),
    ]
}

proptest! {
    #![proptest_config(ProptestConfig::with_cases(64))]

    #[test]
    fn never_inside_a_wall_or_off_the_map(
        x in -30.0f32..25.0,
        y in -30.0f32..30.0,
        events in proptest::collection::vec(arb_event(), 1..600),
    ) {
        let world = test_world();
        let start_ok = !inside_any_wall(&world, glam::Vec3::new(x, y, 0.0))
            && world.buildings().all(|b| crate::geom::push_out(&b.footprint, Vec2::new(x, y), RADIUS).is_none());
        prop_assume!(start_ok);
        let state = exploring_at(&world, x, y, 0.0);
        let (state, _) = update_all(&world, state, events);
        let p = explore(&state).player;
        prop_assert!(p.pos.is_finite());
        prop_assert!(p.pos.xy().cmpge(world.min).all() && p.pos.xy().cmple(world.max).all());
        let settled = matches!(p.motion, Motion::Grounded { .. } | Motion::Swimming);
        prop_assert!(!settled || !inside_any_wall(&world, p.pos), "inside a wall at {} ({:?})", p.pos, p.motion);
    }

    #[test]
    fn same_events_same_state(events in proptest::collection::vec(arb_event(), 1..200)) {
        let world = test_world();
        let run = || update_all(&world, start_state(&world), events.clone());
        prop_assert_eq!(run(), run());
    }
}

fn start_state(world: &World) -> State {
    State {
        phase: Phase::Exploring(start(world)),
        ..init(5)
    }
}

// --- harbours, the Norfolk pine and the home (real data) -----------------------------------------

/// Whether two boat outlines overlap: a corner of one inside the other, or crossing edges.
fn hulls_overlap(a: &[Vec2], b: &[Vec2]) -> bool {
    let cross = |p: Vec2, q: Vec2, r: Vec2| (q - p).perp_dot(r - p);
    let crossing = crate::geom::edges(a).any(|(p, q)| {
        crate::geom::edges(b).any(|(r, s)| {
            cross(p, q, r) * cross(p, q, s) < 0.0 && cross(r, s, p) * cross(r, s, q) < 0.0
        })
    });
    crossing
        || a.iter().any(|&p| crate::geom::contains(b, p))
        || b.iter().any(|&p| crate::geom::contains(a, p))
}

#[test]
fn parikia_moors_its_boats_in_open_water_clear_of_each_other() {
    let world = real_world();
    let boats: Vec<_> = world.boats().collect();
    let afloat: Vec<_> = boats.iter().filter(|b| b.berth == Berth::Afloat).collect();
    assert!(afloat.len() > 80, "{} boats afloat", afloat.len());
    let in_box = |x0: f32, y0: f32, x1: f32, y1: f32| {
        afloat
            .iter()
            .filter(|b| (x0..x1).contains(&b.pos.x) && (y0..y1).contains(&b.pos.y))
            .count()
    };
    // The fishing harbour (mole, land quay, west quay and head), the quay off the start street, the marina.
    assert!(in_box(240.0, 195.0, 340.0, 275.0) >= 35, "fishing harbour");
    assert!(
        in_box(340.0, 250.0, 375.0, 280.0) >= 6,
        "off the start street"
    );
    assert!(in_box(95.0, 125.0, 215.0, 245.0) >= 40, "marina");
    for b in &afloat {
        b.footprint.iter().chain([&b.pos]).for_each(|&p| {
            assert_eq!(
                world.ground_at(p),
                Ground::Sea,
                "{} touches land or a pier at {p}",
                b.id
            );
        });
        assert!(
            (world.roof_under(b.pos, f32::MAX).unwrap_or(f32::MIN) - world.boat_top(b)).abs()
                < 1e-4,
            "{} deck",
            b.id
        );
        // About a metre for a boat of its kind's length; a big excursion boat stands higher.
        let freeboard = (world.boat_top(b) - SEA_LEVEL) / b.scale();
        assert!(
            (0.5..1.4).contains(&freeboard),
            "{} freeboard {freeboard}",
            b.id
        );
    }
    let overlaps: Vec<_> = boats
        .iter()
        .enumerate()
        .flat_map(|(i, a)| boats[i + 1..].iter().map(move |b| (a, b)))
        .filter(|(a, b)| a.pos.distance(b.pos) < 30.0 && hulls_overlap(&a.footprint, &b.footprint))
        .map(|(a, b)| (a.id.clone(), b.id.clone()))
        .collect();
    assert!(overlaps.is_empty(), "overlapping hulls: {overlaps:?}");
    // The hauled-out caique stands on its cradle on dry land, clear of the houses.
    let ashore: Vec<_> = boats.iter().filter(|b| b.berth == Berth::Ashore).collect();
    assert!(!ashore.is_empty(), "no boat hauled out");
    for b in &ashore {
        b.footprint.iter().for_each(|&p| {
            assert!(
                !matches!(world.ground_at(p), Ground::Sea | Ground::Pier),
                "{} in the water",
                b.id
            );
            assert!(
                !world
                    .buildings_near(p)
                    .any(|h| crate::geom::contains(&h.footprint, p)),
                "{} in a house",
                b.id
            );
        });
        assert!(world.boat_top(b) > world.land_height(b.pos) + CRADLE);
    }
}

#[test]
fn parikia_has_its_fishing_harbour_mole_at_quay_level() {
    let world = real_world();
    // Down the middle of the surveyed deck: its basin edge runs (253.4,219.7)→(324,268.4) and the
    // deck is 7.6 m wide to the north-west of it (assets/source/harbours.json, FH-mole).
    let (a, b) = (Vec2::new(253.36, 219.72), Vec2::new(324.0, 268.37));
    let across = (b - a).normalize().perp();
    let off: Vec<_> = [0.15, 0.35, 0.55, 0.75, 0.95]
        .iter()
        .map(|t| a.lerp(b, *t) + across * 3.8)
        .filter(|&p| {
            world.ground_at(p) != Ground::Pier || (world.land_height(p) - QUAY_LEVEL).abs() > 0.15
        })
        .map(|p| (p, world.ground_at(p), world.land_height(p)))
        .collect();
    assert!(
        off.is_empty(),
        "mole deck missing or off quay level: {off:?}"
    );
}

#[test]
fn parikia_has_its_norfolk_pine_standing_clear() {
    let world = real_world();
    let pines: Vec<_> = world
        .trees()
        .filter(|t| t.kind == TreeKind::Araucaria)
        .collect();
    assert_eq!(pines.len(), 1, "one surveyed Norfolk Island pine");
    let pine = pines[0];
    assert!(
        pine.pos.distance(Vec2::new(357.0, 193.5)) < 0.5,
        "at {}",
        pine.pos
    );
    assert!((0.3..0.4).contains(&pine.trunk), "trunk {}", pine.trunk);
    let crowded: Vec<_> = world
        .trees()
        .filter(|t| t.kind != TreeKind::Araucaria && t.pos.distance(pine.pos) < 3.0)
        .map(|t| (t.kind, t.pos))
        .collect();
    assert!(crowded.is_empty(), "trees under the pine: {crowded:?}");
    // Its trunk is solid like any tree's: a walker is stopped at it.
    let state = exploring_at(
        &world,
        pine.pos.x - 3.0,
        pine.pos.y,
        world.land_height(pine.pos - Vec2::X * 3.0),
    );
    let (end, _) = hold(&world, state, Vec2::X, Pace::Walk, 3.0);
    let x = match &end.phase {
        Phase::Exploring(e) => e.player.pos.x,
        Phase::Title => f32::MAX,
    };
    assert!(
        x < pine.pos.x - pine.trunk,
        "walked through the trunk to x {x}"
    );
}

#[test]
fn parikia_has_the_home_with_its_roof_terrace() {
    let world = real_world();
    let home = world
        .buildings()
        .find(|b| b.id == 1_474_966_089)
        .expect("the home, OSM 1474966089");
    let parapets: Vec<_> = home
        .parts
        .iter()
        .filter(|p| p.kind == RoofPartKind::Parapet)
        .collect();
    let rooms: Vec<_> = home
        .parts
        .iter()
        .filter(|p| p.kind == RoofPartKind::Rooftop)
        .collect();
    assert!(parapets.len() >= 4, "{} parapet walls", parapets.len());
    assert!(rooms.len() >= 2, "{} rooftop rooms and stacks", rooms.len());
    for p in &parapets {
        let h = p.top - home.top;
        assert!((0.9..1.1).contains(&h), "parapet {h} m");
    }
    // The terrace is about 6.5 m above the street at the door (the spawn is in the street outside).
    let street = world.land_height(world.spawn.pos);
    assert!(
        (5.8..7.2).contains(&(home.top - street)),
        "terrace {} m above the street",
        home.top - street
    );
    // The studio stands at least 2.5 m above the terrace, which surrounds it.
    let studio = rooms
        .iter()
        .filter(|r| {
            crate::geom::bounds(&r.footprint)
                .1
                .distance(crate::geom::bounds(&r.footprint).0)
                > 3.0
        })
        .map(|r| r.top - home.top)
        .fold(0.0_f32, f32::max);
    assert!((2.5..3.0).contains(&studio), "studio {studio} m");
}

#[test]
fn the_start_terrace_reaches_the_roof_over_the_back_wing() {
    // From the terrace in front of the rooftop rooms, past the boiler room, onto the roof over the
    // back wing (the way through is about 1.3 m wide).
    let world = real_world();
    let home = world
        .buildings()
        .find(|b| b.id == 1_474_966_089)
        .expect("the home, OSM 1474966089");
    // the drawing's frame: in from the street wall, and along it towards the SE
    let inward = Vec2::new(0.7234, 0.6904);
    let along = Vec2::new(0.6904, -0.7234);
    let start = Vec2::new(398.21, 169.54);
    let state = exploring_at(&world, start.x, start.y, home.top);
    let (state, _) = hold(&world, state, inward, Pace::Walk, 5.0 / WALK_SPEED);
    let (end, _) = hold(&world, state, along, Pace::Walk, 2.4 / WALK_SPEED);
    let pos = match &end.phase {
        Phase::Exploring(e) => e.player.pos,
        Phase::Title => glam::Vec3::ZERO,
    };
    let walked = pos.xy() - start;
    assert!(
        walked.dot(inward) > 4.5,
        "stopped {} m in",
        walked.dot(inward)
    );
    assert!(
        walked.dot(along) > 2.0,
        "stopped {} m along",
        walked.dot(along)
    );
    assert!(
        (pos.z - home.top).abs() < 0.3,
        "left the terrace: z {} vs {}",
        pos.z,
        home.top
    );
}

// --- the surveyed shore: quay lines and pier outlines over the raster ----------------------------

/// The test world with a quay line at x = 31 (half a cell into the raster's sea, water east), a
/// pier 33..45 × -2..1 off it, and an L-shaped quay round the corner (31, 20) → (50, 20).
fn shore_world() -> World {
    let json: Value = serde_json::from_str(&test_world_json()).expect("test world json");
    let mut file = json.as_object().cloned().expect("an object");
    file.insert("seawalls".into(), json!([[[31, -50], [31, 20], [50, 20]]]));
    file.insert(
        "piers".into(),
        json!([{ "id": 1, "kind": "Pier", "shape": { "kind": "Area", "polygon": [[33, -2], [45, -2], [45, 1], [33, 1]] } }]),
    );
    World::from_json(&Value::Object(file).to_string()).expect("shore world parses")
}

#[test]
fn a_quay_line_decides_land_and_water_finer_than_the_raster() {
    let world = shore_world();
    let at = |x: f32, y: f32| world.ground_at(Vec2::new(x, y));
    // The raster changes at x = 30; the quay line at 31 decides within its reach.
    assert_eq!(
        at(30.5, 0.0),
        Ground::Land(Cover::Paved),
        "raster sea on the land side"
    );
    assert_eq!(at(30.9, -10.0), Ground::Land(Cover::Paved));
    assert_eq!(at(31.1, -10.0), Ground::Sea, "just off the quay");
    assert_eq!(
        at(29.0, -10.0),
        Ground::Land(Cover::Paved),
        "raster land stays land"
    );
    // Beyond its reach the raster decides again.
    assert_eq!(at(36.0, -20.0), Ground::Sea);
    // Round the corner: north of y = 20 is land, the corner's outside is water.
    assert_eq!(at(40.0, 20.5), Ground::Land(Cover::Paved));
    assert_eq!(at(40.0, 19.5), Ground::Sea);
    assert_eq!(at(31.5, 19.5), Ground::Sea, "inside the water quadrant");
    assert_eq!(
        at(30.0, 21.0),
        Ground::Land(Cover::Paved),
        "behind the corner"
    );
    assert_eq!(at(31.5, 20.5), Ground::Land(Cover::Paved));
}

#[test]
fn a_pier_is_its_outline() {
    let world = shore_world();
    let at = |x: f32, y: f32| world.ground_at(Vec2::new(x, y));
    assert_eq!(at(40.0, 0.0), Ground::Pier);
    assert_eq!(at(44.9, 0.9), Ground::Pier);
    assert_eq!(at(40.0, 1.2), Ground::Sea, "just off the deck");
    assert_eq!(at(45.2, 0.0), Ground::Sea);
}

#[test]
fn walking_off_the_quay_edge_is_a_splash_at_the_line() {
    let world = shore_world();
    let state = exploring_at(&world, 28.0, -20.0, 0.0);
    let (state, effects) = hold(&world, state, Vec2::X, Pace::Run, 1.6);
    let p = explore(&state).player;
    assert!(effects.contains(&Effect::Splashed), "{p:?}");
    assert!(p.pos.x > 31.0, "fell in at {}", p.pos.x);
}

#[test]
fn parikia_quays_and_piers_are_where_the_lines_are() {
    let world = real_world();
    let quays = world.shore().quays();
    assert!(quays.len() >= 6, "{} quay lines", quays.len());
    let off: Vec<_> = quays
        .iter()
        .flat_map(|line| line.windows(2).map(|w| (w[0], w[1])))
        .flat_map(|(a, b)| {
            let n = (b - a).length();
            let along = (b - a) / n;
            let right = Vec2::new(along.y, -along.x);
            (1..(n as usize).saturating_sub(1)).map(move |k| (a + along * k as f32, right))
        })
        .filter(|&(p, right)| {
            let water = world.ground_at(p + right * 0.3);
            let land = world.ground_at(p - right * 0.3);
            !matches!(water, Ground::Sea | Ground::Pier) || matches!(land, Ground::Sea)
        })
        .map(|(p, _)| p)
        .collect();
    assert!(off.is_empty(), "quay edge not where its line is at {off:?}");
    // The fishing harbour: its south quay, its mole's deck, its basin.
    let at = |x: f32, y: f32| world.ground_at(Vec2::new(x, y));
    assert_eq!(
        at(300.0, 210.0),
        Ground::Land(Cover::Paved),
        "fishing-harbour quay"
    );
    assert_eq!(at(300.0, 216.0), Ground::Sea, "fishing-harbour basin");
    assert_eq!(at(300.0, 254.0), Ground::Pier, "the mole's deck");
    // The marina's jetty is 3 m wide; its water either side.
    assert_eq!(at(182.0, 180.0), Ground::Pier, "marina jetty");
    assert_eq!(at(178.0, 180.0), Ground::Sea);
    assert_eq!(at(186.5, 180.0), Ground::Sea);
}

#[test]
#[ignore = "debug aid: prints the ground around the home"]
fn dump_neighbourhood() {
    let world = real_world();
    for j in (0..70).rev() {
        let y = 150.0 + 2.0 * j as f32;
        let row: String = (0..80)
            .map(|i| {
                let p = Vec2::new(290.0 + 2.0 * i as f32, y);
                let z = world.land_height(p);
                if inside_any_wall(&world, glam::Vec3::new(p.x, p.y, z)) {
                    '#'
                } else {
                    match world.ground_at(p) {
                        Ground::Sea => '~',
                        g => format!("{g:?}").chars().next().unwrap_or('?'),
                    }
                }
            })
            .collect();
        println!("{y:5.0} {row}");
    }
}

// --- the part of town that is drawn in full ---------------------------------------------------------

fn fenced_world() -> World {
    let json =
        test_world_json().replacen('{', r#"{ "stroll": { "centre": [0, 0], "radius": 6 },"#, 1);
    World::from_json(&json).expect("a world with a stroll parses")
}

/// Run for some seconds from `start` in one direction; the player at the end and all effects.
fn run_towards(
    world: &World,
    start: Vec2,
    dir: Vec2,
    seconds: u32,
) -> (crate::Player, Vec<Effect>) {
    let events = [
        Event::Start,
        Event::Teleport {
            x: start.x,
            y: start.y,
            below: None,
        },
        Event::Move {
            x: dir.x,
            y: dir.y,
            pace: Pace::Run,
        },
    ]
    .into_iter()
    .chain((0..seconds * 60).map(|_| Event::Tick { dt: 1.0 / 60.0 }));
    let (state, effects) = update_all(world, init(1), events);
    match state.phase {
        Phase::Exploring(explore) => (explore.player, effects),
        Phase::Title => panic!("the stroll never began"),
    }
}

#[test]
fn the_edge_of_the_stroll_stops_you_and_says_so_once() {
    let world = fenced_world();
    let (player, effects) = run_towards(&world, Vec2::new(-2.0, 0.0), Vec2::new(-1.0, 0.0), 6);
    assert!(
        (player.pos.xy().length() - 6.0).abs() < 0.01,
        "{:?}",
        player.pos
    );
    let told = effects.iter().filter(|e| **e == Effect::TurnedBack).count();
    assert_eq!(told, 1);
}

#[test]
fn along_the_edge_you_slide_instead_of_sticking() {
    let world = fenced_world();
    let (player, _) = run_towards(&world, Vec2::new(-5.5, 0.0), Vec2::new(-0.7, 0.7), 2);
    assert!(player.pos.y > 2.0, "{:?}", player.pos);
    assert!(player.pos.xy().length() < 6.01);
}

#[test]
fn without_a_stroll_the_whole_map_is_open() {
    let (player, effects) =
        run_towards(&test_world(), Vec2::new(-2.0, 0.0), Vec2::new(-1.0, 0.0), 3);
    assert!(player.pos.x < -6.0, "{:?}", player.pos);
    assert!(!effects.contains(&Effect::TurnedBack));
}
