"""Build the local source ZIP and replay the default verifier from a clean unzip."""

import argparse
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
CHECKPOINTS = ("mode0_denoise.pt", "mode1_deblur.pt")
SOURCE_DIRS = ("sw/", "hw_rtl/", "fpga/", "scripts/")
DOCUMENT_DIRS = ("docs/evidence/", "docs/paper/", "docs/slides/", "docs/tutorial/")
ROOT_FILES = ("README.md", "docs/refresh_deliverables.py")
EXCLUDED_DIRS = ("sw/pynq_demo/dataset/", "hw_rtl/sim/", "fpga/build/")
EXCLUDED_SUFFIXES = (".exe", ".vcd", ".vvp", ".pyc", ".jou", ".dcp", ".bit", ".lic")


def package(output: Path, checkpoints: Path) -> int:
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    candidates = tracked.decode("utf-8").split("\0")
    members = {
        name: ROOT / name
        for name in candidates
        if (name in ROOT_FILES or name.startswith(SOURCE_DIRS + DOCUMENT_DIRS))
        and not name.startswith(EXCLUDED_DIRS)
        and not name.endswith(EXCLUDED_SUFFIXES)
        and not {".Xil", "__pycache__", ".venv"}.intersection(PurePosixPath(name).parts)
    }
    for filename in CHECKPOINTS:
        members[f"sw/checkpoints/{filename}"] = checkpoints / filename
    for name, path in members.items():
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing or unsupported source file {name}: {path}")

    output.parent.mkdir(parents=True, exist_ok=True)
    staging = output.with_suffix(".partial.zip")
    log_path = ROOT / "docs/evidence/cleanroom_repro.log"
    with ZipFile(staging, "w", compression=ZIP_DEFLATED) as archive:
        for name, source in sorted(members.items()):
            archive.write(source, name)

    pwsh = shutil.which("pwsh")
    if not pwsh:
        raise FileNotFoundError("PowerShell 7 (pwsh) is required for the clean-room replay")
    with tempfile.TemporaryDirectory(prefix="vlsi cleanroom ") as temp_dir:
        extraction = Path(temp_dir)
        with ZipFile(staging) as archive:
            bad = archive.testzip()
            if bad is not None:
                raise ValueError(f"ZIP integrity check failed for {bad}")
            archive.extractall(extraction)
        env = os.environ.copy()
        env["VLSI_CNN_CHECKPOINT_DIR"] = str(extraction / "sw/checkpoints")
        command = [pwsh, "-NoProfile", "-File", r".\scripts\verify.ps1"]
        with log_path.open("w", encoding="utf-8", newline="\n") as log:
            log.write(f"Archive entries: {len(members)}\nExtracted to: {extraction}\n")
            log.write(f"Command: {' '.join(command)}\n")
            log.flush()
            result = subprocess.run(command, cwd=extraction, env=env, stdout=log, stderr=subprocess.STDOUT)
            log.write(f"\nVerifier exit code: {result.returncode}\n")
    print(f"Clean-room verifier exit {result.returncode}. Log: {log_path}")
    if result.returncode == 0:
        staging.replace(output)
        print(f"Verified source ZIP: {output}")
    else:
        print(f"Failed replay archive retained at {staging}")
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist/el4013-source.zip")
    parser.add_argument(
        "--checkpoints", type=Path,
        default=Path(os.environ.get("VLSI_CNN_CHECKPOINT_DIR", ROOT / "sw/checkpoints")),
    )
    args = parser.parse_args()
    return package(args.output.resolve(), args.checkpoints.resolve())


if __name__ == "__main__":
    raise SystemExit(main())
