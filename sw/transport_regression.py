#!/usr/bin/env python3
"""Run a batched host-frame transaction through the Icarus transport seam."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
RTL = ROOT / "hw_rtl" / "rtl" / "cnn_frame_adapter.v"
TB = ROOT / "hw_rtl" / "tb" / "tb_cnn_frame_adapter.v"
DEFAULT_BIN = Path(r"C:\Users\rbmoh\Kuliah\Semester 7\VLSI\iverilog\bin")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--icarus-bin", type=Path, default=DEFAULT_BIN)
    parser.add_argument("--log", type=Path, default=ROOT / "docs" / "evidence" / "transport_regression.log")
    args = parser.parse_args()
    iverilog = args.icarus_bin / "iverilog.exe"
    vvp = args.icarus_bin / "vvp.exe"
    if not iverilog.exists() or not vvp.exists():
        parser.error(f"Icarus executables not found under {args.icarus_bin}")

    frames = 3
    width, height = 4, 3
    n = width * height
    payloads = [[(frame * 67 + i * 29 + 11) & 0xFF for i in range(n)] for frame in range(frames)]
    args.log.parent.mkdir(parents=True, exist_ok=True)
    transcript: list[str] = []
    with tempfile.TemporaryDirectory(prefix="cnn_transport_") as work:
        workdir = Path(work)
        input_file = workdir / "frame_transaction.hex"
        input_file.write_text("".join(f"{b:02x}\n" for row in payloads for b in row), encoding="ascii")
        sim_file = workdir / "transport.vvp"
        build = subprocess.run(
            [str(iverilog), "-g2012", "-Wall", "-s", "tb_cnn_frame_adapter", "-o", str(sim_file), str(RTL), str(TB)],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        transcript.extend(["$ " + " ".join(build.args), build.stdout, build.stderr])
        if build.returncode:
            args.log.write_text("\n".join(transcript), encoding="utf-8")
            raise SystemExit(f"iverilog failed ({build.returncode}); see {args.log}")
        sim = subprocess.run([str(vvp), str(sim_file), f"+INPUT={input_file}"], cwd=ROOT, capture_output=True, text=True, check=False)
        transcript.extend(["$ " + " ".join(sim.args), sim.stdout, sim.stderr])
        if sim.returncode:
            args.log.write_text("\n".join(transcript), encoding="utf-8")
            raise SystemExit(f"vvp failed ({sim.returncode}); see {args.log}")

    outputs = [(int(m.group(1)), int(m.group(2)), int(m.group(3), 16), int(m.group(4)))
               for m in re.finditer(r"^OUT (\d+) (\d+) ([0-9a-fA-F]{2}) (\d+)$", sim.stdout, re.MULTILINE)]
    expected = []
    for frame, payload in enumerate(payloads):
        mode = int(frame == 1)
        expected.extend((mode, i, value ^ (0xA5 if mode else 0), int(i == n - 1)) for i, value in enumerate(payload))
    if outputs != expected:
        mismatch = next((i for i, pair in enumerate(zip(outputs, expected)) if pair[0] != pair[1]), None)
        raise SystemExit(f"output scoreboard mismatch at beat {mismatch}; actual={len(outputs)} expected={len(expected)}")
    if f"TRANSPORT_PASS frames={frames} pixels_per_frame={n} output_beats={frames*n}" not in sim.stdout:
        raise SystemExit("missing simulator pass/count summary")
    transcript.append(f"PYTHON_SCOREBOARD PASS frames={frames} frame_bytes={n} beats={len(outputs)} modes=0,1,0\n")
    args.log.write_text("\n".join(transcript), encoding="utf-8")
    print(f"PASS: {frames} batched frames, {n} bytes each, {len(outputs)} checked output beats")
    print(f"Evidence: {args.log}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
