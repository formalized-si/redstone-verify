// Helper added in the redstone-pce scratch copy (not upstream): replay input vectors on
// Redstone-Compiler's own simulator (src/world/simulator.rs), with the same test bench that the
// redstone-pce import uses.
//
//   rc_sim LAYOUT.nbt BENCH.json
//   BENCH.json: {"inputs": [[x,y,z], ...]   levers in input-bit order (NBT coordinates),
//                "outputs": {"y": [x,y,z]}, "add_blocks": [[x,y,z,"minecraft:..."]], "vectors": [0,1,..]}
// Output per vector: {"in": v, "out": {..}} or {"in": v, "error": ".."}; outputs as in the
// compiler's own tests (block_is_powered): dust strength > 0, torch/lever on, block powered.
use redstone_compiler::nbt::NBTRoot;
use redstone_compiler::world::block::{Block, BlockKind, Direction};
use redstone_compiler::world::position::{DimSize, Position};
use redstone_compiler::world::simulator::Simulator;
use redstone_compiler::world::World;
use serde_json::{json, Value};

fn main() -> eyre::Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let nbt = NBTRoot::load(&args[1])?;
    let bench: Value = serde_json::from_str(&std::fs::read_to_string(&args[2])?)?;
    // NBT coordinates of everything, shifted to be non-negative
    let mut blocks: Vec<([i64; 3], Block)> = Vec::new();
    for (p, b) in nbt.to_world().blocks {
        blocks.push(([p.1 as i64, p.2 as i64, p.0 as i64], b));
    }
    for e in bench["add_blocks"].as_array().cloned().unwrap_or_default() {
        let p = [e[0].as_i64().unwrap(), e[1].as_i64().unwrap(), e[2].as_i64().unwrap()];
        let s = e[3].as_str().unwrap();
        let b = if s.starts_with("minecraft:lever") {
            // same mapping as RC's own NBT loader (src/nbt/mod.rs nbt_palette_to_block)
            let direction = if s.contains("face=floor") {
                Direction::Bottom
            } else if s.contains("face=ceiling") {
                Direction::Top
            } else if s.contains("facing=east") {
                Direction::South
            } else if s.contains("facing=west") {
                Direction::North
            } else if s.contains("facing=south") {
                Direction::West
            } else {
                Direction::East
            };
            Block { kind: BlockKind::Switch { is_on: false }, direction }
        } else {
            Block { kind: BlockKind::Cobble { on_count: 0, on_base_count: 0 }, direction: Direction::None }
        };
        blocks.push((p, b));
    }
    let mn: Vec<i64> = (0..3).map(|k| blocks.iter().map(|(p, _)| p[k]).min().unwrap()).collect();
    let mx: Vec<i64> = (0..3).map(|k| blocks.iter().map(|(p, _)| p[k]).max().unwrap()).collect();
    let pos = |p: [i64; 3]| Position((p[2] - mn[2]) as usize, (p[0] - mn[0]) as usize, (p[1] - mn[1]) as usize);
    let world = World {
        size: DimSize((mx[2] - mn[2] + 2) as usize, (mx[0] - mn[0] + 2) as usize, (mx[1] - mn[1] + 2) as usize),
        blocks: blocks.iter().map(|(p, b)| (pos(*p), *b)).collect(),
    };
    let xyz = |v: &Value| [v[0].as_i64().unwrap(), v[1].as_i64().unwrap(), v[2].as_i64().unwrap()];
    let switches: Vec<Position> = bench["inputs"].as_array().unwrap().iter().map(|v| pos(xyz(v))).collect();
    let outputs: Vec<(String, Position)> = bench["outputs"].as_object().unwrap().iter()
        .map(|(k, v)| (k.clone(), pos(xyz(v)))).collect();
    let mut rows = Vec::new();
    for v in bench["vectors"].as_array().unwrap() {
        let v = v.as_u64().unwrap();
        let row = match Simulator::from_with_limits_and_trace(&world, 256, 50_000, 0) {
            Err(e) => json!({"in": v, "error": format!("initial state: {}", e.message())}),
            Ok(mut sim) => {
                let states = switches.iter().enumerate().map(|(i, p)| (*p, v >> i & 1 == 1)).collect();
                match sim.change_state_with_limits(states, 256, 50_000) {
                    Err(e) => json!({"in": v, "error": e.to_string()}),
                    Ok(()) => {
                        let mut out = serde_json::Map::new();
                        for (n, p) in &outputs {
                            let on = match sim.world()[*p].kind {
                                BlockKind::Redstone { strength, .. } => strength > 0,
                                BlockKind::Torch { is_on } | BlockKind::Switch { is_on } => is_on,
                                BlockKind::Cobble { on_count, .. } => on_count > 0,
                                _ => false,
                            };
                            out.insert(n.clone(), json!(on as u8));
                        }
                        json!({"in": v, "out": out})
                    }
                }
            }
        };
        rows.push(row);
    }
    println!("{}", serde_json::to_string(&json!({"simulator": "redstone-compiler src/world/simulator.rs", "rows": rows}))?);
    Ok(())
}
