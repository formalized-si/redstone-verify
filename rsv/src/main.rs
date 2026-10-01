//! rsv — redstone verification helper built on MCHPRS.
//!
//!   rsv build  <layout.rsl> <out.schem>   layout -> settled world -> Sponge schematic
//!   rsv graph  <layout.rsl>               redpiler CompileGraph as JSON (the "ISA model")
//!   rsv cosim  <layout.rsl> [--backend redstone|redpiler] [--max-ticks N] [--exhaustive]
//!              [--vectors v,...] [--samples K] [--random-only]
//!                                         truth table from the engine (oracle): all vectors up to
//!                                         16 inputs (26 with --exhaustive), else the 2n+2 structured
//!                                         vectors (all-zero, all-one, walking one, walking zero)
//!                                         followed by K = 4096 fixed pseudo-random ones, deduplicated
//!   rsv stats  <layout.rsl>               size metrics
//!   rsv blocks <layout.rsl> [--vector N]  block states (after switching on the levers of N and settling)
//!   rsv trace  <layout.rsl> --seq v0,v1,... --hold K [--backend redstone|redpiler] [--log]
//!                                         per-tick trace: set the levers to v0, record the state,
//!                                         run K redstone ticks recording after each, then v1, ...
//!                                         --log: vanilla-port: every fired tick entry and what it
//!                                         scheduled; redpiler: the backend's forward links (writes
//!                                         and removes ./backend_graph.dot)
//!   rsv osc    <layout> [--vector N] [--ticks T] [--graph]
//!                                         diagnosis of a layout that does not settle: the
//!                                         components that still change state (vanilla-port engine)
//!
//! Layout format (.rsl): see docs/RSL.md. Rows are z (north -> south), tokens are x
//! (west -> east), `layer` sections are y = 1, 2, ... ; y = 0 is an automatic
//! sandstone floor under every component that needs support.
//! A layout file that starts with `{` is an import manifest (`.rsi`, epoch 1): a third-party
//! structure file plus an I/O map, see import.rs.

use anyhow::{Context, Result, anyhow, bail};
use mchprs_blocks::blocks::{Block, Comparator, ComparatorMode, LeverFace, Repeater};
use mchprs_blocks::{BlockDirection, BlockPos};
use mchprs_redpiler::compile_graph::{LinkType, NodeType};
use mchprs_redpiler::passes::{PassRegistry, build_pass_pipeline};
use mchprs_redpiler::{BackendVariant, Compiler, CompilerInput, CompilerOptions, TaskMonitor};
use mchprs_world::World;
use mchprs_world::testing::TestWorld;
use serde_json::{Value, json};
use std::collections::BTreeMap;
use std::sync::Arc;

mod import;

#[derive(Clone, Debug)]
enum Cell {
    Air,
    Solid,
    Wire,
    Torch,
    WallTorch(BlockDirection),
    Repeater(u8, BlockDirection), // delay, output direction
    Comparator(ComparatorMode, BlockDirection), // output direction
    Lever(String),
    WallLever(String, BlockDirection), // facing: points away from the block it hangs on
    Lamp(String),
}

struct Layout {
    name: String,
    auto_floor: bool,
    cells: Vec<(BlockPos, Cell)>,
    probes: Vec<(String, BlockPos)>, // observer outputs (`tok@name`, epoch 1)
    max: BlockPos,
}

fn dir(c: char) -> Result<BlockDirection> {
    Ok(match c {
        'N' => BlockDirection::North,
        'S' => BlockDirection::South,
        'E' => BlockDirection::East,
        'W' => BlockDirection::West,
        _ => bail!("bad direction {c}"),
    })
}

/// A token, optionally with `@name`: the component is observer output `name` (epoch 1).
fn parse_token_probe(t: &str) -> Result<(Cell, Option<String>)> {
    let Some((base, name)) = t.split_once('@') else {
        return Ok((parse_token(t)?, None));
    };
    let cell = parse_token(base)?;
    if !matches!(cell, Cell::Wire | Cell::Torch | Cell::WallTorch(_) | Cell::Repeater(..) | Cell::Comparator(..)) {
        bail!("`@{name}` (observer output) only on a wire, torch, repeater or comparator: `{t}`");
    }
    Ok((cell, Some(name.to_string())))
}

fn parse_token(t: &str) -> Result<Cell> {
    let ch: Vec<char> = t.chars().collect();
    Ok(match t {
        "." => Cell::Air,
        "#" => Cell::Solid,
        "w" => Cell::Wire,
        "t" => Cell::Torch,
        _ if t.starts_with("L:") => Cell::Lever(t[2..].to_string()),
        _ if t.starts_with("O:") => Cell::Lamp(t[2..].to_string()),
        _ if ch.len() > 3 && ch[0] == 'L' && ch[2] == ':' => Cell::WallLever(t[3..].to_string(), dir(ch[1])?),
        _ if ch.len() == 2 && ch[0] == 't' => Cell::WallTorch(dir(ch[1])?),
        _ if ch.len() == 3 && ch[0] == 'r' => {
            let d = ch[1].to_digit(10).ok_or_else(|| anyhow!("bad delay in {t}"))? as u8;
            if !(1..=4).contains(&d) {
                bail!("repeater delay must be 1..4: {t}");
            }
            Cell::Repeater(d, dir(ch[2])?)
        }
        _ if ch.len() == 2 && ch[0] == 'c' => Cell::Comparator(ComparatorMode::Compare, dir(ch[1])?),
        _ if ch.len() == 2 && ch[0] == 's' => Cell::Comparator(ComparatorMode::Subtract, dir(ch[1])?),
        _ => bail!("unknown token `{t}`"),
    })
}

fn parse_layout(src: &str) -> Result<Layout> {
    let mut name = String::from("circuit");
    let mut auto_floor = true;
    let mut layers: Vec<Vec<Vec<String>>> = Vec::new();
    for raw in src.lines() {
        let line = raw.split('%').next().unwrap().trim_end();
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        if let Some(v) = trimmed.strip_prefix("name:") {
            name = v.trim().to_string();
        } else if let Some(v) = trimmed.strip_prefix("floor:") {
            auto_floor = v.trim() != "none";
        } else if trimmed == "layer" {
            layers.push(Vec::new());
        } else {
            let layer = layers.last_mut().ok_or_else(|| anyhow!("grid row before `layer`"))?;
            layer.push(trimmed.split_whitespace().map(String::from).collect());
        }
    }
    if layers.is_empty() {
        bail!("no layers");
    }
    let mut cells = Vec::new();
    let mut probes = Vec::new();
    let mut max = BlockPos::new(0, 0, 0);
    for (li, layer) in layers.iter().enumerate() {
        for (z, row) in layer.iter().enumerate() {
            for (x, tok) in row.iter().enumerate() {
                let (cell, probe) =
                    parse_token_probe(tok).with_context(|| format!("layer {} row {} col {}", li + 1, z, x))?;
                let pos = BlockPos::new(x as i32, li as i32 + 1, z as i32);
                max = BlockPos::new(max.x.max(pos.x), max.y.max(pos.y), max.z.max(pos.z));
                cells.push((pos, cell));
                if let Some(n) = probe {
                    probes.push((n, pos));
                }
            }
        }
    }
    probes.sort_by(|a, b| a.0.cmp(&b.0));
    Ok(Layout { name, auto_floor, cells, probes, max })
}

fn needs_support(c: &Cell) -> bool {
    matches!(c, Cell::Wire | Cell::Torch | Cell::Repeater(..) | Cell::Comparator(..) | Cell::Lever(_))
}

struct Built {
    world: TestWorld,
    levers: Vec<(String, BlockPos)>,
    lamps: Vec<(String, BlockPos)>,
    probes: Vec<(String, BlockPos)>, // observer outputs: strength of the component > 0 (epoch 1)
    bounds: (BlockPos, BlockPos),
}

impl Built {
    /// All outputs sorted by name: (name, position, is observer output). Without observer outputs
    /// this is exactly `lamps`.
    fn outputs(&self) -> Vec<(String, BlockPos, bool)> {
        let mut v: Vec<(String, BlockPos, bool)> = self.lamps.iter().map(|(n, p)| (n.clone(), *p, false))
            .chain(self.probes.iter().map(|(n, p)| (n.clone(), *p, true))).collect();
        v.sort_by(|a, b| a.0.cmp(&b.0));
        v
    }
}

/// Output values: lamps lit, observer outputs strength > 0 (`entity`: comparator block entity).
fn read_outputs(w: &TestWorld, outs: &[(String, BlockPos, bool)], entity: bool) -> Vec<bool> {
    outs.iter().map(|(_, p, probe)| if *probe { strength_at(w, *p, entity) > 0 } else { lamp_lit(w, *p) }).collect()
}

fn tick_redstone(world: &mut TestWorld) {
    tick_redstone_log(world, None);
}

/// One redstone tick on the vanilla-port engine. With `log`, every processed tick entry is
/// recorded as {"fire": id, "prio": p, "sched": [[id, delay, prio], ...]}: the entries that the
/// tick appended to the queue, in scheduling order (ids from the position map; unknown
/// positions as [x, y, z]). Logging does not change what is simulated.
fn tick_redstone_log(world: &mut TestWorld, mut log: Option<(&BTreeMap<(i32, i32, i32), u64>, &mut Vec<Value>)>) {
    world.to_be_ticked.sort_by_key(|e| (e.ticks_left, e.tick_priority));
    for pending in &mut world.to_be_ticked {
        pending.ticks_left = pending.ticks_left.saturating_sub(1);
    }
    while world.to_be_ticked.first().map_or(1, |e| e.ticks_left) == 0 {
        let entry = world.to_be_ticked.remove(0);
        let before = world.to_be_ticked.len();
        mchprs_redstone::tick(world.get_block(entry.pos), world, entry.pos);
        if let Some((ids, out)) = log.as_mut() {
            let sched = new_entries(world, before, ids);
            out.push(json!({"fire": pos_id(ids, entry.pos), "prio": entry.tick_priority as u8, "sched": sched}));
        }
    }
}

fn pos_id(ids: &BTreeMap<(i32, i32, i32), u64>, p: BlockPos) -> Value {
    match ids.get(&(p.x, p.y, p.z)) {
        Some(i) => json!(i),
        None => json!([p.x, p.y, p.z]),
    }
}

fn new_entries(world: &TestWorld, before: usize, ids: &BTreeMap<(i32, i32, i32), u64>) -> Vec<Value> {
    world.to_be_ticked[before..].iter()
        .map(|e| json!([pos_id(ids, e.pos), e.ticks_left, e.tick_priority as u8]))
        .collect()
}

/// Tick until no scheduled ticks remain. Returns Some(ticks) or None if it never settles.
fn settle(world: &mut TestWorld, max_ticks: usize) -> Option<usize> {
    for t in 0..max_ticks {
        if world.to_be_ticked.is_empty() {
            return Some(t);
        }
        tick_redstone(world);
    }
    if world.to_be_ticked.is_empty() { Some(max_ticks) } else { None }
}

/// Reject layouts a player could not build in vanilla. MCHPRS' engine crate does not pop off
/// unsupported blocks (that lives in mchprs_core::interaction::is_valid_position), so without
/// this check a floating wire is simulated as if it were attached, and the two MCHPRS backends
/// may disagree on it. Rules follow is_valid_position, plus the vanilla wall-torch rule.
fn check_placement(l: &Layout, w: &TestWorld) -> Result<()> {
    let mut errors = Vec::new();
    for (p, c) in &l.cells {
        let (support, what) = match c {
            Cell::Wire | Cell::Torch | Cell::Repeater(..) | Cell::Comparator(..) | Cell::Lever(_) => {
                (BlockPos::new(p.x, p.y - 1, p.z), "below")
            }
            Cell::WallTorch(d) | Cell::WallLever(_, d) => {
                let o = d.opposite();
                let (dx, dz) = match o {
                    BlockDirection::North => (0, -1),
                    BlockDirection::South => (0, 1),
                    BlockDirection::East => (1, 0),
                    BlockDirection::West => (-1, 0),
                };
                (BlockPos::new(p.x + dx, p.y, p.z + dz), "behind")
            }
            _ => continue,
        };
        let b = w.get_block(support);
        if !b.is_cube() {
            errors.push(format!(
                "layer {} row {} col {}: {:?} needs a full block {what} at {:?}, found {:?}",
                p.y, p.z, p.x, c, [support.x, support.y, support.z], b
            ));
        }
    }
    let mut seen: BTreeMap<&str, usize> = BTreeMap::new();
    for (_, c) in &l.cells {
        if let Cell::Lever(n) | Cell::WallLever(n, _) | Cell::Lamp(n) = c {
            *seen.entry(n.as_str()).or_default() += 1;
        }
    }
    for (n, _) in &l.probes {
        *seen.entry(n.as_str()).or_default() += 1;
    }
    for (n, k) in seen {
        if k > 1 {
            errors.push(format!("port name `{n}` used by {k} levers/lamps"));
        }
    }
    if errors.is_empty() { Ok(()) } else { bail!("unbuildable layout:\n  {}", errors.join("\n  ")) }
}

fn build(l: &Layout) -> Result<Built> {
    let cx = (l.max.x + 1 + 15) / 16;
    let cz = (l.max.z + 1 + 15) / 16;
    let cy = (l.max.y + 1 + 15) / 16;
    let mut w = TestWorld::new(cx.max(1), cy.max(1), cz.max(1));
    let mut levers = Vec::new();
    let mut lamps = Vec::new();
    if l.auto_floor {
        for (p, c) in &l.cells {
            if p.y == 1 && needs_support(c) {
                w.set_block(BlockPos::new(p.x, 0, p.z), Block::Sandstone);
            }
        }
    }
    for (p, c) in &l.cells {
        let b = match c {
            Cell::Air => continue,
            Cell::Solid => Block::Sandstone,
            Cell::Wire => Block::RedstoneWire(mchprs_redstone::wire::make_cross(0)),
            Cell::Torch => Block::RedstoneTorch { lit: true },
            Cell::WallTorch(d) => Block::RedstoneWallTorch { facing: *d, lit: true },
            Cell::Repeater(d, out) => Block::Repeater(Repeater {
                delay: *d,
                facing: out.opposite(), // MC: repeater `facing` points at its input
                ..Default::default()
            }),
            Cell::Comparator(m, out) => Block::Comparator(Comparator {
                facing: out.opposite(),
                mode: *m,
                ..Default::default()
            }),
            Cell::Lever(n) => {
                levers.push((n.clone(), *p));
                Block::Lever { face: LeverFace::Floor, facing: BlockDirection::North, powered: false }
            }
            Cell::WallLever(n, d) => {
                levers.push((n.clone(), *p));
                Block::Lever { face: LeverFace::Wall, facing: *d, powered: false }
            }
            Cell::Lamp(n) => {
                lamps.push((n.clone(), *p));
                Block::RedstoneLamp { lit: false }
            }
        };
        w.set_block(*p, b);
    }
    check_placement(l, &w)?;
    // Wire shapes as a player placing them would get (connections to neighbours).
    for (p, c) in &l.cells {
        if matches!(c, Cell::Wire) {
            let s = mchprs_redstone::wire::get_state_for_placement(&w, *p);
            w.set_block(*p, Block::RedstoneWire(s));
        }
    }
    settle_all(&mut w, l.max)?;
    levers.sort_by(|a, b| a.0.cmp(&b.0));
    lamps.sort_by(|a, b| a.0.cmp(&b.0));
    let bounds = (BlockPos::new(0, 0, 0), BlockPos::new(l.max.x, l.max.y, l.max.z));
    Ok(Built { world: w, levers, lamps, probes: l.probes.clone(), bounds })
}

/// Set only by `rsv osc` (diagnosis of a layout that does not settle); every other command
/// rejects such a layout.
static ALLOW_UNSETTLED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

/// Block updates everywhere, then run to quiescence: the "all levers off" state.
fn settle_all(w: &mut TestWorld, max: BlockPos) -> Result<()> {
    for _ in 0..4 {
        for y in 0..=max.y + 1 {
            for z in 0..=max.z + 1 {
                for x in 0..=max.x + 1 {
                    let p = BlockPos::new(x, y, z);
                    mchprs_redstone::update(w.get_block(p), w, p);
                }
            }
        }
        if settle(w, 2000).is_none() {
            if ALLOW_UNSETTLED.load(std::sync::atomic::Ordering::Relaxed) {
                return Ok(());
            }
            bail!("layout does not settle with all inputs off (oscillator?)");
        }
    }
    Ok(())
}

/// `rsv osc`: the layout with every lever off (or the levers of `vector` on), run `ticks` redstone
/// ticks on the vanilla-port engine; report the components whose state changes in the second half
/// (the oscillating ones) with their state sequence, and whether the world settled.
fn osc_json(b: &Built, vector: u32, ticks: usize) -> Value {
    let mut w = b.world.clone();
    for (i, (_, p)) in b.levers.iter().enumerate() {
        if vector >> i & 1 == 1 {
            mchprs_redstone::on_use(w.get_block(*p), &mut w, *p);
        }
    }
    let (lo, hi) = b.bounds;
    let mut comps = Vec::new();
    for y in lo.y..=hi.y {
        for z in lo.z..=hi.z {
            for x in lo.x..=hi.x {
                let p = BlockPos::new(x, y, z);
                let k = match w.get_block(p) {
                    Block::RedstoneWire(_) => "wire",
                    Block::RedstoneTorch { .. } | Block::RedstoneWallTorch { .. } => "torch",
                    Block::Repeater(_) => "repeater",
                    Block::Comparator(_) => "comparator",
                    Block::RedstoneLamp { .. } => "lamp",
                    _ => continue,
                };
                comps.push((p, k));
            }
        }
    }
    let mut hist: Vec<Vec<u8>> = Vec::new();
    for _ in 0..ticks {
        tick_redstone(&mut w);
        hist.push(comps.iter().map(|(p, _)| strength_at(&w, *p, true)).collect());
    }
    let half = ticks / 2;
    let toggling: Vec<Value> = comps.iter().enumerate()
        .filter(|(k, _)| hist[half..].iter().any(|h| h[*k] != hist[half][*k]))
        .map(|(k, (p, t))| json!({"pos": [p.x, p.y, p.z], "type": t,
                                  "last_16_ticks": hist[ticks.saturating_sub(16)..].iter().map(|h| h[k]).collect::<Vec<_>>()}))
        .collect();
    json!({"vector": vector, "ticks": ticks, "settled": w.to_be_ticked.is_empty(), "oscillating": toggling})
}

fn lamp_lit(w: &TestWorld, p: BlockPos) -> bool {
    matches!(w.get_block(p), Block::RedstoneLamp { lit: true })
}

fn graph_json(b: &Built) -> Value {
    let options = CompilerOptions::default();
    let registry = PassRegistry::default();
    let pipeline = build_pass_pipeline::<TestWorld>(&registry, &options);
    let input = CompilerInput { world: &b.world, bounds: b.bounds };
    let g = pipeline.run_passes(&options, &input, Default::default(), Arc::new(TaskMonitor::default()));
    let mut nodes = Vec::new();
    for idx in g.node_indices() {
        let n = &g[idx];
        let pos: Vec<Value> = n.block.iter().map(|(p, _)| json!([p.x, p.y, p.z])).collect();
        let name = n.block.iter().find_map(|(p, _)| {
            b.levers.iter().chain(b.lamps.iter()).chain(b.probes.iter()).find(|(_, q)| q == p).map(|(s, _)| s.clone())
        });
        let (ty, params) = match &n.ty {
            NodeType::Repeater { delay, facing_diode } => ("repeater", json!({"delay": delay, "facing_diode": facing_diode})),
            NodeType::Torch => ("torch", json!({})),
            NodeType::Comparator { mode, far_input, facing_diode } => (
                "comparator",
                json!({"mode": if *mode == ComparatorMode::Subtract {"subtract"} else {"compare"},
                       "far_input": far_input, "facing_diode": facing_diode}),
            ),
            NodeType::Lamp => ("lamp", json!({})),
            NodeType::Lever => ("lever", json!({})),
            NodeType::Wire => ("wire", json!({})),
            NodeType::Constant => ("constant", json!({})),
            other => ("unsupported", json!({"debug": format!("{other:?}")})),
        };
        let inputs: Vec<Value> = g
            .edges(idx, mchprs_redpiler::compile_graph::Direction::Incoming)
            .map(|e| {
                json!({"src": e.source().index(), "ss": e.weight().ss,
                       "side": e.weight().ty == LinkType::Side})
            })
            .collect();
        nodes.push(json!({
            "id": idx.index(), "type": ty, "params": params, "pos": pos, "name": name,
            "state": {"powered": n.state.powered, "locked": n.state.repeater_locked,
                      "output_strength": n.state.output_strength},
            "inputs": inputs
        }));
    }
    let mut g = json!({"nodes": nodes,
           "inputs": b.levers.iter().map(|(n, _)| n).collect::<Vec<_>>(),
           "outputs": b.outputs().iter().map(|(n, _, _)| n.clone()).collect::<Vec<_>>()});
    if !b.probes.is_empty() {
        // observer outputs (epoch 1): name -> id of the graph node at that position; the key is
        // absent otherwise, so graph.json of a layout without observer outputs is unchanged
        let mut obs = serde_json::Map::new();
        for (n, p) in &b.probes {
            let id = g["nodes"].as_array().unwrap().iter()
                .find(|x| x["pos"].as_array().unwrap().iter().any(|q| *q == json!([p.x, p.y, p.z])))
                .map(|x| x["id"].clone());
            obs.insert(n.clone(), id.unwrap_or(Value::Null));
        }
        g["observers"] = Value::Object(obs);
    }
    g
}

fn stats_json(l: &Layout, b: &Built) -> Value {
    let mut counts: BTreeMap<&str, usize> = BTreeMap::new();
    let mut blocks = 0;
    for (_, c) in &l.cells {
        let k = match c {
            Cell::Air => continue,
            Cell::Solid => "solid",
            Cell::Wire => "wire",
            Cell::Torch | Cell::WallTorch(_) => "torch",
            Cell::Repeater(..) => "repeater",
            Cell::Comparator(..) => "comparator",
            Cell::Lever(_) | Cell::WallLever(..) => "lever",
            Cell::Lamp(_) => "lamp",
        };
        *counts.entry(k).or_default() += 1;
        blocks += 1;
    }
    let floor = if l.auto_floor { l.cells.iter().filter(|(p, c)| p.y == 1 && needs_support(c)).count() } else { 0 };
    let (lo, hi) = b.bounds;
    json!({"name": l.name, "blocks": blocks + floor, "floor_blocks": floor, "by_type": counts,
           "bbox": [hi.x - lo.x + 1, hi.y - lo.y + 1, hi.z - lo.z + 1],
           "volume": (hi.x - lo.x + 1) * (hi.y - lo.y + 1) * (hi.z - lo.z + 1)})
}

/// The 2n+2 structured vectors, in this order: all-zero, all-one, walking one (bit k alone on, k = 0..n-1),
/// walking zero (bit k alone off). Bit k is the k-th lever in name order.
fn structured_vectors(n: usize) -> Vec<u32> {
    let full: u32 = if n >= 32 { u32::MAX } else { (1u32 << n) - 1 };
    let mut v = vec![0, full];
    v.extend((0..n).map(|k| 1u32 << k));
    v.extend((0..n).map(|k| full ^ (1u32 << k)));
    v
}

/// `samples` pseudo-random n-bit vectors: xorshift64 with a fixed seed (the same sequence since epoch 0).
fn random_vectors(n: usize, samples: usize) -> Vec<u32> {
    let mut x: u64 = 0x9e3779b97f4a7c15;
    let mask: u64 = if n >= 32 { u32::MAX as u64 } else { (1u64 << n) - 1 };
    (0..samples).map(|_| { x ^= x << 13; x ^= x >> 7; x ^= x << 17; (x & mask) as u32 }).collect()
}

/// Vector set of `rsv cosim`:
///   --vectors v,...     exactly those vectors;
///   n <= 16 or --exhaustive: all 2^n vectors in counting order;
///   otherwise           the 2n+2 structured vectors, then the `samples` pseudo-random ones, each vector
///                       once (first occurrence kept); `--random-only` drops the structured part, which
///                       gives the epoch-0.1 sample without its duplicates (tools/baselines.py `random`).
/// Deterministic: the same layout always gets the same vectors in the same order.
fn cosim(b: &Built, backend: &str, max_ticks: usize, samples: usize, only: Option<Vec<u32>>, force_all: bool,
         random_only: bool) -> Result<Value> {
    let n = b.levers.len();
    if n > 32 {
        bail!("{n} inputs: at most 32 supported");
    }
    if force_all && n > 26 {
        bail!("--exhaustive with {n} inputs: at most 26 supported");
    }
    let exhaustive = (n <= 16 || force_all) && only.is_none();
    let sampled = !exhaustive && only.is_none();
    let (mut n_structured, mut n_random) = (0, 0);
    let vectors: Vec<u32> = if let Some(v) = only {
        v
    } else if exhaustive {
        (0u32..(1 << n)).collect()
    } else {
        let mut seen = std::collections::HashSet::new();
        let s: Vec<u32> = if random_only { Vec::new() } else { structured_vectors(n) };
        let s: Vec<u32> = s.into_iter().filter(|v| seen.insert(*v)).collect();
        let r: Vec<u32> = random_vectors(n, samples).into_iter().filter(|v| seen.insert(*v)).collect();
        (n_structured, n_random) = (s.len(), r.len());
        s.into_iter().chain(r).collect()
    };
    let mut rows = Vec::new();
    let outputs = b.outputs();
    for bits in vectors {
        let mut w = b.world.clone();
        let mut out_hist: Vec<Vec<bool>> = Vec::new();
        let read = |w: &TestWorld| read_outputs(w, &outputs, backend == "redstone");
        let (quiet, settle_t);
        match backend {
            "redstone" => {
                for (i, (_, p)) in b.levers.iter().enumerate() {
                    if bits >> i & 1 == 1 {
                        mchprs_redstone::on_use(w.get_block(*p), &mut w, *p);
                    }
                }
                out_hist.push(read(&w));
                let mut t = 0;
                while !w.to_be_ticked.is_empty() && t < max_ticks {
                    tick_redstone(&mut w);
                    out_hist.push(read(&w));
                    t += 1;
                }
                quiet = w.to_be_ticked.is_empty();
                settle_t = t;
            }
            "redpiler" => {
                let mut c = Compiler::default();
                let opts = CompilerOptions { backend_variant: BackendVariant::Direct, ..Default::default() };
                let max = BlockPos::new(b.world.x_size * 16 - 1, b.world.y_size * 16 - 1, b.world.z_size * 16 - 1);
                c.compile(&w, (BlockPos::new(0, 0, 0), max), opts, w.to_be_ticked.clone(), Default::default());
                for (i, (_, p)) in b.levers.iter().enumerate() {
                    if bits >> i & 1 == 1 {
                        c.on_use_block(*p);
                    }
                }
                c.flush(&mut w);
                out_hist.push(read(&w));
                for _ in 0..max_ticks {
                    c.tick();
                    c.flush(&mut w);
                    out_hist.push(read(&w));
                }
                // redpiler exposes no queue: "settled" = unchanged for the last half of the run
                let last = out_hist.last().unwrap().clone();
                let lastchange = out_hist.iter().rposition(|o| *o != last).map_or(0, |i| i + 1);
                quiet = lastchange < max_ticks / 2;
                settle_t = lastchange;
            }
            _ => bail!("backend must be redstone or redpiler"),
        }
        let fin = out_hist.last().unwrap().clone();
        // hazards: output changes more than once before settling
        let mut toggles = vec![0u32; outputs.len()];
        for win in out_hist.windows(2) {
            for (k, (a, c)) in win[0].iter().zip(win[1].iter()).enumerate() {
                if a != c {
                    toggles[k] += 1;
                }
            }
        }
        let outs: BTreeMap<String, u8> =
            outputs.iter().zip(fin.iter()).map(|((name, _, _), v)| (name.clone(), *v as u8)).collect();
        rows.push(json!({"in": bits, "out": outs, "settle_ticks": settle_t, "quiet": quiet,
                         "glitches": toggles.iter().map(|t| t.saturating_sub(1)).sum::<u32>()}));
    }
    // "structured"/"random": how many of the rows (in this order) are structured and pseudo-random
    // vectors; both are 0 for an exhaustive run and for --vectors.
    Ok(json!({"backend": backend, "exhaustive": exhaustive, "sampled": sampled,
              "structured": n_structured, "random": n_random,
              "inputs": b.levers.iter().map(|(n, _)| n).collect::<Vec<_>>(),
              "outputs": outputs.iter().map(|(n, _, _)| n.clone()).collect::<Vec<_>>(),
              "rows": rows}))
}

/// Output strength of the component at `p` as the world shows it (15/0 for on/off components).
/// Comparators: the block entity when `entity` (vanilla-port backend); redpiler does not flush
/// comparator block entities, only the `powered` block state, so there it is 15/0.
fn strength_at(w: &TestWorld, p: BlockPos, entity: bool) -> u8 {
    match w.get_block(p) {
        Block::Lever { powered, .. } => mchprs_redstone::bool_to_ss(powered),
        Block::RedstoneTorch { lit } | Block::RedstoneWallTorch { lit, .. } => mchprs_redstone::bool_to_ss(lit),
        Block::Repeater(r) => mchprs_redstone::bool_to_ss(r.powered),
        Block::RedstoneLamp { lit } => mchprs_redstone::bool_to_ss(lit),
        Block::RedstoneWire(wire) => wire.power,
        Block::Comparator(c) => match w.get_block_entity(p) {
            Some(mchprs_blocks::block_entities::BlockEntity::Comparator { output_strength }) if entity => *output_strength,
            _ => mchprs_redstone::bool_to_ss(c.powered),
        },
        _ => 0,
    }
}

/// Forward links of the redpiler direct backend, from its dot export: for every node (by the
/// graph id of its block position) the consumers it updates when it changes, in the order the
/// backend updates them, as [src, [[consumer id, distance, side], ...]].
fn forward_links(dot: &str, ids: &BTreeMap<(i32, i32, i32), u64>) -> Result<Value> {
    let mut idx_id: BTreeMap<String, Value> = BTreeMap::new();
    let mut links: Vec<(String, String, u64, bool)> = Vec::new();
    for line in dot.lines() {
        let line = line.trim();
        if let Some((lhs, rest)) = line.split_once(" -> ") {
            let (dst, attrs) = rest.split_once(' ').unwrap_or((rest, ""));
            let ss: u64 = attrs.split('"').nth(1).unwrap_or("0").parse()?;
            links.push((lhs.to_string(), dst.to_string(), ss, attrs.contains("blue")));
        } else if let Some((n, rest)) = line.split_once(" [ label = ") {
            let pos = rest.rsplit_once('(').map(|(_, p)| p).unwrap_or("");
            let pos = pos.split(')').next().unwrap_or("").split(';').next().unwrap_or("");
            let v: Vec<i32> = pos.split(',').filter_map(|t| t.trim().parse().ok()).collect();
            if v.len() == 3 {
                idx_id.insert(n.to_string(), match ids.get(&(v[0], v[1], v[2])) {
                    Some(i) => json!(i),
                    None => json!(v),
                });
            }
        }
    }
    let name = |n: &str| idx_id.get(n).cloned().unwrap_or(json!(n));
    let mut out: Vec<Value> = Vec::new();
    for (src, dst, ss, side) in links {
        let (src, link) = (name(&src), json!([name(&dst), ss, side]));
        match out.last_mut() {
            Some(last) if last[0] == src => last[1].as_array_mut().unwrap().push(link),
            _ => out.push(json!([src, [link]])),
        }
    }
    Ok(Value::Array(out))
}

/// Per-tick trace. For each input vector of `seq`: toggle the levers that differ, record the
/// state ("tick 0"), then run `hold` redstone ticks and record the state after each one.
/// State = lamps (0/1, sorted by name) and the output strength of every non-wire graph node.
fn trace(b: &Built, backend: &str, seq: &[u32], hold: usize, log: bool) -> Result<Value> {
    let g = graph_json(b);
    let nodes: Vec<(u64, String, BlockPos)> = g["nodes"].as_array().unwrap().iter()
        .filter(|n| n["type"] != "wire" && !n["pos"].as_array().unwrap().is_empty())
        .map(|n| {
            let p = &n["pos"][0];
            (n["id"].as_u64().unwrap(), n["type"].as_str().unwrap().to_string(),
             BlockPos::new(p[0].as_i64().unwrap() as i32, p[1].as_i64().unwrap() as i32, p[2].as_i64().unwrap() as i32))
        })
        .collect();
    let mut w = b.world.clone();
    let outputs = b.outputs();
    let snap = |w: &TestWorld| -> Value {
        json!({"lamps": read_outputs(w, &outputs, backend == "redstone").iter().map(|v| *v as u8).collect::<Vec<_>>(),
               "ss": nodes.iter().map(|(_, _, p)| strength_at(w, *p, backend == "redstone")).collect::<Vec<_>>()})
    };
    let ids: BTreeMap<(i32, i32, i32), u64> = nodes.iter().map(|(id, _, p)| ((p.x, p.y, p.z), *id)).collect();
    let mut comp = None;
    let mut fwd = Value::Null;
    if backend == "redpiler" {
        let mut c = Compiler::default();
        // --log: the backend writes its forward links (the order in which a node's consumers are
        // updated) to ./backend_graph.dot; run from a scratch directory.
        let opts = CompilerOptions { backend_variant: BackendVariant::Direct, export_dot_graph: log, ..Default::default() };
        let max = BlockPos::new(b.world.x_size * 16 - 1, b.world.y_size * 16 - 1, b.world.z_size * 16 - 1);
        c.compile(&w, (BlockPos::new(0, 0, 0), max), opts, w.to_be_ticked.clone(), Default::default());
        if log {
            let dot = std::fs::read_to_string("backend_graph.dot").context("reading backend_graph.dot")?;
            let _ = std::fs::remove_file("backend_graph.dot");
            fwd = forward_links(&dot, &ids)?;
        }
        comp = Some(c);
    } else if backend != "redstone" {
        bail!("backend must be redstone or redpiler");
    }
    let mut cur = 0u32;
    let mut segs = Vec::new();
    for &v in seq {
        let mut uses = Vec::new();
        for (i, (_, p)) in b.levers.iter().enumerate() {
            if (v ^ cur) >> i & 1 == 1 {
                match comp.as_mut() {
                    Some(c) => c.on_use_block(*p),
                    None => {
                        let before = w.to_be_ticked.len();
                        mchprs_redstone::on_use(w.get_block(*p), &mut w, *p);
                        if log {
                            uses.push(json!({"use": pos_id(&ids, *p), "sched": new_entries(&w, before, &ids)}));
                        }
                    }
                }
            }
        }
        cur = v;
        if let Some(c) = comp.as_mut() {
            c.flush(&mut w);
        }
        let mut ticks = vec![snap(&w)];
        let mut events = vec![Value::Array(uses)];
        for _ in 0..hold {
            let mut ev = Vec::new();
            match comp.as_mut() {
                Some(c) => { c.tick(); c.flush(&mut w); }
                None => tick_redstone_log(&mut w, if log { Some((&ids, &mut ev)) } else { None }),
            }
            ticks.push(snap(&w));
            events.push(Value::Array(ev));
        }
        let pending = match comp.as_ref() { Some(_) => Value::Null, None => json!(w.to_be_ticked.len()) };
        let mut seg = json!({"in": v, "ticks": ticks, "pending_after": pending});
        if log && comp.is_none() {
            seg["events"] = Value::Array(events);
        }
        segs.push(seg);
    }
    let mut out = json!({"backend": backend, "hold": hold,
              "inputs": b.levers.iter().map(|(n, _)| n).collect::<Vec<_>>(),
              "outputs": outputs.iter().map(|(n, _, _)| n.clone()).collect::<Vec<_>>(),
              "nodes": nodes.iter().map(|(id, ty, p)| json!({"id": id, "type": ty, "pos": [p.x, p.y, p.z]})).collect::<Vec<_>>(),
              "segments": segs});
    if log {
        out["fwd"] = fwd;
    }
    Ok(out)
}

/// All non-air blocks of the built world as Minecraft block-state strings, optionally after
/// switching on the levers of `vector` and settling on the vanilla-port engine.
fn blocks_json(b: &Built, vector: Option<u32>, max_ticks: usize) -> Result<Value> {
    let mut w = b.world.clone();
    let mut quiet = true;
    if let Some(bits) = vector {
        for (i, (_, p)) in b.levers.iter().enumerate() {
            if bits >> i & 1 == 1 {
                mchprs_redstone::on_use(w.get_block(*p), &mut w, *p);
            }
        }
        quiet = settle(&mut w, max_ticks).is_some();
    }
    let (lo, hi) = b.bounds;
    let mut out = Vec::new();
    for y in lo.y..=hi.y {
        for z in lo.z..=hi.z {
            for x in lo.x..=hi.x {
                let blk = w.get_block(BlockPos::new(x, y, z));
                if matches!(blk, Block::Air) {
                    continue;
                }
                let mut props: Vec<(String, String)> =
                    blk.properties().into_iter().map(|(k, v)| (k.to_string(), v)).collect();
                props.sort();
                let state = if props.is_empty() {
                    blk.get_name().to_string()
                } else {
                    format!("{}[{}]", blk.get_name(),
                            props.iter().map(|(k, v)| format!("{k}={v}")).collect::<Vec<_>>().join(","))
                };
                out.push(json!([x, y, z, state]));
            }
        }
    }
    let pos = |v: &Vec<(String, BlockPos)>| -> Value {
        v.iter().map(|(n, p)| (n.clone(), json!([p.x, p.y, p.z]))).collect::<serde_json::Map<_, _>>().into()
    };
    let mut r = json!({"levers": pos(&b.levers), "lamps": pos(&b.lamps), "vector": vector, "settled": quiet,
              "bbox": [hi.x - lo.x + 1, hi.y - lo.y + 1, hi.z - lo.z + 1], "blocks": out});
    if !b.probes.is_empty() {
        r["observers"] = pos(&b.probes);
    }
    Ok(r)
}

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 3 {
        bail!("usage: rsv build|graph|cosim|stats <layout.rsl> [...]");
    }
    let src = std::fs::read_to_string(&args[2]).with_context(|| format!("reading {}", args[2]))?;
    if args[1] == "osc" {
        // diagnosis only: build even if the world does not settle
        ALLOW_UNSETTLED.store(true, std::sync::atomic::Ordering::Relaxed);
    }
    // `.rsi` import manifest (JSON, epoch 1) or RSL text
    let (layout, imported, built) = if src.trim_start().starts_with('{') {
        let (imp, built) = import::load(&src)?;
        (None, Some(imp), built)
    } else {
        let layout = parse_layout(&src)?;
        let built = build(&layout)?;
        (Some(layout), None, built)
    };
    match args[1].as_str() {
        "build" => {
            let out = args.get(3).ok_or_else(|| anyhow!("missing output .schem"))?;
            let (lo, hi) = built.bounds;
            let mut w = built.world.clone();
            let cb = mchprs_schematic::create_clipboard(&mut w, lo, lo, hi);
            mchprs_schematic::save_schematic(std::path::Path::new(out), &cb)?;
            println!("wrote {out}");
        }
        "graph" => println!("{}", serde_json::to_string_pretty(&graph_json(&built))?),
        "osc" => {
            let (mut vector, mut ticks) = (0u32, 200usize);
            let mut i = 3;
            while i < args.len() {
                match args[i].as_str() {
                    "--vector" => { vector = args[i + 1].parse()?; i += 2; }
                    "--ticks" => { ticks = args[i + 1].parse()?; i += 2; }
                    "--graph" => { i += 1; }
                    a => bail!("unknown arg {a}"),
                }
            }
            let mut r = osc_json(&built, vector, ticks);
            if args.iter().any(|a| a == "--graph") {
                r["graph"] = graph_json(&built);
            }
            println!("{}", serde_json::to_string(&r)?);
        }
        "blocks" => {
            let vector = match args.get(3).map(String::as_str) {
                Some("--vector") => Some(args.get(4).ok_or_else(|| anyhow!("--vector N"))?.parse::<u32>()?),
                _ => None,
            };
            println!("{}", serde_json::to_string(&blocks_json(&built, vector, 2000)?)?);
        }
        "stats" => {
            let s = match (&layout, &imported) {
                (Some(l), _) => stats_json(l, &built),
                (None, Some(imp)) => import::stats_json(imp, &built),
                _ => unreachable!(),
            };
            println!("{}", serde_json::to_string_pretty(&s)?)
        }
        "cosim" => {
            let mut backend = "redstone".to_string();
            let mut max_ticks = 200usize;
            let mut samples = 4096usize;
            let mut only: Option<Vec<u32>> = None;
            let mut force_all = false;
            let mut random_only = false;
            let mut i = 3;
            while i < args.len() {
                match args[i].as_str() {
                    "--backend" => { backend = args[i + 1].clone(); i += 2; }
                    "--max-ticks" => { max_ticks = args[i + 1].parse()?; i += 2; }
                    "--samples" => { samples = args[i + 1].parse()?; i += 2; }
                    "--exhaustive" => { force_all = true; i += 1; }
                    "--random-only" => { random_only = true; i += 1; }
                    "--vectors" => {
                        only = Some(args[i + 1].split(',').map(|x| x.parse::<u32>()).collect::<Result<_, _>>()?);
                        i += 2;
                    }
                    a => bail!("unknown arg {a}"),
                }
            }
            println!("{}", serde_json::to_string(&cosim(&built, &backend, max_ticks, samples, only, force_all, random_only)?)?);
        }
        "trace" => {
            let mut backend = "redstone".to_string();
            let mut hold = 10usize;
            let mut seq: Vec<u32> = Vec::new();
            let mut log = false;
            let mut i = 3;
            while i < args.len() {
                match args[i].as_str() {
                    "--backend" => { backend = args[i + 1].clone(); i += 2; }
                    "--hold" => { hold = args[i + 1].parse()?; i += 2; }
                    "--log" => { log = true; i += 1; }
                    "--seq" => {
                        seq = args[i + 1].split(',').map(|x| x.parse::<u32>()).collect::<Result<_, _>>()?;
                        i += 2;
                    }
                    a => bail!("unknown arg {a}"),
                }
            }
            if seq.is_empty() {
                bail!("trace needs --seq v0,v1,...");
            }
            println!("{}", serde_json::to_string(&trace(&built, &backend, &seq, hold, log)?)?);
        }
        c => bail!("unknown command {c}"),
    }
    Ok(())
}
