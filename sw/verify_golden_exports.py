"""Independent format, word-count, and SHA-256 verifier for exported goldens."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any


def verify_manifest(root: str | Path, manifest_path: str | Path | None = None) -> list[str]:
    """Return all manifest/payload validation errors without changing files."""
    export_root = Path(root).resolve()
    manifest = Path(manifest_path) if manifest_path is not None else export_root / "golden_checksums.json"
    errors: list[str] = []
    try:
        document = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"cannot read manifest {manifest}: {exc}"]

    if not isinstance(document, dict) or document.get("schema_version") != 1:
        return [f"{manifest}: unsupported manifest schema"]
    entries = document.get("files")
    if not isinstance(entries, list) or not entries:
        return [f"{manifest}: files must be a nonempty list"]

    seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            errors.append(f"{manifest}: file entry must be an object")
            continue
        relative = entry.get("path")
        if not isinstance(relative, str) or not relative:
            errors.append(f"{manifest}: file entry has no path")
            continue
        if relative in seen:
            errors.append(f"{manifest}: duplicate file entry {relative}")
            continue
        seen.add(relative)
        target = (export_root / Path(relative)).resolve()
        if not target.is_relative_to(export_root):
            errors.append(f"{relative}: path escapes export root")
            continue
        bits = entry.get("word_width_bits")
        shape = entry.get("shape")
        count = entry.get("word_count")
        if bits not in (8, 32):
            errors.append(f"{relative}: word_width_bits must be 8 or 32")
            continue
        if (
            not isinstance(shape, list)
            or not shape
            or any(type(size) is not int or size <= 0 for size in shape)
        ):
            errors.append(f"{relative}: shape must contain positive integer dimensions")
            continue
        expected_count = math.prod(shape)
        if type(count) is not int or count != expected_count:
            errors.append(f"{relative}: word_count does not match shape")
            continue
        if not isinstance(entry.get("layout"), str) or not entry["layout"]:
            errors.append(f"{relative}: layout is missing")
            continue
        if not isinstance(entry.get("sha256"), str) or re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]) is None:
            errors.append(f"{relative}: invalid SHA-256 value")
            continue
        try:
            payload = target.read_bytes()
        except OSError as exc:
            errors.append(f"{relative}: cannot read export: {exc}")
            continue

        actual_hash = hashlib.sha256(payload).hexdigest()
        if actual_hash != entry["sha256"]:
            errors.append(
                f"{relative}: SHA-256 mismatch, expected {entry['sha256']}, got {actual_hash}"
            )
            continue
        width = bits // 4
        lines = payload.splitlines()
        if not payload.endswith(b"\n") or b"\r" in payload:
            errors.append(f"{relative}: canonical encoding requires LF-terminated lines")
            continue
        if len(lines) != count:
            errors.append(f"{relative}: expected {count} words, found {len(lines)}")
            continue
        if any(re.fullmatch(rb"[0-9a-f]{" + str(width).encode("ascii") + rb"}", line) is None for line in lines):
            errors.append(f"{relative}: word must be lowercase, exactly {width} hex digits")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Independently verify exported golden file hashes and canonical word layout."
    )
    parser.add_argument("--root", required=True, help="export root containing the manifest and golden/ payloads")
    parser.add_argument(
        "--manifest",
        help="manifest path (default: <root>/golden_checksums.json)",
    )
    args = parser.parse_args(argv)
    errors = verify_manifest(args.root, args.manifest)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"Golden manifest verified: {Path(args.root) / 'golden_checksums.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
