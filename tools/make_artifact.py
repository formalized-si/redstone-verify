#!/usr/bin/env python3
"""Build a local, deterministic artifact ZIP from tracked files and optional full bundles.

No upload occurs. Internal planning/history, caches and local logs are excluded. A release
license is required only with --release; otherwise the archive is labelled a private preview.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TREES = {"artifact", "circuits", "circuits_thirdparty", "lean", "paper", "results", "rsv", "seq", "spec", "tests", "tools"}
DOCS = {"ARTIFACT.md", "CERTIFICATE.md", "FINDINGS.md", "LANDSCAPE.md", "REFERENCE_SIZES.md", "RSL.md", "SEMANTICS.md"}
PATTERNS = {
    "private_key": re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "aws_access_key": re.compile(rb"(?<![A-Za-z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Za-z0-9])"),
    "github_token": re.compile(rb"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{30,}(?![A-Za-z0-9])"),
    "openai_key": re.compile(rb"(?<![A-Za-z0-9])sk-(?:proj-)?[A-Za-z0-9_-]{40,}"),
}


def include(name):
    p = Path(name)
    if name in {"artifact/LICENSE-MIT.proposed", "artifact/RELEASE-PROPOSAL.md"}:
        return False
    if any(part in {".git", ".claude", ".lake", "target", "__pycache__", ".DS_Store"} for part in p.parts):
        return False
    if name.endswith("client.log"):
        return False
    if p.parts[0] == "docs":
        return (len(p.parts) == 2 and p.name in DOCS) or (
            len(p.parts) == 3 and p.parts[1] == "exp" and p.name not in {"paper-integration.md"})
    return p.parts[0] in TREES or name in {"Makefile", ".dockerignore", "LICENSE", "NOTICE"}


def build(args):
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    files = {name: (ROOT / name).read_bytes() for name in names if name and include(name)}
    if args.release and "LICENSE" not in files:
        raise SystemExit("--release requires an approved root LICENSE")
    readme = (ROOT / "docs/ARTIFACT.md").read_bytes()
    files["README.md"] = readme
    files["ARTIFACT.md"] = readme
    if args.bundles:
        base = Path(args.bundles).resolve()
        checks = sorted(base.glob("*/check.sh"))
        if len(checks) != 62:
            raise SystemExit(f"expected 62 complete bundles, found {len(checks)}")
        for p in sorted(base.rglob("*")):
            if p.is_symlink():
                raise SystemExit(f"bundle symlink is not allowed: {p}")
            if p.is_file() and not any(part.startswith(".") for part in p.relative_to(base).parts):
                files["bundles/" + p.relative_to(base).as_posix()] = p.read_bytes()
    if args.paper:
        files["paper.pdf"] = Path(args.paper).read_bytes()
    source = {"revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
              "release": args.release, "full_bundles_included": bool(args.bundles),
              "note": "File hashes identify this archive; source files are read from the current tracked working tree."}
    files["SOURCE.json"] = (json.dumps(source, indent=2) + "\n").encode()
    if not args.release:
        files["PRIVATE_PREVIEW.txt"] = b"Private preparation copy. Included licenses apply; no public-release approval is implied.\n"
    findings = []
    path_files = []
    for name, content in files.items():
        for category, pattern in PATTERNS.items():
            if pattern.search(content):
                findings.append({"file": name, "category": category})
        if re.search(rb"/(?:Users|home)/[A-Za-z0-9_.-]+/", content):
            path_files.append(name)
    report = {"credential_findings": findings, "absolute_path_files": sorted(path_files),
              "absolute_paths_policy": "Historical raw records retain source paths; artifact review is single-anonymous. Inspect before release.",
              "files": len(files), "bytes": sum(map(len, files.values()))}
    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".scan.json").write_text(json.dumps(report, indent=2) + "\n")
    if findings:
        raise SystemExit("credential-pattern findings: review the scan report; no ZIP was written")
    files["MANIFEST.sha256"] = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                                          for name, data in sorted(files.items())).encode()
    temporary = out.with_suffix(out.suffix + ".tmp")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo("redstone-artifact/" + name, (2026, 9, 29, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            executable = (ROOT / name).exists() and bool((ROOT / name).stat().st_mode & 0o111)
            info.external_attr = (0o100755 if executable else 0o100644) << 16
            archive.writestr(info, data)
    temporary.replace(out)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    out.with_suffix(out.suffix + ".sha256").write_text(f"{digest}  {out.name}\n")
    print(f"{out}: {len(files)} files, {out.stat().st_size} bytes, sha256 {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    parser.add_argument("--bundles", help="directory of all 62 verified bundles")
    parser.add_argument("--paper", help="final reading or submitted PDF")
    parser.add_argument("--release", action="store_true", help="require an approved root LICENSE")
    build(parser.parse_args())
