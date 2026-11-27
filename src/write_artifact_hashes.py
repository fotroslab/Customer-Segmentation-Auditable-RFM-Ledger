"""Write SHA-256 hashes for project-authored files, excluding transient dependencies."""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "reports/ARTIFACT_SHA256.txt"
EXCLUDED_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache"}


def main():
    lines = ["# SHA-256 of R01 files at generation time; this manifest and transient/raw caches are excluded."]
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path == OUTPUT:
            continue
        relative = path.relative_to(ROOT)
        if any(part in EXCLUDED_DIRS for part in relative.parts) or relative.parts[:2] == ("data", "raw"):
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {relative.as_posix()}")
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(lines)-1} file hashes to {OUTPUT}")


if __name__ == "__main__":
    main()
