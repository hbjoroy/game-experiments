//! `GDExtension` shell: one node, [`game_node::ParosGame`], that owns the world and the single
//! mutable [`paros_godot_core::State`]. `GDScript` feeds it input and frame time, and reads back
//! where the player is and what the HUD should say. No game rule lives here or in `GDScript`.

// `#[gdextension]` below needs one `unsafe impl`: the entry point no GDExtension can do without.
// It is the only one; the other modules forbid unsafe code.
#![allow(unsafe_code)]

mod frame;
mod game_node;

use godot::prelude::*;

struct ParosExtension;

#[gdextension]
unsafe impl ExtensionLibrary for ParosExtension {}
