// Helper added in the redstone-pce scratch copy (not upstream): replay input vectors on REDA's own
// simulator, exactly as tests/verilog_frontend.rs does (set the lever's `lit`, run_until_stable,
// read the lamp's `lit`).
//
//   reda_sim LAYOUT.litematic BENCH.json
//   BENCH.json: {"inputs": [[x,y,z], ...] (lever positions, input-bit order), "outputs": {"y": [x,y,z]},
//                "remove": [[x,y,z], ...] (optional: blocks to clear first), "vectors": [..]}
use reda::formats::litematic;
use reda::redstone::simulator::Simulator;
use reda::redstone::world::block::BlockState;
use serde_json::{json, Value};

const MAX_TICKS: u64 = 2000;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let mut world = litematic::load(std::path::Path::new(&args[1])).expect("litematic");
    let bench: Value = serde_json::from_str(&std::fs::read_to_string(&args[2]).unwrap()).unwrap();
    let p = |v: &Value| (v[0].as_i64().unwrap() as i32, v[1].as_i64().unwrap() as i32, v[2].as_i64().unwrap() as i32);
    for r in bench["remove"].as_array().cloned().unwrap_or_default() {
        let (x, y, z) = p(&r);
        world.set(x, y, z, BlockState::air());
    }
    let levers: Vec<(i32, i32, i32)> = bench["inputs"].as_array().unwrap().iter().map(p).collect();
    let outs: Vec<(String, (i32, i32, i32))> =
        bench["outputs"].as_object().unwrap().iter().map(|(k, v)| (k.clone(), p(v))).collect();
    let mut rows = Vec::new();
    for v in bench["vectors"].as_array().unwrap() {
        let v = v.as_u64().unwrap();
        let mut sim = Simulator::new(world.clone());
        let mut err = sim.run_until_stable(MAX_TICKS).err().map(|e| format!("initial: {e:?}"));
        for (i, &(x, y, z)) in levers.iter().enumerate() {
            let mut st = sim.world().get(x, y, z).clone();
            st.lit = v >> i & 1 == 1;
            sim.world_mut().set(x, y, z, st);
            if let Err(e) = sim.run_until_stable(MAX_TICKS) {
                err.get_or_insert(format!("after input {i}: {e:?}"));
            }
        }
        let out: serde_json::Map<String, Value> = outs.iter()
            .map(|(n, (x, y, z))| (n.clone(), json!(sim.world().get(*x, *y, *z).lit as u8))).collect();
        rows.push(json!({"in": v, "out": out, "error": err}));
    }
    println!("{}", json!({"simulator": "REDA src/redstone/simulator", "rows": rows}));
}
