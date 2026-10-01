// Helper added in the redstone-pce scratch copy (not upstream): lower a Verilog file to the
// routable RCIR document exactly as `redstone-compiler FILE.v OUT` writes it to
// OUT.snapshot/ir/routable.rcir (default GlobalPnrConfig), and print it. The caller then only
// changes `combinational-samples` and compiles the .rcir with the unmodified CLI.
use redstone_compiler::ir::LogicalDesign;
use redstone_compiler::transform::place_and_route::global_pnr::rcir::routable_document_from_config;
use redstone_compiler::transform::place_and_route::global_pnr::GlobalPnrConfig;

fn main() -> eyre::Result<()> {
    let path = std::env::args().nth(1).expect("usage: rc_lower FILE.v");
    let source = std::fs::read_to_string(&path)?;
    let name = std::path::Path::new(&path).file_name().unwrap().to_str().unwrap().to_owned();
    let logical = LogicalDesign::from_verilog_source_named(&source, &name)?;
    let routable = logical.lower_to_routable()?;
    routable.validate()?;
    let document = routable_document_from_config(&routable, &GlobalPnrConfig::default())?;
    print!("{}", document);
    Ok(())
}
