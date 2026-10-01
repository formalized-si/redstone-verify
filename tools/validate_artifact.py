#!/usr/bin/env python3
"""Build a curated artifact in Docker and check it offline, retaining evidence.

Optional --after waits for a native final_campaign.py run to finish so a build
cannot compete with its measurements. This tool never publishes an image.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="extracted curated archive root")
    parser.add_argument("out", type=Path, help="new directory for validation logs")
    parser.add_argument("--bundles", required=True, type=Path)
    parser.add_argument("--after", type=Path, help="native campaign status.json")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    source, out, bundles = args.source.resolve(), args.out.resolve(), args.bundles.resolve()
    out.mkdir(parents=True, exist_ok=False)
    status = {"state": "starting", "pid": os.getpid(), "started": time.time(), "steps": [],
              "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}

    def save():
        tmp = out / "status.json.tmp"
        tmp.write_text(json.dumps(status, indent=2) + "\n")
        tmp.replace(out / "status.json")

    def run(name, command):
        step = {"name": name, "command": command, "started": time.time()}
        status["steps"].append(step)
        save()
        print(name, "started", flush=True)
        with (out / (name + ".log")).open("w") as log:
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, cwd=source)
        step.update(returncode=result.returncode, elapsed_s=time.time() - step["started"])
        save()
        result.check_returncode()

    try:
        if args.after:
            status["state"] = "waiting_for_native_campaign"
            save()
            while True:
                previous = json.loads(args.after.read_text())
                if previous["state"] == "complete":
                    break
                if previous["state"] != "running":
                    raise RuntimeError(f"native campaign did not complete: {previous['state']}")
                os.kill(previous["pid"], 0)
                time.sleep(30)
        status["state"] = "running"
        manifest = source / "MANIFEST.sha256"
        for line in manifest.read_text().splitlines():
            digest, name = line.split("  ", 1)
            path = (source / name).resolve()
            if not path.is_relative_to(source):
                raise ValueError(f"manifest path outside source: {name}")
            assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, name
        status["source"] = json.loads((source / "SOURCE.json").read_text())
        status["manifest_sha256"] = hashlib.sha256(manifest.read_bytes()).hexdigest()
        assert len(list(bundles.glob("*/check.sh"))) == 62
        image = "redstone-artifact-check:" + status["manifest_sha256"][:12]
        status["image"] = image
        run("build", ["docker", "build", "--platform", "linux/amd64", "--build-arg",
                      f"BUILD_JOBS={args.jobs}", "-f", "artifact/Dockerfile", "-t", image, "."])
        run("image", ["docker", "image", "inspect", image])
        run("base-image", ["docker", "image", "inspect", "ubuntu:22.04"])
        runtime = ["docker", "run", "--rm", "--platform", "linux/amd64", "--network", "none"]
        run("smoke", [*runtime, image, "sh", "artifact/smoke.sh"])
        mounted = [*runtime, "--mount", f"type=bind,source={bundles},target=/bundles,readonly",
                   "-e", "CAKE_LPR=/artifact/third_party/cake_lpr/cake_lpr", image]
        run("bundles", [*mounted, "sh", "/bundles/check_all.sh"])
        assert "62 bundles, 0 failed" in (out / "bundles.log").read_text()
        run("bundle-encodings", [*mounted, "sh", "-c",
            'set -eu; for p in /bundles/*/check.sh; do sh "$p" --encoding; done'])
        assert (out / "bundle-encodings.log").read_text().count("RESULT: VERIFIED") == 62
        run("packages", [*runtime, image, "cat", "/opt/tool-sources/debian-packages.txt",
                         "/opt/tool-sources/python-packages.txt"])
        status.update(state="complete", finished=time.time())
    except BaseException as error:
        status.update(state="failed", finished=time.time(), error=repr(error))
        raise
    finally:
        save()


if __name__ == "__main__":
    main()
