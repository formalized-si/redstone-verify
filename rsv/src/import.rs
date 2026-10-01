//! Imported layouts (epoch 1, docs/DECISIONS.md): a `.rsi` manifest carries a third-party structure
//! file (vanilla structure `.nbt`, Sponge `.schem` v2/v3 or `.litematic`) as base64, plus an I/O map.
//!
//! ```json
//! {"format": "rsv-import/1", "name": "rc_half_adder",
//!  "source": {"file": "half-adder.nbt", "sha256": "..."}, "data_base64": "H4sI...",
//!  "inputs":  {"a": [3, 1, 0]},                 lever positions (structure coordinates)
//!  "outputs": {"s": [4, 3, 4]},                 lamp (lamp output) or wire/torch/repeater/comparator
//!                                               (observer output: strength > 0)
//!  "add_blocks": [[x, y, z, "minecraft:lever[face=floor,facing=north]"]]}   optional test bench
//! ```
//!
//! Block rules (DECISIONS.md, epoch 1): components keep orientation/mode/delay, their dynamic state is
//! reset as the RSL builder does, wire connections are recomputed from the neighbours, full opaque
//! conductors become sandstone, everything else is "outside the subset".

use crate::{Built, settle_all};
use anyhow::{Context, Result, anyhow, bail};
use mchprs_blocks::blocks::{Block, LeverFace, RedstoneWire, RedstoneWireSide};
use mchprs_blocks::{BlockFace, BlockPos};
use mchprs_world::World;
use mchprs_world::testing::TestWorld;
use serde_json::{Value, json};
use std::collections::{BTreeMap, HashMap};

pub struct Imported {
    pub name: String,
    pub report: Value,
}

type Props = BTreeMap<String, String>;

fn b64decode(s: &str) -> Result<Vec<u8>> {
    let mut out = Vec::with_capacity(s.len() * 3 / 4);
    let (mut acc, mut bits) = (0u32, 0u32);
    for c in s.bytes() {
        let v = match c {
            b'A'..=b'Z' => c - b'A',
            b'a'..=b'z' => c - b'a' + 26,
            b'0'..=b'9' => c - b'0' + 52,
            b'+' => 62,
            b'/' => 63,
            b'=' | b'\n' | b'\r' | b' ' => continue,
            _ => bail!("bad base64 character {:?}", c as char),
        } as u32;
        acc = (acc << 6) | v;
        bits += 6;
        if bits >= 8 {
            bits -= 8;
            out.push((acc >> bits) as u8);
            acc &= (1 << bits) - 1;
        }
    }
    Ok(out)
}

fn get<'a>(m: &'a nbt::Map<String, nbt::Value>, k: &str) -> Result<&'a nbt::Value> {
    m.get(k).ok_or_else(|| anyhow!("NBT: missing tag {k}"))
}

fn as_int(v: &nbt::Value) -> Result<i64> {
    Ok(match v {
        nbt::Value::Byte(x) => *x as i64,
        nbt::Value::Short(x) => *x as i64,
        nbt::Value::Int(x) => *x as i64,
        nbt::Value::Long(x) => *x,
        _ => bail!("NBT: expected an integer, found {v:?}"),
    })
}

fn as_compound(v: &nbt::Value) -> Result<&nbt::Map<String, nbt::Value>> {
    match v {
        nbt::Value::Compound(m) => Ok(m),
        _ => bail!("NBT: expected a compound"),
    }
}

fn as_list(v: &nbt::Value) -> Result<&Vec<nbt::Value>> {
    match v {
        nbt::Value::List(l) => Ok(l),
        _ => bail!("NBT: expected a list"),
    }
}

fn xyz(v: &nbt::Value) -> Result<[i32; 3]> {
    match v {
        nbt::Value::List(l) if l.len() == 3 => Ok([as_int(&l[0])? as i32, as_int(&l[1])? as i32, as_int(&l[2])? as i32]),
        nbt::Value::IntArray(a) if a.len() == 3 => Ok([a[0], a[1], a[2]]),
        nbt::Value::Compound(m) => Ok([as_int(get(m, "x")?)? as i32, as_int(get(m, "y")?)? as i32, as_int(get(m, "z")?)? as i32]),
        _ => bail!("NBT: expected a position, found {v:?}"),
    }
}

/// `{Name, Properties}` palette entry -> (name, props)
fn palette_entry(v: &nbt::Value) -> Result<(String, Props)> {
    let m = as_compound(v)?;
    let name = match get(m, "Name")? {
        nbt::Value::String(s) => s.clone(),
        _ => bail!("NBT: palette Name is not a string"),
    };
    let mut props = Props::new();
    if let Some(nbt::Value::Compound(p)) = m.get("Properties") {
        for (k, v) in p {
            if let nbt::Value::String(s) = v {
                props.insert(k.clone(), s.clone());
            }
        }
    }
    Ok((name, props))
}

/// "minecraft:name[k=v,...]" -> (name, props)
pub fn parse_state(s: &str) -> Result<(String, Props)> {
    let (name, rest) = match s.split_once('[') {
        Some((n, r)) => (n, Some(r.strip_suffix(']').ok_or_else(|| anyhow!("bad block state {s}"))?)),
        None => (s, None),
    };
    let name = if name.contains(':') { name.to_string() } else { format!("minecraft:{name}") };
    let mut props = Props::new();
    if let Some(r) = rest {
        for kv in r.split(',').filter(|x| !x.is_empty()) {
            let (k, v) = kv.split_once('=').ok_or_else(|| anyhow!("bad property {kv} in {s}"))?;
            props.insert(k.to_string(), v.to_string());
        }
    }
    Ok((name, props))
}

/// Decode the structure file -> (format, [(pos, name, props)]) in structure coordinates, air skipped.
fn read_structure(bytes: &[u8]) -> Result<(&'static str, Vec<([i32; 3], String, Props)>)> {
    let blob = if bytes.starts_with(&[0x1f, 0x8b]) {
        nbt::Blob::from_gzip_reader(&mut std::io::Cursor::new(bytes))
    } else {
        nbt::Blob::from_reader(&mut std::io::Cursor::new(bytes))
    }
    .map_err(|e| anyhow!("NBT: {e}"))?;
    let root = &blob.content;
    let air = |n: &str| matches!(n, "minecraft:air" | "minecraft:cave_air" | "minecraft:void_air");
    let mut out = Vec::new();
    if root.contains_key("Regions") {
        // Litematica: every region has Position, Size (may be negative), palette and packed states.
        for (rname, reg) in as_compound(get(root, "Regions")?)? {
            let reg = as_compound(reg).with_context(|| format!("region {rname}"))?;
            let pos = xyz(get(reg, "Position")?)?;
            let size = xyz(get(reg, "Size")?)?;
            let origin: Vec<i32> = (0..3).map(|k| if size[k] < 0 { pos[k] + size[k] + 1 } else { pos[k] }).collect();
            let (sx, sy, sz) = (size[0].unsigned_abs() as usize, size[1].unsigned_abs() as usize, size[2].unsigned_abs() as usize);
            let pal: Vec<(String, Props)> =
                as_list(get(reg, "BlockStatePalette")?)?.iter().map(palette_entry).collect::<Result<_>>()?;
            let longs: Vec<u64> = match get(reg, "BlockStates")? {
                nbt::Value::LongArray(a) => a.iter().map(|x| *x as u64).collect(),
                _ => bail!("litematic: BlockStates is not a long array"),
            };
            let bits = (usize::BITS - (pal.len().max(2) - 1).leading_zeros()).max(2) as usize;
            let mask = (1u64 << bits) - 1;
            for i in 0..sx * sy * sz {
                let bit = i * bits;
                let (li, off) = (bit / 64, bit % 64);
                let mut v = *longs.get(li).ok_or_else(|| anyhow!("litematic: BlockStates too short"))? >> off;
                if off + bits > 64 {
                    v |= longs.get(li + 1).ok_or_else(|| anyhow!("litematic: BlockStates too short"))? << (64 - off);
                }
                let (name, props) = pal.get((v & mask) as usize).ok_or_else(|| anyhow!("litematic: palette index"))?;
                if air(name) {
                    continue;
                }
                let (y, rem) = (i / (sx * sz), i % (sx * sz));
                let (z, x) = (rem / sx, rem % sx);
                out.push(([origin[0] + x as i32, origin[1] + y as i32, origin[2] + z as i32], name.clone(), props.clone()));
            }
        }
        return Ok(("litematic", out));
    }
    let sponge = match root.get("Schematic") {
        Some(nbt::Value::Compound(m)) => Some(m),
        _ if root.contains_key("Palette") || root.contains_key("Blocks") => Some(root),
        _ => None,
    };
    if let Some(s) = sponge {
        let version = as_int(get(s, "Version")?)?;
        let (w, h, l) = (as_int(get(s, "Width")?)? as usize, as_int(get(s, "Height")?)? as usize, as_int(get(s, "Length")?)? as usize);
        let (pal, data) = match version {
            2 => (as_compound(get(s, "Palette")?)?, get(s, "BlockData")?),
            3 => {
                let b = as_compound(get(s, "Blocks")?)?;
                (as_compound(get(b, "Palette")?)?, get(b, "Data")?)
            }
            v => bail!("Sponge schematic version {v} not supported"),
        };
        let mut states: HashMap<i64, (String, Props)> = HashMap::new();
        for (k, v) in pal {
            states.insert(as_int(v)?, parse_state(k)?);
        }
        let data: Vec<u8> = match data {
            nbt::Value::ByteArray(a) => a.iter().map(|b| *b as u8).collect(),
            _ => bail!("Sponge: block data is not a byte array"),
        };
        let (mut i, mut k) = (0usize, 0usize);
        while k < w * h * l {
            let (mut v, mut shift) = (0i64, 0);
            loop {
                let b = *data.get(i).ok_or_else(|| anyhow!("Sponge: block data too short"))?;
                i += 1;
                v |= ((b & 0x7f) as i64) << shift;
                if b & 0x80 == 0 {
                    break;
                }
                shift += 7;
            }
            let (name, props) = states.get(&v).ok_or_else(|| anyhow!("Sponge: palette index {v}"))?;
            if !air(name) {
                let (y, rem) = (k / (w * l), k % (w * l));
                let (z, x) = (rem / w, rem % w);
                out.push(([x as i32, y as i32, z as i32], name.clone(), props.clone()));
            }
            k += 1;
        }
        return Ok(("sponge", out));
    }
    if root.contains_key("blocks") {
        let pal_v = match (root.get("palette"), root.get("palettes")) {
            (Some(p), _) => p,
            (None, Some(nbt::Value::List(ps))) if !ps.is_empty() => &ps[0],
            _ => bail!("structure: no palette"),
        };
        let pal: Vec<(String, Props)> = as_list(pal_v)?.iter().map(palette_entry).collect::<Result<_>>()?;
        for b in as_list(get(root, "blocks")?)? {
            let b = as_compound(b)?;
            let st = as_int(get(b, "state")?)? as usize;
            let (name, props) = pal.get(st).ok_or_else(|| anyhow!("structure: palette index {st}"))?;
            if b.contains_key("nbt") {
                bail!("structure: block entity data at {:?} ({name}) is not supported", xyz(get(b, "pos")?)?);
            }
            if !air(name) {
                out.push((xyz(get(b, "pos")?)?, name.clone(), props.clone()));
            }
        }
        return Ok(("structure", out));
    }
    bail!("unknown structure format (neither litematic, Sponge schematic nor vanilla structure)")
}

/// Full opaque redstone conductors that the importer maps to sandstone (manual, vanilla fact).
fn is_plain_solid(name: &str) -> bool {
    let n = name.strip_prefix("minecraft:").unwrap_or(name);
    const LIST: &[&str] = &[
        "stone", "granite", "polished_granite", "diorite", "polished_diorite", "andesite", "polished_andesite",
        "cobblestone", "mossy_cobblestone", "stone_bricks", "mossy_stone_bricks", "cracked_stone_bricks",
        "chiseled_stone_bricks", "smooth_stone", "sandstone", "smooth_sandstone", "cut_sandstone",
        "chiseled_sandstone", "red_sandstone", "smooth_red_sandstone", "cut_red_sandstone", "dirt", "coarse_dirt",
        "grass_block", "bricks", "clay", "netherrack", "end_stone", "end_stone_bricks", "obsidian", "bedrock",
        "quartz_block", "smooth_quartz", "iron_block", "gold_block", "diamond_block", "emerald_block",
        "lapis_block", "coal_block", "netherite_block", "deepslate", "cobbled_deepslate", "polished_deepslate",
        "deepslate_bricks", "deepslate_tiles", "blackstone", "polished_blackstone", "polished_blackstone_bricks",
        "tuff", "calcite", "prismarine", "prismarine_bricks", "dark_prismarine", "purpur_block", "nether_bricks",
        "red_nether_bricks", "terracotta", "packed_mud", "mud_bricks",
    ];
    LIST.contains(&n)
        || n.ends_with("_planks")
        || n.ends_with("_wool")
        || (n.ends_with("_concrete") && !n.ends_with("_concrete_powder"))
        || n.ends_with("_terracotta")
}

fn side_of(p: &Props, k: &str) -> RedstoneWireSide {
    match p.get(k).map(String::as_str) {
        Some("side") => RedstoneWireSide::Side,
        Some("up") => RedstoneWireSide::Up,
        _ => RedstoneWireSide::None,
    }
}

fn shape_str(w: &RedstoneWire) -> String {
    let s = |x: RedstoneWireSide| match x {
        RedstoneWireSide::Side => "side",
        RedstoneWireSide::Up => "up",
        RedstoneWireSide::None => "none",
    };
    format!("n={},e={},s={},w={}", s(w.north), s(w.east), s(w.south), s(w.west))
}

/// Component block of our subset with its dynamic state reset as the RSL builder places it.
fn component(name: &str, props: &Props) -> Option<Block> {
    let n = name.strip_prefix("minecraft:").unwrap_or(name);
    if !matches!(n, "redstone_wire" | "redstone_torch" | "redstone_wall_torch" | "repeater" | "comparator" | "lever" | "redstone_lamp") {
        return None;
    }
    let mut b = Block::from_name(&format!("minecraft:{n}"))?;
    let hp: HashMap<&str, &str> = props.iter().map(|(k, v)| (k.as_str(), v.as_str())).collect();
    b.set_properties(hp);
    Some(match b {
        Block::RedstoneTorch { .. } => Block::RedstoneTorch { lit: true },
        Block::RedstoneWallTorch { facing, .. } => Block::RedstoneWallTorch { facing, lit: true },
        Block::Repeater(mut r) => {
            r.powered = false;
            r.locked = false;
            Block::Repeater(r)
        }
        Block::Comparator(mut c) => {
            c.powered = false;
            Block::Comparator(c)
        }
        Block::Lever { face, facing, .. } => Block::Lever { face, facing, powered: false },
        Block::RedstoneLamp { .. } => Block::RedstoneLamp { lit: false },
        Block::RedstoneWire(_) => Block::RedstoneWire(mchprs_redstone::wire::make_cross(0)),
        other => other,
    })
}

fn pos_of(v: &Value, what: &str) -> Result<[i32; 3]> {
    let a = v.as_array().filter(|a| a.len() == 3).ok_or_else(|| anyhow!("{what}: expected [x, y, z]"))?;
    let c = |k: usize| a[k].as_i64().map(|x| x as i32).ok_or_else(|| anyhow!("{what}: coordinates must be integers"));
    Ok([c(0)?, c(1)?, c(2)?])
}

pub fn load(src: &str) -> Result<(Imported, Built)> {
    let m: Value = serde_json::from_str(src).context("import manifest is not JSON")?;
    if m["format"] != "rsv-import/1" {
        bail!("import manifest: format must be \"rsv-import/1\"");
    }
    let name = m["name"].as_str().unwrap_or("import").to_string();
    let bytes = b64decode(m["data_base64"].as_str().ok_or_else(|| anyhow!("import manifest: no data_base64"))?)?;
    let (format, raw) = read_structure(&bytes)?;

    // Test-bench blocks, then the shift that makes every coordinate non-negative.
    let mut extra = Vec::new();
    for (k, e) in m["add_blocks"].as_array().cloned().unwrap_or_default().iter().enumerate() {
        let a = e.as_array().filter(|a| a.len() == 4).ok_or_else(|| anyhow!("add_blocks[{k}]: expected [x, y, z, state]"))?;
        let p = pos_of(&json!([a[0], a[1], a[2]]), &format!("add_blocks[{k}]"))?;
        let (n, pr) = parse_state(a[3].as_str().ok_or_else(|| anyhow!("add_blocks[{k}]: state must be a string"))?)?;
        extra.push((p, n, pr));
    }
    let occupied: BTreeMap<[i32; 3], usize> = raw.iter().enumerate().map(|(i, (p, _, _))| (*p, i)).collect();
    for (p, n, _) in &extra {
        if occupied.contains_key(p) {
            bail!("add_blocks: {n} at {p:?} would replace a block of the structure");
        }
    }
    let all: Vec<&([i32; 3], String, Props)> = raw.iter().chain(extra.iter()).collect();
    if all.is_empty() {
        bail!("the structure has no blocks");
    }
    let mut shift = [0i32; 3];
    for k in 0..3 {
        shift[k] = -all.iter().map(|(p, _, _)| p[k]).min().unwrap().min(0);
    }
    let at = |p: [i32; 3]| BlockPos::new(p[0] + shift[0], p[1] + shift[1], p[2] + shift[2]);

    // Map blocks.
    let mut outside: BTreeMap<String, (usize, [i32; 3])> = BTreeMap::new();
    let mut mapped: BTreeMap<String, usize> = BTreeMap::new();
    let mut placed: Vec<(BlockPos, Block, Option<RedstoneWire>)> = Vec::new(); // file wire shape
    for (p, n, pr) in &all {
        let b = if is_plain_solid(n) {
            *mapped.entry(n.clone()).or_default() += 1;
            Block::Sandstone
        } else if let Some(b) = component(n, pr) {
            b
        } else {
            let e = outside.entry(n.clone()).or_insert((0, *p));
            e.0 += 1;
            continue;
        };
        let file_shape = matches!(b, Block::RedstoneWire(_)).then(|| RedstoneWire {
            north: side_of(pr, "north"), south: side_of(pr, "south"), east: side_of(pr, "east"),
            west: side_of(pr, "west"), power: 0,
        });
        placed.push((at(*p), b, file_shape));
    }
    if !outside.is_empty() {
        bail!("outside the subset: {}", outside.iter()
            .map(|(n, (k, p))| format!("{n} x{k} (first at {p:?})")).collect::<Vec<_>>().join(", "));
    }
    let max = placed.iter().fold(BlockPos::new(0, 0, 0), |m, (p, _, _)| BlockPos::new(m.x.max(p.x), m.y.max(p.y), m.z.max(p.z)));
    let mut w = TestWorld::new((max.x + 1 + 16) / 16, (max.y + 1 + 16) / 16, (max.z + 1 + 16) / 16);
    for (p, b, _) in &placed {
        w.set_block(*p, *b);
    }

    // I/O map.
    let named = |key: &str| -> Result<Vec<(String, BlockPos)>> {
        let mut v = Vec::new();
        for (k, p) in m[key].as_object().ok_or_else(|| anyhow!("import manifest: `{key}` must be an object"))? {
            if !k.chars().next().is_some_and(|c| c.is_ascii_alphabetic() || c == '_')
                || !k.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') {
                bail!("bad port name {k:?}");
            }
            v.push((k.clone(), at(pos_of(p, &format!("{key}.{k}"))?)));
        }
        v.sort_by(|a, b| a.0.cmp(&b.0));
        Ok(v)
    };
    let levers = named("inputs")?;
    let mut lamps = Vec::new();
    let mut probes = Vec::new();
    let mut errors = Vec::new();
    for (n, p) in &levers {
        if !matches!(w.get_block(*p), Block::Lever { .. }) {
            errors.push(format!("input `{n}` at {p:?}: {:?} is not a lever", w.get_block(*p)));
        }
    }
    for (n, p) in named("outputs")? {
        match w.get_block(p) {
            Block::RedstoneLamp { .. } => lamps.push((n, p)),
            Block::RedstoneWire(_) | Block::RedstoneTorch { .. } | Block::RedstoneWallTorch { .. }
            | Block::Repeater(_) | Block::Comparator(_) => probes.push((n, p)),
            b => errors.push(format!("output `{n}` at {p:?}: {b:?} is neither a lamp nor a wire/torch/repeater/comparator")),
        }
    }
    let mut names: Vec<&String> = levers.iter().chain(lamps.iter()).chain(probes.iter()).map(|(n, _)| n).collect();
    names.sort();
    names.windows(2).filter(|w| w[0] == w[1]).for_each(|w| errors.push(format!("port name `{}` used twice", w[0])));
    let mut used: Vec<BlockPos> = levers.iter().chain(lamps.iter()).chain(probes.iter()).map(|(_, p)| *p).collect();
    used.sort_by_key(|p| (p.x, p.y, p.z));
    used.windows(2).filter(|w| w[0] == w[1]).for_each(|w| errors.push(format!("two ports at {:?}", w[0])));
    for (p, b, _) in &placed {
        if matches!(b, Block::Lever { .. }) && !levers.iter().any(|(_, q)| q == p) {
            errors.push(format!("lever at {p:?} is not an input (an undeclared lever is not allowed)"));
        }
    }

    // Placement rules (as rsv's check_placement for RSL, plus wall and ceiling levers).
    for (p, b, _) in &placed {
        let support = match b {
            Block::RedstoneWire(_) | Block::RedstoneTorch { .. } | Block::Repeater(_) | Block::Comparator(_)
            | Block::Lever { face: LeverFace::Floor, .. } => Some(p.offset(BlockFace::Bottom)),
            Block::Lever { face: LeverFace::Ceiling, .. } => Some(p.offset(BlockFace::Top)),
            Block::RedstoneWallTorch { facing, .. } | Block::Lever { face: LeverFace::Wall, facing, .. } => {
                Some(p.offset(facing.opposite().block_face()))
            }
            _ => None,
        };
        if let Some(s) = support {
            if s.y < 0 || !w.get_block(s).is_cube() {
                errors.push(format!("{b:?} at {p:?} needs a full block at {:?}", [s.x, s.y, s.z]));
            }
        }
    }
    if !errors.is_empty() {
        bail!("bad import:\n  {}", errors.join("\n  "));
    }

    // Wire shapes from the neighbours, as a player placing them would get (the RSL rule).
    // `side` and `up` both connect (a wire powers the neighbour it connects to); only a change of
    // connectivity (none <-> side/up) can change what the wire powers.
    let conn = |w: &RedstoneWire| [w.north, w.east, w.south, w.west].map(|s| s != RedstoneWireSide::None);
    let mut shape_diff = Vec::new();
    let mut conn_diff = Vec::new();
    let mut file_has_shapes = false;
    for (p, _, fs) in &placed {
        if let Some(fs) = fs {
            let s = mchprs_redstone::wire::get_state_for_placement(&w, *p);
            let fs_str = shape_str(fs);
            file_has_shapes |= fs_str != "n=none,e=none,s=none,w=none";
            if shape_str(&s) != fs_str {
                let d = json!({"pos": [p.x, p.y, p.z], "file": fs_str, "placed": shape_str(&s)});
                if conn(fs) != conn(&s) {
                    conn_diff.push(d.clone());
                }
                shape_diff.push(d);
            }
            w.set_block(*p, Block::RedstoneWire(s));
        }
    }
    settle_all(&mut w, max)?;

    let report = json!({
        "name": name, "format": format, "source": m["source"], "shift": shift,
        "structure_blocks": raw.len(), "added_blocks": extra.len(),
        "mapped_to_sandstone": mapped,
        "wire_shapes": {"file_has_shapes": file_has_shapes, "wires": placed.iter().filter(|x| x.2.is_some()).count(),
                        "differ_from_file": shape_diff.len(),
                        "connectivity_differs": conn_diff.len(),
                        "examples": conn_diff.iter().chain(shape_diff.iter()).take(8).cloned().collect::<Vec<_>>()},
        "observer_outputs": probes.iter().map(|(n, p)| (n.clone(), json!([p.x, p.y, p.z]))).collect::<serde_json::Map<_, _>>(),
    });
    let built = Built { world: w, levers, lamps, probes, bounds: (BlockPos::new(0, 0, 0), max) };
    Ok((Imported { name, report }, built))
}

/// Size metrics of an imported layout: every non-air block of the built world (structure + test
/// bench), and the bounding box of the occupied cells.
pub fn stats_json(imp: &Imported, b: &Built) -> Value {
    let (lo, hi) = b.bounds;
    let mut counts: BTreeMap<&str, usize> = BTreeMap::new();
    let (mut mn, mut mx) = ([i32::MAX; 3], [i32::MIN; 3]);
    for y in lo.y..=hi.y {
        for z in lo.z..=hi.z {
            for x in lo.x..=hi.x {
                let k = match b.world.get_block(BlockPos::new(x, y, z)) {
                    Block::Air => continue,
                    Block::RedstoneWire(_) => "wire",
                    Block::RedstoneTorch { .. } | Block::RedstoneWallTorch { .. } => "torch",
                    Block::Repeater(_) => "repeater",
                    Block::Comparator(_) => "comparator",
                    Block::Lever { .. } => "lever",
                    Block::RedstoneLamp { .. } => "lamp",
                    _ => "solid",
                };
                *counts.entry(k).or_default() += 1;
                for (k, v) in [x, y, z].into_iter().enumerate() {
                    mn[k] = mn[k].min(v);
                    mx[k] = mx[k].max(v);
                }
            }
        }
    }
    let bbox: Vec<i32> = (0..3).map(|k| mx[k] - mn[k] + 1).collect();
    json!({"name": imp.name, "blocks": counts.values().sum::<usize>(), "floor_blocks": 0, "by_type": counts,
           "bbox": bbox, "volume": bbox.iter().product::<i32>(), "import": imp.report})
}
