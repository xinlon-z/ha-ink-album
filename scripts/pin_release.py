"""Pin the HA build to a versioned release asset. Run after package.py."""

import argparse
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "ink_album"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    version = re.search(
        r'^version: "(\d+\.\d+\.\d+)"$', (STORE / "config.yaml").read_text(), re.M
    )
    if not version:
        raise SystemExit("Expected a quoted stable version")
    tag = "v" + version[1]
    digest = hashlib.sha256((ROOT / "dist/ink-album.tar").read_bytes()).hexdigest()
    line = f"ADD --checksum=sha256:{digest} https://github.com/xinlon-z/ha-ink-album/releases/download/{tag}/ink-album.tar /tmp/ink-album.tar"
    path = STORE / "Dockerfile"
    source = path.read_text()
    updated, count = re.subn(r"^ADD --checksum=.*$", line, source, flags=re.M)
    if count != 1:
        raise SystemExit("Missing unique release pin")
    if args.check and updated != source:
        raise SystemExit("The store pin does not match the current release payload")
    if not args.check:
        path.write_text(updated)
    print(tag)


if __name__ == "__main__":
    main()
