# Artifact packaging and clean-environment checks

This directory contains preparation tooling. It does not publish anything. The complete
claim-to-command guide is [../docs/ARTIFACT.md](../docs/ARTIFACT.md).

Build and run from the root of the artifact or repository:

```sh
docker build --platform linux/amd64 -f artifact/Dockerfile -t redstone-artifact .
docker run --rm --platform linux/amd64 --network none redstone-artifact
docker run --rm --platform linux/amd64 --network none redstone-artifact make check
```

The first command needs network access to obtain dependencies. Runtime checks use the installed
toolchain. Build on an otherwise idle host with at least 16 GB RAM; 32 GB is preferable for the
build, while large multiplier experiments need the 123 GB measurement host. The default build
parallelism is four; change it with `--build-arg BUILD_JOBS=N`.

The image pins Yosys, Icarus and CaDiCaL to the exact measured source revisions, Rust to 1.95.0,
Lean to v4.33.1, and Python numerical packages to explicit versions. MCHPRS, drat-trim and cake_lpr
are pinned by the project. Ubuntu's package repository and the installer bootstrap scripts are
not immutable: retain the image ID, base-image digest and installed-package lists with validation.
`/opt/tool-sources/{debian,python}-packages.txt` records the actual packages.

The image does not install the graphical Minecraft client or a TeX toolchain. The former requires
the separate JDK/Gradle setup and a graphical session described in the main guide; paper numbers
regenerate in the image, while PDF compilation uses Tectonic separately.

The root MITNC-1.0 license covers project-owned material, with exceptions in NOTICE. Source history and internal
planning documents are not part of the release archive or the Docker build context.

To validate an extracted curated archive and all 62 native bundles with retained logs, run
`python3 tools/validate_artifact.py SOURCE OUTPUT --bundles BUNDLES`. The optional
`--after PATH/status.json` waits for a native campaign to complete before using the host.
It builds the image, runs the smoke check without network, and checks every bundle and its
encoding without network. It records the image metadata and installed packages.
