# Experiments

One directory per experiment, created with `scripts/new-experiment.sh <name>`.
Each experiment is self-contained (own Cargo workspace, own lockfile, own web package)
and must be buildable on its own. See the root `CLAUDE.md` for conventions.

| Experiment | Targets | Status | Summary |
|------------|---------|--------|---------|
| [air-pocket](air-pocket/) | web, native | prototype | Single-screen platformer in the spirit of Manic Miner: collect, beat the air supply, reach the lift. Turns 3D in cavern 3; cavern 4 throws you around with giant horns, cavern 5 is a tower to walk round, cavern 6 a mine two screens deep |
| [paros](paros/) | web | prototype | 3D third-person adventure in Parikia, Paros, built on real OpenStreetMap buildings; free-running movement, meet the locals |
| [arcweld](arcweld/) | web | prototype | Weld glowing circuits across orbital scrapyards with a little salvage robot. Claim the deck before the storm burns your trail. |
| [paros-godot](paros-godot/) | native (Windows on Arm first; Godot) | prototype | The ground around the home in Parikia, rebuilt to look real: a town generated from the map, light baked in Blender, drawn by Godot 4 over the Rust rules |
