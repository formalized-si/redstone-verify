// aig2cnf.rs -- an INDEPENDENT second implementation of the certificate's Tseitin encoder.
//
//   rustc -O -o aig2cnf aig2cnf.rs
//   aig2cnf [--const-var] IN.aag OUT.cnf
//
// Written from the public definitions only (ASCII AIGER + Tseitin), without reading the shipped
// Python encoder or its AIGER parser.  Single file, no external crates.
// Disclosure: before the decisions D1-D7 below were fixed I saw, by accident, the first twelve
// lines of one shipped miter.cnf (results/bundles_example/and2__seed).  The default layout does
// NOT follow what I saw where the brief said otherwise (constants have no variable, V = M).
//
// INPUT   ASCII AIGER "aag M I L O A" with L = 0 and O = 1 (a miter: one output, no latches).
//         Literal 2v = variable v, 2v+1 = its negation, 0 = false, 1 = true.
//         Each AND line is "lhs rhs0 rhs1".  An optional symbol table (lines "i<n> name",
//         "o<n> name") and an optional comment section (a line "c" and everything after it)
//         follow the ANDs; both are checked for shape and otherwise IGNORED.
//
// OUTPUT  DIMACS CNF that is satisfiable iff some assignment of the inputs makes the output 1.
//         AIGER variable v is DIMACS variable v (no renumbering); header "p cnf M C".
//         Clause order (DECISION D1):
//           1. for every AND line, in file order, the clauses of  lhs <-> rhs0 & rhs1,
//                (-lhs  rhs0)   (-lhs  rhs1)   (lhs  -rhs0  -rhs1)     [literal order as written]
//              after the constant substitution of D2, then
//           2. one goal clause asserting the output literal (D3), last.
//         Every clause ends in " 0\n"; the header is "p cnf M C\n".
//
// DECISIONS
//   D1  clause and literal order as above; nothing is sorted, nothing is renumbered.
//   D2  constants have no variable.  In each of the three generic clauses of a gate, a literal that
//       is the constant TRUE (AIGER literal 1) makes the clause satisfied and it is dropped, a
//       literal that is the constant FALSE (AIGER literal 0) is deleted from the clause.  So
//         x & 1 = y : (-y x) (y -x)          [the (-y 1) clause is dropped, (y -x -1) loses -1]
//         x & 0 = y : (-y)  (-y x)           [(y -x -0) contains true, dropped; (-y 0) becomes (-y)]
//         1 & 1 = y : (y)
//       (the redundant (-y x) is kept: the rule is a plain substitution, not a simplifier).
//   D2b Degenerate gates without constants are cleaned by the same mechanical rules: a repeated
//       literal inside a clause is written once (first occurrence kept); a clause containing both
//       x and -x is a tautology and is dropped; a clause identical (same literal sequence) to an
//       earlier clause of the SAME gate is written once.  So  x & x = y  gives (-y x) (y -x) and
//       x & -x = y gives (-y x) (-y -x).  Duplicates across different gates are not touched.
//   D3  goal clause: output literal 2v or 2v+1 -> the unit clause "v 0" / "-v 0".  Output literal 1
//       (constant true) asserts nothing: no clause.  Output literal 0 (constant false) asserts
//       falsity: the empty clause "0".  (These two cases cannot arise in a real miter.)
//   D4  symbol lines are validated (kind i/o, index in range, a name present) and ignored; a line
//       that is exactly "c" starts the comment section, which is skipped unread.  No 'l' lines
//       (there are no latches).  Blank lines are rejected outside the comment section.
//   D5  rejection = message on stderr "aig2cnf: <reason>", exit status 1, and OUT is removed if it
//       existed (so a stale CNF can never be mistaken for the result).  Rejected: anything but the
//       header "aag M I L O A" with exactly five numbers; L != 0; O != 1; M != I + A (this
//       encoder accepts only the canonical numbering: variables 1..M are each defined exactly
//       once); non-decimal or out-of-range numbers; odd or duplicate input literals; an AND whose
//       lhs is odd, out of range, or already an input or another AND's lhs; an operand literal
//       above 2M+1; an output literal above 2M+1; a cyclic definition (a gate reachable from its
//       own operands); missing or extra lines; a malformed symbol line.
//       Usage error (wrong argument count, IN == OUT): exit status 2.  Unreadable IN / unwritable
//       OUT: exit status 1.  Success: exit status 0, nothing on stdout.
//   D6  whitespace: tokens are separated by spaces or tabs; a trailing carriage return is ignored.
//   D7  M must be < 2^30 so that every DIMACS integer fits an i32.
//   D8  "--const-var" (added AFTER the comparison with the shipped files, and modelled on what
//       docs/CERTIFICATE.md and the shipped miter.cnf files show, so it is NOT independent): the
//       alternative layout C, variables 1..M+1 with M+1 the constant false, first clause (-(M+1)),
//       3 unsimplified clauses per AND, last clause the unit on the output; see encode_constvar.
//       It exists to test byte-for-byte reproduction of the shipped files under that convention.
//       The default layout (D1-D3) is the one the independence claim rests on.
//
// The parser reads the file into memory once and never allocates from a header number before the
// lines that number promises have been seen, so a lying header cannot exhaust memory.

use std::fs;
use std::process::exit;

const MAX_M: u64 = (1 << 30) - 1;

fn fail(out: Option<&str>, msg: String) -> ! {
    eprintln!("aig2cnf: {}", msg);
    if let Some(p) = out {
        let _ = fs::remove_file(p);
    }
    exit(1);
}

/// Split one line into tokens (runs of bytes other than space, tab, CR).
fn tokens(line: &[u8]) -> Vec<&[u8]> {
    line.split(|&b| b == b' ' || b == b'\t' || b == b'\r')
        .filter(|t| !t.is_empty())
        .collect()
}

/// Decimal, digits only, no sign, at most 10 digits (so no overflow in u64).
fn num(tok: &[u8], what: &str, lineno: usize) -> Result<u64, String> {
    if tok.is_empty() || tok.len() > 10 || !tok.iter().all(|b| b.is_ascii_digit()) {
        return Err(format!(
            "line {}: {} is not an unsigned decimal number: {:?}",
            lineno,
            what,
            String::from_utf8_lossy(tok)
        ));
    }
    let mut v: u64 = 0;
    for &b in tok {
        v = v * 10 + (b - b'0') as u64;
    }
    Ok(v)
}

struct Aig {
    m: u64,
    inputs: Vec<u32>,
    output: u32,
    ands: Vec<[u32; 3]>, // lhs, rhs0, rhs1 (AIGER literals), in file order
}

fn parse(data: &[u8]) -> Result<Aig, String> {
    // Lines, 1-based numbering; a final empty segment after the last '\n' is not a line.
    let mut lines: Vec<&[u8]> = data.split(|&b| b == b'\n').collect();
    if lines.last().map_or(false, |l| l.is_empty()) {
        lines.pop();
    }
    let mut ln = 0usize; // number of lines consumed so far
    fn next<'a>(lines: &[&'a [u8]], ln: &mut usize) -> Option<&'a [u8]> {
        let l = lines.get(*ln).copied();
        if l.is_some() {
            *ln += 1;
        }
        l
    }

    // ---- header
    let h = next(&lines, &mut ln).ok_or("empty file: no header line")?;
    let ht = tokens(h);
    if ht.first().map(|t| *t) != Some(b"aag".as_slice()) {
        return Err("line 1: header must start with \"aag\" (ASCII AIGER only)".into());
    }
    if ht.len() != 6 {
        return Err(format!(
            "line 1: header must be \"aag M I L O A\" (5 numbers), found {} fields",
            ht.len()
        ));
    }
    let names = ["M", "I", "L", "O", "A"];
    let mut hv = [0u64; 5];
    for k in 0..5 {
        hv[k] = num(ht[k + 1], names[k], 1)?;
    }
    let (m, ni, nl, no, na) = (hv[0], hv[1], hv[2], hv[3], hv[4]);
    if nl != 0 {
        return Err(format!("header: L = {} but latches are not supported (L must be 0)", nl));
    }
    if no != 1 {
        return Err(format!("header: O = {} but exactly one output is required", no));
    }
    if m > MAX_M {
        return Err(format!("header: M = {} is too large (limit {})", m, MAX_M));
    }
    if ni.checked_add(na) != Some(m) {
        return Err(format!(
            "header: M = {} but I + A = {} (only the canonical numbering M = I + A is accepted)",
            m,
            ni + na
        ));
    }
    let maxlit = 2 * m + 1;

    // ---- inputs (one literal per line)
    let mut inputs: Vec<u32> = Vec::new();
    for _ in 0..ni {
        let l = next(&lines, &mut ln).ok_or("file ends inside the input lines")?;
        let t = tokens(l);
        if t.len() != 1 {
            return Err(format!("line {}: an input line holds exactly one literal", ln));
        }
        let v = num(t[0], "input literal", ln)?;
        if v < 2 || v > maxlit || v % 2 != 0 {
            return Err(format!(
                "line {}: input literal {} must be even and in 2..={}",
                ln,
                v,
                2 * m
            ));
        }
        inputs.push(v as u32);
    }

    // ---- the single output
    let l = next(&lines, &mut ln).ok_or("file ends before the output line")?;
    let t = tokens(l);
    if t.len() != 1 {
        return Err(format!("line {}: the output line holds exactly one literal", ln));
    }
    let output = num(t[0], "output literal", ln)?;
    if output > maxlit {
        return Err(format!("line {}: output literal {} exceeds 2M+1 = {}", ln, output, maxlit));
    }

    // ---- ANDs
    let mut ands: Vec<[u32; 3]> = Vec::new();
    for _ in 0..na {
        let l = next(&lines, &mut ln).ok_or("file ends inside the AND lines")?;
        let t = tokens(l);
        if t.len() != 3 {
            return Err(format!("line {}: an AND line holds exactly three literals", ln));
        }
        let lhs = num(t[0], "AND lhs", ln)?;
        let r0 = num(t[1], "AND rhs0", ln)?;
        let r1 = num(t[2], "AND rhs1", ln)?;
        if lhs < 2 || lhs > 2 * m || lhs % 2 != 0 {
            return Err(format!("line {}: AND lhs {} must be even and in 2..={}", ln, lhs, 2 * m));
        }
        if r0 > maxlit || r1 > maxlit {
            return Err(format!(
                "line {}: AND operand exceeds 2M+1 = {} ({} {})",
                ln, maxlit, r0, r1
            ));
        }
        ands.push([lhs as u32, r0 as u32, r1 as u32]);
    }

    // ---- symbol table, then optional comment section
    while let Some(l) = next(&lines, &mut ln) {
        let t = tokens(l);
        if t.len() == 1 && t[0] == b"c" {
            break; // the comment section, if any, is deliberately not read
        }
        // "<kind><index> <name...>", kind i or o
        let first = t.first().copied().unwrap_or(b"");
        let ok = first.len() >= 2
            && (first[0] == b'i' || first[0] == b'o')
            && first[1..].iter().all(|b| b.is_ascii_digit())
            && t.len() >= 2;
        if !ok {
            return Err(format!(
                "line {}: expected a symbol line (\"i<n> name\" or \"o<n> name\") or \"c\": {:?}",
                ln,
                String::from_utf8_lossy(l)
            ));
        }
        let idx = num(&first[1..], "symbol index", ln)?;
        let bound = if first[0] == b'i' { ni } else { no };
        if idx >= bound {
            return Err(format!(
                "line {}: symbol index {} out of range (only {} of that kind)",
                ln, idx, bound
            ));
        }
    }
    Ok(Aig { m, inputs, output: output as u32, ands })
}

/// Semantic checks: every variable defined exactly once, operands defined, no cycles.
fn check(aig: &Aig) -> Result<(), String> {
    let m = aig.m as usize;
    // 0 = undefined, 1 = input, 2 = AND (index into aig.ands is kept separately)
    let mut kind = vec![0u8; m + 1];
    let mut def = vec![u32::MAX; m + 1];
    for &i in &aig.inputs {
        let v = (i >> 1) as usize;
        if kind[v] != 0 {
            return Err(format!("input literal {} is declared twice", i));
        }
        kind[v] = 1;
    }
    for (k, a) in aig.ands.iter().enumerate() {
        let v = (a[0] >> 1) as usize;
        if kind[v] != 0 {
            return Err(format!(
                "AND lhs {} is already defined as {}",
                a[0],
                if kind[v] == 1 { "an input" } else { "another AND" }
            ));
        }
        kind[v] = 2;
        def[v] = k as u32;
    }
    // M = I + A and all definitions distinct in 1..=M  =>  every variable is defined; still verify.
    if let Some(v) = (1..=m).find(|&v| kind[v] == 0) {
        return Err(format!("variable {} is never defined", v));
    }
    // acyclicity: iterative depth-first search, 0 white, 1 grey, 2 black
    let mut colour = vec![0u8; m + 1];
    for root in 1..=m {
        if colour[root] != 0 || kind[root] != 2 {
            continue;
        }
        let mut stack: Vec<(usize, u8)> = vec![(root, 0)];
        colour[root] = 1;
        while let Some(&(v, phase)) = stack.last() {
            let a = &aig.ands[def[v] as usize];
            if phase < 2 {
                let child = (a[1 + phase as usize] >> 1) as usize;
                stack.last_mut().unwrap().1 += 1;
                if child >= 1 && kind[child] == 2 {
                    match colour[child] {
                        1 => {
                            return Err(format!(
                                "cyclic definition: variable {} depends on itself (via {})",
                                child, v
                            ))
                        }
                        0 => {
                            colour[child] = 1;
                            stack.push((child, 0));
                        }
                        _ => {}
                    }
                }
            } else {
                colour[v] = 2;
                stack.pop();
            }
        }
    }
    Ok(())
}

/// Constant substitution + dedup of one clause given as AIGER literals (D2, D2b).
/// None = the clause is satisfied by a constant or is a tautology (dropped).
fn reduce(lits: &[u32]) -> Option<Vec<u32>> {
    let mut out: Vec<u32> = Vec::with_capacity(3);
    for &l in lits {
        if l == 1 {
            return None; // constant true: clause satisfied
        }
        if l == 0 {
            continue; // constant false: literal deleted
        }
        if out.contains(&(l ^ 1)) {
            return None; // x and -x: tautology
        }
        if !out.contains(&l) {
            out.push(l);
        }
    }
    Some(out)
}

fn dimacs(l: u32) -> i32 {
    let v = (l >> 1) as i32;
    if l & 1 == 1 {
        -v
    } else {
        v
    }
}

fn encode(aig: &Aig) -> Vec<u8> {
    let mut body = String::with_capacity(aig.ands.len() * 40 + 64);
    let mut count: u64 = 0;
    let mut emit = |c: &[u32], body: &mut String| {
        for &l in c {
            body.push_str(&dimacs(l).to_string());
            body.push(' ');
        }
        body.push_str("0\n");
        count += 1;
    };
    for a in &aig.ands {
        let (l, r0, r1) = (a[0], a[1], a[2]);
        let templates: [Vec<u32>; 3] = [vec![l ^ 1, r0], vec![l ^ 1, r1], vec![l, r0 ^ 1, r1 ^ 1]];
        let mut done: Vec<Vec<u32>> = Vec::with_capacity(3);
        for t in &templates {
            if let Some(c) = reduce(t) {
                if !done.contains(&c) {
                    emit(&c, &mut body);
                    done.push(c);
                }
            }
        }
    }
    match aig.output {
        1 => {}                          // constant true: asserts nothing
        0 => emit(&[], &mut body),       // constant false: the empty clause
        o => emit(&[o], &mut body),      // unit clause on the output literal
    }
    let mut out = format!("p cnf {} {}\n", aig.m, count).into_bytes();
    out.extend_from_slice(body.as_bytes());
    out
}

/// Layout C ("--const-var"), added AFTER the comparison with the shipped files: constants get a
/// variable.  DIMACS variable M+1 stands for the constant false; the first clause is the unit
/// (-(M+1)); every AND gives its three generic clauses with NO simplification (constant literal 0
/// becomes M+1, literal 1 becomes -(M+1)); the last clause is the unit on the output literal
/// (mapped the same way).  Header "p cnf M+1 3A+2".  This mirrors the convention that
/// docs/CERTIFICATE.md documents for the shipped encoder and that the shipped miter.cnf files
/// show; it exists only to test byte-for-byte reproduction under that convention.
fn encode_constvar(aig: &Aig) -> Vec<u8> {
    let cv = (aig.m + 1) as i32;
    let map = |l: u32| -> i32 {
        if l == 0 {
            cv
        } else if l == 1 {
            -cv
        } else {
            dimacs(l)
        }
    };
    let mut out = format!("p cnf {} {}\n", aig.m + 1, 3 * aig.ands.len() + 2);
    out.push_str(&format!("{} 0\n", -cv));
    for a in &aig.ands {
        let (l, r0, r1) = (a[0], a[1], a[2]);
        out.push_str(&format!("{} {} 0\n", map(l ^ 1), map(r0)));
        out.push_str(&format!("{} {} 0\n", map(l ^ 1), map(r1)));
        out.push_str(&format!("{} {} {} 0\n", map(l), map(r0 ^ 1), map(r1 ^ 1)));
    }
    out.push_str(&format!("{} 0\n", map(aig.output)));
    out.into_bytes()
}

fn main() {
    let mut args: Vec<String> = std::env::args().collect();
    let constvar = args.len() == 4 && args[1] == "--const-var";
    if constvar {
        args.remove(1);
    }
    if args.len() != 3 {
        eprintln!("usage: aig2cnf [--const-var] IN.aag OUT.cnf");
        exit(2);
    }
    let (inp, outp) = (&args[1], &args[2]);
    if inp == outp {
        eprintln!("aig2cnf: IN and OUT are the same path");
        exit(2);
    }
    let data = match fs::read(inp) {
        Ok(d) => d,
        Err(e) => fail(Some(outp), format!("cannot read {}: {}", inp, e)),
    };
    let aig = match parse(&data).and_then(|a| check(&a).map(|_| a)) {
        Ok(a) => a,
        Err(e) => fail(Some(outp), format!("{}: {}", inp, e)),
    };
    let out = if constvar { encode_constvar(&aig) } else { encode(&aig) };
    if let Err(e) = fs::write(outp, &out) {
        fail(Some(outp), format!("cannot write {}: {}", outp, e));
    }
}
