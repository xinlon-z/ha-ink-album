"""Build the release payload from an explicit list of public runtime files."""

from hashlib import sha256
from pathlib import Path
from tarfile import TarInfo
from tarfile import open as open_tar

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / "dist" / "ink-album.tar"
FILES = (
    "__init__.py",
    "__main__.py",
    "config.py",
    "frame.py",
    "images.py",
    "storage.py",
    "migration.py",
    "home_assistant.py",
    "web.py",
    "halftone.cpp",
    "fallback.jinja",
    "static/index.html",
    "static/app.css",
    "static/app.js",
    "static/locale.js",
    "static/sidebar.js",
    "samples/coffee.jpg",
    "samples/chelsea.jpg",
    "samples/astronaut.jpg",
)


def build():
    PAYLOAD.parent.mkdir(exist_ok=True)
    with open_tar(PAYLOAD, "w") as archive:
        manifest = "ink_album/config.yaml"
        for name in [manifest, "requirements.txt", *("ink_album/" + file for file in FILES)]:
            path = ROOT / name if name == manifest else ROOT / "src" / name
            if path.is_symlink():
                raise ValueError(f"Unexpected symbolic link: {path}")
            entry = TarInfo(name)
            entry.size = path.stat().st_size
            with path.open("rb") as content:
                archive.addfile(entry, content)
    digest = sha256(PAYLOAD.read_bytes()).hexdigest()
    (PAYLOAD.parent / "SHA256SUMS").write_text(f"{digest}  {PAYLOAD.name}\n")
    print(digest)


if __name__ == "__main__":
    build()
