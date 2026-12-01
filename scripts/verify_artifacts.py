"""Verify that committed result files match the submitted snapshot."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "manifests" / "output_sha256.sha256"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    failures: list[str] = []
    rows = 0
    for raw_line in MANIFEST.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        expected, relative = line.split(maxsplit=1)
        path = ROOT / relative
        rows += 1
        if not path.is_file():
            failures.append(f"missing: {relative}")
            continue
        actual = sha256(path)
        status = "OK" if actual == expected else "MISMATCH"
        print(f"{status:8} {relative}")
        if actual != expected:
            failures.append(f"hash mismatch: {relative}")

    if failures:
        print("\nArtifact verification failed:", file=sys.stderr)
        for failure in failures:
            print(f"- {failure}", file=sys.stderr)
        return 1

    print(f"\nVerified {rows} result files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
