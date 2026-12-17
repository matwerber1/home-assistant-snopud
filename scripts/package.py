"""Build a reproducible manual installation archive from a tagged Git tree."""

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "custom_components/snopud/"
DIST = ROOT / "dist"


def git(*args: str) -> bytes:
    """Read the checked-out commit without including untracked local files."""
    return subprocess.check_output(["git", *args], cwd=ROOT)


def build() -> None:
    """Write the runtime files and a checksum for manual installations."""
    version = json.loads(git("show", f"HEAD:{PREFIX}manifest.json"))["version"]
    DIST.mkdir(exist_ok=True)
    target = DIST / f"home-assistant-snopud-v{version}.zip"
    paths = git("ls-tree", "-r", "--name-only", "HEAD", PREFIX).decode().splitlines()
    assets = {
        "manifest.json",
        "services.yaml",
        "brand/icon.png",
        "www/explorer.js",
        "www/style.css",
        "translations/en.json",
    }
    with zipfile.ZipFile(target, "w") as archive:
        for path in sorted(paths):
            name = path.removeprefix(PREFIX)
            if name not in assets and not ("/" not in name and name.endswith(".py")):
                raise ValueError(f"Unexpected component file {path}")
            info = zipfile.ZipInfo(path)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, git("show", f"HEAD:{path}"))
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (DIST / "SHA256SUMS").write_text(f"{digest}  {target.name}\n", encoding="ascii")


if __name__ == "__main__":
    build()
