"""Create a reproducible offline source archive from the HA app directory."""

import gzip
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parent
FILES = (
    "Dockerfile",
    ".dockerignore",
    "config.yaml",
    "requirements.txt",
    "DOCS.md",
    "CHANGELOG.md",
    "README.md",
    "server.py",
    "index.html",
    "frame.py",
    "halftone.cpp",
    "fallback.jinja",
    "samples/coffee.jpg",
    "samples/chelsea.jpg",
    "samples/astronaut.jpg",
)


def build():
    dest = ROOT / "dist" / "ink_album.tar.gz"
    dest.parent.mkdir(exist_ok=True)
    with (
        dest.open("wb") as out,
        gzip.GzipFile(fileobj=out, mode="wb", mtime=0, filename="") as stream,
    ):
        with tarfile.open(fileobj=stream, mode="w") as tar:
            for name in FILES:
                path = ROOT / "album" / name
                meta = tarfile.TarInfo("ink_album/" + name)
                meta.size = path.stat().st_size
                with path.open("rb") as f:
                    tar.addfile(meta, f)
    print(dest)


if __name__ == "__main__":
    build()
