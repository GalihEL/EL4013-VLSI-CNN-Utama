#!/usr/bin/env python3
"""Exercise the ZERO7 SPI wrapper against the trained core in Icarus."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SW = ROOT / "sw"
sys.path.insert(0, str(SW))
from integer_reference import integer_golden  # noqa: E402

DEFAULT_BIN = Path(r"C:\Users\rbmoh\Kuliah\Semester 7\VLSI\iverilog\bin")
BOARD_FILES = ("cnn_frame_adapter.v", "zero7_clocking.v", "zero7_cnn_top.v")


def load_weights(mode: int) -> dict[str, np.ndarray]:
    prefix = "mode0_denoise" if mode == 0 else "mode1_deblur"
    bank = SW / "trained_64x64"
    shapes = {"w1": (72, 8, np.int8), "b1": (8, 32, np.int32),
              "w2": (576, 8, np.int8), "b2": (8, 32, np.int32),
              "w3": (72, 8, np.int8), "b3": (1, 32, np.int32)}
    arrays: dict[str, np.ndarray] = {}
    for key, (length, bits, dtype) in shapes.items():
        payload = (bank / f"{prefix}_{key}.hex").read_text(encoding="ascii").splitlines()
        if len(payload) != length:
            raise ValueError(f"{prefix}_{key}: expected {length} words, found {len(payload)}")
        sign = 1 << (bits - 1)
        modulus = 1 << bits
        values = np.asarray([int(word, 16) - modulus if int(word, 16) & sign else int(word, 16)
                             for word in payload], dtype=np.int64)
        arrays[key] = values.astype(dtype)
    arrays["w1"] = arrays["w1"].reshape(8, 1, 3, 3)
    arrays["w2"] = arrays["w2"].reshape(8, 8, 3, 3)
    arrays["w3"] = arrays["w3"].reshape(1, 8, 3, 3)
    return arrays


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--icarus-bin", type=Path, default=DEFAULT_BIN)
    parser.add_argument("--core-rtl-dir", type=Path, default=ROOT / "hw_rtl" / "rtl",
                        help="RTL directory containing the merged proposed core (defaults to repository RTL)")
    parser.add_argument("--log", type=Path, default=ROOT / "docs" / "evidence" / "zero7_spi_regression.log")
    args = parser.parse_args()
    iverilog = args.icarus_bin / "iverilog.exe"
    vvp = args.icarus_bin / "vvp.exe"
    if not iverilog.exists() or not vvp.exists():
        parser.error(f"Icarus executables not found under {args.icarus_bin}")
    if not (args.core_rtl_dir / "cnn_proposed_top.v").is_file():
        parser.error(f"proposed core RTL missing from {args.core_rtl_dir}")

    width = height = 4
    pixels = width * height
    sample_path = SW / "trained_64x64" / "mode0_denoise_input.hex"
    image_words = [int(word, 16) for word in sample_path.read_text(encoding="ascii").splitlines()]
    image = np.asarray(image_words[:pixels], dtype=np.uint8).reshape(height, width)
    expected_rows = []
    for mode in (0, 1, 0):
        expected_rows.extend(integer_golden(image, load_weights(mode)).output_0_255.reshape(-1).tolist())

    args.log.parent.mkdir(parents=True, exist_ok=True)
    transcript: list[str] = []
    with tempfile.TemporaryDirectory(prefix="zero7_spi_") as work:
        workdir = Path(work)
        input_path = workdir / "spi_input.hex"
        expected_path = workdir / "spi_expected.hex"
        input_path.write_text("".join(f"{int(value):02x}\n" for value in image.reshape(-1)), encoding="ascii")
        expected_path.write_text("".join(f"{int(value):02x}\n" for value in expected_rows), encoding="ascii")
        sim_path = workdir / "zero7_spi.vvp"
        sources = [
            *(ROOT / "hw_rtl" / "rtl" / name for name in BOARD_FILES),
            ROOT / "hw_rtl" / "tb" / "tb_zero7_spi_transport.v",
            *(file for file in sorted(args.core_rtl_dir.glob("*.v")) if file.name not in BOARD_FILES),
        ]
        compile_args = [str(iverilog), "-g2012", "-Wall", "-s", "tb_zero7_spi_transport", "-o", str(sim_path), *(str(path) for path in sources)]
        build = subprocess.run(compile_args, cwd=ROOT, capture_output=True, text=True, check=False)
        transcript.extend(["$ " + " ".join(compile_args), build.stdout, build.stderr])
        if build.returncode:
            args.log.write_text("\n".join(transcript), encoding="utf-8")
            raise SystemExit(f"iverilog failed ({build.returncode}); see {args.log}")

        sim_args = [str(vvp), str(sim_path), f"+INPUT={input_path}", f"+EXPECTED={expected_path}"]
        sim = subprocess.run(sim_args, cwd=SW, capture_output=True, text=True, check=False, timeout=180)
        transcript.extend(["$ " + " ".join(sim_args), sim.stdout, sim.stderr])
        if sim.returncode:
            args.log.write_text("\n".join(transcript), encoding="utf-8")
            raise SystemExit(f"vvp failed ({sim.returncode}); see {args.log}")

    pass_markers = re.findall(r"^SPI_FRAME_PASS frame=(\d+) mode=(\d+) bytes=(\d+)(?: time_ns=\d+)?$", sim.stdout, re.MULTILINE)
    if pass_markers != [("0", "0", str(pixels)), ("1", "1", str(pixels)), ("2", "0", str(pixels))]:
        args.log.write_text("\n".join(transcript), encoding="utf-8")
        raise SystemExit(f"unexpected successful frame markers: {pass_markers}")
    if f"ZERO7_SPI_PASS frames=3 outputs={3*pixels} modes=0,1,0 malformed_header=detected" not in sim.stdout:
        args.log.write_text("\n".join(transcript), encoding="utf-8")
        raise SystemExit("missing SPI board-shell pass marker")
    transcript.append(f"PYTHON_GOLDEN_SCOREBOARD PASS frames=3 size={width}x{height} outputs={3*pixels} modes=0,1,0\n")
    args.log.write_text("\n".join(transcript), encoding="utf-8")
    print(f"PASS: SPI board shell, 3 trained-core frames at {width}x{height}, malformed header detected")
    print(f"Evidence: {args.log}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
