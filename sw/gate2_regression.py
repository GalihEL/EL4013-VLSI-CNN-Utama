"""Generate deterministic Gate 2 frame vectors and independently check RTL traces."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

SW_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SW_DIR))
from integer_reference import integer_golden  # noqa: E402


def read_hex(path: Path, bits: int, shape: tuple[int, ...]) -> np.ndarray:
    lines = path.read_text(encoding="ascii").splitlines()
    expected = int(np.prod(shape))
    if len(lines) != expected:
        raise ValueError(f"{path}: expected {expected} words, got {len(lines)}")
    vals = []
    for index, line in enumerate(lines):
        value = int(line, 16)
        if not 0 <= value < (1 << bits):
            raise ValueError(f"{path}:{index + 1}: value outside {bits}-bit range")
        if bits == 8 and value >= 128:
            value -= 256
        elif bits == 32 and value >= (1 << 31):
            value -= 1 << 32
        vals.append(value)
    dtype = np.int8 if bits == 8 else np.int32
    return np.asarray(vals, dtype=dtype).reshape(shape)


def weights_from_bank(bank: Path, mode: int) -> dict[str, np.ndarray]:
    prefix = "mode0_denoise" if mode == 0 else "mode1_deblur"
    return {
        "w1": read_hex(bank / f"{prefix}_w1.hex", 8, (8, 1, 3, 3)),
        "b1": read_hex(bank / f"{prefix}_b1.hex", 32, (8,)),
        "w2": read_hex(bank / f"{prefix}_w2.hex", 8, (8, 8, 3, 3)),
        "b2": read_hex(bank / f"{prefix}_b2.hex", 32, (8,)),
        "w3": read_hex(bank / f"{prefix}_w3.hex", 8, (1, 8, 3, 3)),
        "b3": read_hex(bank / f"{prefix}_b3.hex", 32, (1,)),
    }


def validate_bank_contract(bank: Path) -> None:
    params = json.loads((bank / "quant_params.json").read_text(encoding="utf-8"))
    expected = {
        "channels": [1, 8, 8, 1],
        "kernel_size": 3,
        "padding": "same_zero_pad_1",
        "residual_skip_conv3": True,
        "input_offset": -128,
        "shift": 7,
        "rounding": "round_half_up_add_64_rshift_7",
    }
    mismatches = {name: (params.get(name), value) for name, value in expected.items()
                  if params.get(name) != value}
    if mismatches:
        raise ValueError(f"quant_params.json is incompatible with Gate2 arithmetic: {mismatches}")
    required = [f"mode{mode}_{role}_{kind}.{ext}"
        for mode, role in ((0, "denoise"), (1, "deblur"))
        for kind in ("w1", "b1", "w2", "b2", "w3", "b3")
        for ext in ("hex", "mem")]
    missing = [name for name in required if not (bank / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Gate2 weight bank is missing payloads: {', '.join(missing)}")


def exported_frame(evidence: Path, weights: Mapping[str, np.ndarray],
                  relative_dir: str, size: int, mode: int,
                  name: str) -> tuple[str, int, np.ndarray, str]:
    folder = evidence / relative_dir
    centered = read_hex(folder / "input.mem", 8, (1, size, size))[0]
    image = (centered.astype(np.int16) + 128).astype(np.uint8)
    golden = integer_golden(image, weights)
    expected_layers = ((1, golden.conv1), (2, golden.conv2), (3, golden.conv3))
    for layer, expected in expected_layers:
        path = folder / f"conv{layer}.mem"
        actual = read_hex(path, 8, expected.shape)
        if not np.array_equal(actual, expected):
            mismatch = np.argwhere(actual != expected)[0].tolist()
            raise ValueError(f"fresh Python golden disagrees with Gate1 export {path}, index={mismatch}")
    return name, mode, image, relative_dir


def heldout_64_frames(
    evidence: Path, mode_weights: Mapping[int, Mapping[str, np.ndarray]]
) -> list[tuple[str, int, np.ndarray, str]]:
    return [
        exported_frame(evidence, mode_weights[0], "golden/64/mode0_denoise_pair_000", 64, 0,
                       "heldout_mode0_pair_000"),
        exported_frame(evidence, mode_weights[1], "golden/64/mode1_deblur_pair_000", 64, 1,
                       "heldout_mode1_pair_000"),
    ]


def frames(size: int, seed: int, count: int | None = None, evidence: Path | None = None,
           bank: Path | None = None, mode_weights: Mapping[int, Mapping[str, np.ndarray]] | None = None
           ) -> list[tuple[str, int, np.ndarray, str]]:
    rng = np.random.default_rng(seed)
    result: list[tuple[str, int, np.ndarray, str]] = []
    # Intentional mode sequence proves 0 -> 1 -> 0 without a reset.
    # Same input and no source/sink stalls makes switched frames directly
    # comparable with the following fixed-mode control frames.
    modes = (0, 1, 0, 0, 1, 1)
    for i, mode in enumerate(modes):
        image = np.full((size, size), 127, dtype=np.uint8)
        result.append((f"control_{i}_{'denoise' if mode == 0 else 'deblur'}", mode, image, "generated:constant_127"))
    desired = count if count is not None else (58 if size == 64 else 7)
    if size == 128 and desired >= 7:
        if evidence is None:
            raise ValueError("Gate2 requires `docs/evidence/golden/128` exported stress fixtures")
        native = (
            ("mode0_denoise_astronaut_y313_x299", 0),
            ("mode0_denoise_camera_y067_x066", 0),
            ("mode0_denoise_chelsea_y031_x231", 0),
            ("mode1_deblur_astronaut_y313_x299", 1),
            ("mode1_deblur_camera_y067_x066", 1),
            ("mode1_deblur_chelsea_y031_x231", 1),
        )
        if bank is None or mode_weights is None:
            raise ValueError("weight banks are required to recompute exported native 128x128 maps")
        result = [exported_frame(evidence, mode_weights[mode], f"golden/128/{directory}", size, mode, directory)
                  for directory, mode in native]
        alternating = np.indices((size, size)).sum(axis=0) & 1
        result.append(("checkerboard_extremes", 0, (alternating * 255).astype(np.uint8), "generated:checkerboard"))
        return result[:desired]
    if desired <= 6:
        return result[:desired]
    if size == 64:
        if evidence is None:
            raise ValueError("Gate2 requires `docs/evidence/golden/64` heldout fixtures")
        if bank is None or mode_weights is None:
            raise ValueError("weight banks are required to recompute exported heldout 64x64 maps")
        result.extend(heldout_64_frames(evidence, mode_weights))
    alternating = np.indices((size, size)).sum(axis=0) & 1
    result.append(("checkerboard_extremes", 0, (alternating * 255).astype(np.uint8), "generated:checkerboard"))
    result.append(("inverse_checkerboard_extremes", 1, ((1 - alternating) * 255).astype(np.uint8), "generated:inverse_checkerboard"))
    result.append(("all_minus128", 0, np.zeros((size, size), dtype=np.uint8), "generated:all_minus128"))
    result.append(("all_plus127", 1, np.full((size, size), 255, dtype=np.uint8), "generated:all_plus127"))
    # Single-pixel impulses at each padded corner and edge midpoint, with both polarities.
    points = ((0, 0), (0, size - 1), (size - 1, 0), (size - 1, size - 1),
              (0, size // 2), (size - 1, size // 2), (size // 2, 0), (size // 2, size - 1))
    for n, (y, x) in enumerate(points):
        for polarity, value in (("low", 0), ("high", 255)):
            image = np.full((size, size), 128, dtype=np.uint8)
            image[y, x] = value
            result.append((f"impulse_{n}_{polarity}", n & 1, image, f"generated:edge_impulse_{n}_{polarity}"))
    while len(result) < desired:
        index = len(result)
        # A reproducible mix of full-range random, row/column ramps and sparse noise.
        if index % 3 == 0:
            image = rng.integers(0, 256, (size, size), dtype=np.uint8)
            label = "random"
        elif index % 3 == 1:
            base = rng.integers(0, 256, size, dtype=np.uint8)
            image = np.broadcast_to(base[None, :], (size, size)).copy()
            label = "row_pattern"
        else:
            image = np.full((size, size), 128, dtype=np.uint8)
            ys = rng.integers(0, size, size * 2)
            xs = rng.integers(0, size, size * 2)
            image[ys, xs] = rng.integers(0, 256, len(ys), dtype=np.uint8)
            label = "sparse"
        result.append((f"{label}_{index:03d}", index & 1, image, f"generated:{label}:seed={seed}"))
    return result[:desired]


def generate(args: argparse.Namespace) -> None:
    if args.heldout_only and args.size != 64:
        raise ValueError("--heldout-only requires --size 64")
    out = Path(args.out).resolve()
    bank = Path(args.bank).resolve()
    evidence = Path(args.evidence).resolve()
    validate_bank_contract(bank)
    mode_weights = {mode: weights_from_bank(bank, mode) for mode in (0, 1)}
    out.mkdir(parents=True, exist_ok=True)
    case_rows = []
    input_file = out / "inputs.mem"
    mode_file = out / "modes.mem"
    mode_file.write_text("", encoding="ascii")
    with input_file.open("w", encoding="ascii", newline="\n") as stream:
        generated_frames = (
            heldout_64_frames(evidence, mode_weights) if args.heldout_only
            else frames(args.size, args.seed, args.count, evidence, bank, mode_weights)
        )
        if args.size == 64 and len(generated_frames) == 58:
            if sum(source.startswith("golden/64/") for _, _, _, source in generated_frames) != 2:
                raise ValueError("full 64x64 suite must include both exported heldout fixtures")
            if sum(source.startswith("generated:") for _, _, _, source in generated_frames[8:]) != 50:
                raise ValueError("full 64x64 suite must include exactly 50 adversarial frames after six controls and two heldout cases")
        if args.size == 128 and len(generated_frames) == 7:
            native_sources = [source for _, _, _, source in generated_frames[:6]]
            if len(native_sources) != 6 or any(not source.startswith("golden/128/") for source in native_sources):
                raise ValueError("full 128x128 stress suite must include all six native exported fixtures")
        for case_id, (name, mode, image, source) in enumerate(generated_frames):
            with mode_file.open("a", encoding="ascii", newline="\n") as modes:
                modes.write(f"{mode:x}\n")
            for value in image.reshape(-1):
                stream.write(f"{int(value):02x}\n")
            gold = integer_golden(image, mode_weights[mode])
            gdir = out / f"case_{case_id:03d}"
            gdir.mkdir(exist_ok=True)
            for layer, tensor in ((1, gold.conv1), (2, gold.conv2), (3, gold.conv3)):
                (gdir / f"conv{layer}.hex").write_text(
                    "".join(f"{int(v) & 255:02x}\n" for v in tensor.reshape(-1)),
                    encoding="ascii",
                )
            case_rows.append({"case_id": case_id, "name": name, "mode": mode, "source": source,
                              "input_offset": case_id * args.size * args.size,
                              "pixels": args.size * args.size})
    (out / "cases.json").write_text(json.dumps({"seed": args.seed, "size": args.size,
        "cases": case_rows}, indent=2) + "\n", encoding="utf-8")
    print(f"generated size={args.size} cases={len(case_rows)} seed={args.seed} out={out}")


def signed_hex(value: str) -> int:
    raw = int(value, 16) & 0xFF
    return raw - 256 if raw >= 128 else raw


def compare(args: argparse.Namespace) -> None:
    root = Path(args.vectors)
    cases_doc = json.loads((root / "cases.json").read_text(encoding="utf-8"))
    log = Path(args.trace)
    case_map = {item["case_id"]: item for item in cases_doc["cases"]}
    size = cases_doc["size"]
    pixels = size * size
    layer_sizes = {1: 8 * pixels, 2: 8 * pixels, 3: pixels}
    layer_offsets = {1: 0, 2: layer_sizes[1], 3: layer_sizes[1] + layer_sizes[2]}
    total_per_case = sum(layer_sizes.values())
    mismatch_records: list[dict[str, int | str | None]] = []
    trace_count = output_count = expected_trace_count = expected_output_count = 0
    issue_cycles: dict[int, int] = {}
    result_cycles: dict[int, int] = {}
    frame_cycles: dict[int, dict[str, int]] = {}
    finished_cases = 0
    current_case = -1
    expected = np.empty(total_per_case, dtype=np.int16)
    seen = np.zeros(total_per_case, dtype=np.bool_)
    expected_outputs = np.empty(pixels, dtype=np.uint8)
    seen_outputs = np.zeros(pixels, dtype=np.bool_)

    def load_case(case_id: int) -> None:
        nonlocal expected, seen, expected_outputs, seen_outputs, expected_trace_count, expected_output_count
        if case_id not in case_map:
            raise ValueError(f"trace references unknown case {case_id}")
        expected.fill(0)
        seen.fill(False)
        seen_outputs.fill(False)
        for layer in (1, 2, 3):
            channels = 1 if layer == 3 else 8
            path = root / f"case_{case_id:03d}" / f"conv{layer}.hex"
            words = path.read_text(encoding="ascii").splitlines()
            expected_words = channels * pixels
            if len(words) != expected_words:
                raise ValueError(f"truncated golden {path}: expected {expected_words}, got {len(words)}")
            start = layer_offsets[layer]
            expected[start:start + expected_words] = [signed_hex(word) for word in words]
        conv3 = expected[layer_offsets[3]:]
        expected_outputs[:] = np.clip(conv3 + 128, 0, 255).astype(np.uint8)
        expected_trace_count += total_per_case
        expected_output_count += pixels

    def select_case(case_id: int, line_no: int) -> None:
        nonlocal current_case
        if case_id == current_case:
            return
        if case_id < current_case:
            raise ValueError(f"out-of-order case record at line {line_no}: {case_id}")
        finish_case(current_case)
        current_case = case_id
        load_case(case_id)

    def finish_case(case_id: int) -> None:
        nonlocal finished_cases
        if case_id < 0:
            return
        missing_trace = np.flatnonzero(~seen)
        for flat_index in missing_trace[:max(0, 100 - len(mismatch_records))]:
            layer = 1 if flat_index < layer_offsets[2] else (2 if flat_index < layer_offsets[3] else 3)
            local = int(flat_index) - layer_offsets[layer]
            channels = 1 if layer == 3 else 8
            channel, rem = divmod(local, pixels)
            y, x = divmod(rem, size)
            mismatch_records.append({"case_id": case_id, "layer": layer, "channel": channel,
                "y": y, "x": x, "expected": int(expected[flat_index]), "actual": None,
                "kind": "missing_trace"})
        missing_output = np.flatnonzero(~seen_outputs)
        for index in missing_output[:max(0, 100 - len(mismatch_records))]:
            mismatch_records.append({"case_id": case_id, "index": int(index),
                "expected": int(expected_outputs[index]), "actual": None, "kind": "missing_output"})
        if case_id not in issue_cycles or case_id not in result_cycles:
            raise ValueError(f"missing cycle markers for case {case_id}")
        finished_cases += 1

    with log.open("r", encoding="ascii") as stream:
        for line_no, line in enumerate(stream, 1):
            fields = line.rstrip("\n").split(",")
            if fields[0] == "C" and len(fields) == 4:
                _, case_s, cycle_s, mode_s = fields
                case_id, cycle, mode = int(case_s), int(cycle_s), int(mode_s)
                select_case(case_id, line_no)
                if mode not in (0, 1) or mode != case_map[case_id]["mode"]:
                    raise ValueError(f"command mode mismatch at line {line_no}")
                metrics = frame_cycles.setdefault(case_id, {})
                if "command" in metrics:
                    raise ValueError(f"duplicate command marker at line {line_no}")
                metrics["command"] = cycle
            elif fields[0] == "S" and len(fields) == 4:
                _, case_s, index_s, cycle_s = fields
                case_id, index, cycle = int(case_s), int(index_s), int(cycle_s)
                select_case(case_id, line_no)
                if index not in (0, pixels - 1):
                    raise ValueError(f"unexpected input marker index at line {line_no}: {index}")
                name = "input_first" if index == 0 else "input_last"
                metrics = frame_cycles.setdefault(case_id, {})
                if name in metrics:
                    raise ValueError(f"duplicate {name} marker at line {line_no}")
                metrics[name] = cycle
            elif fields[0] == "T" and len(fields) == 8:
                _, case_s, layer_s, channel_s, y_s, x_s, value_s, cycle_s = fields
                case_id, layer, channel, y, x = map(int, (case_s, layer_s, channel_s, y_s, x_s))
                select_case(case_id, line_no)
                channels = 1 if layer == 3 else 8 if layer in (1, 2) else 0
                if not channels or not (0 <= channel < channels and 0 <= y < size and 0 <= x < size):
                    raise ValueError(f"invalid trace coordinate at line {line_no}: {fields!r}")
                flat_index = layer_offsets[layer] + channel * pixels + y * size + x
                if seen[flat_index]:
                    raise ValueError(f"duplicate trace coordinate at line {line_no}: {fields!r}")
                seen[flat_index] = True
                actual = signed_hex(value_s)
                trace_count += 1
                if actual != expected[flat_index] and len(mismatch_records) < 100:
                    mismatch_records.append({"case_id": case_id, "layer": layer, "channel": channel,
                        "y": y, "x": x, "expected": int(expected[flat_index]),
                        "actual": actual, "kind": "value"})
                result_cycles[case_id] = max(result_cycles.get(case_id, 0), int(cycle_s))
            elif fields[0] == "O" and len(fields) == 5:
                _, case_s, index_s, value_s, cycle_s = fields
                case_id, index = int(case_s), int(index_s)
                select_case(case_id, line_no)
                if not 0 <= index < pixels:
                    raise ValueError(f"invalid output index at line {line_no}: {index}")
                if seen_outputs[index]:
                    raise ValueError(f"duplicate output at line {line_no}: case={case_id}, index={index}")
                seen_outputs[index] = True
                actual = int(value_s, 16)
                output_count += 1
                output_metrics = frame_cycles.setdefault(case_id, {})
                output_metrics.setdefault("output_first", int(cycle_s))
                if index == pixels - 1:
                    output_metrics["output_last"] = int(cycle_s)
                if actual != int(expected_outputs[index]) and len(mismatch_records) < 100:
                    mismatch_records.append({"case_id": case_id, "index": index,
                        "expected": int(expected_outputs[index]), "actual": actual, "kind": "output"})
            elif fields[0] == "I" and len(fields) == 3:
                _, case_s, cycle_s = fields
                case_id = int(case_s)
                if case_id not in case_map or case_id in issue_cycles:
                    raise ValueError(f"duplicate or unknown issue marker at line {line_no}: {fields!r}")
                issue_cycles[case_id] = int(cycle_s)
            else:
                raise ValueError(f"malformed trace line {line_no}: {line.rstrip()!r}")

    finish_case(current_case)
    checked = {"cases": finished_cases, "trace_values": trace_count, "outputs": output_count,
               "mismatches": mismatch_records,
               "cycles_per_frame": [], "seed": cases_doc["seed"], "size": cases_doc["size"],
               "case_sources": [{"case_id": item["case_id"], "name": item["name"],
                                 "mode": item["mode"], "source": item["source"]}
                                for item in cases_doc["cases"]]}
    prior_output_cycle = None
    for case_id, case in case_map.items():
        if case_id not in issue_cycles or case_id not in result_cycles:
            raise ValueError(f"missing cycle markers for case {case_id}")
        frame = frame_cycles.get(case_id, {})
        required_marks = ("command", "input_first", "input_last", "output_first", "output_last")
        if any(mark not in frame for mark in required_marks):
            raise ValueError(f"missing frame cycle marker(s) for case {case_id}: "
                             f"{[mark for mark in required_marks if mark not in frame]}")
        row = {"case_id": case_id,
            "mode": case["mode"],
            "command_cycle": frame["command"],
            "first_input_accept_cycle": frame["input_first"],
            "last_input_accept_cycle": frame["input_last"],
            "first_mac_issue_cycle": issue_cycles[case_id],
            "first_output_accept_cycle": frame["output_first"],
            "last_output_accept_cycle": frame["output_last"],
            "last_layer_result_cycle": result_cycles[case_id],
            "input_cycles": frame["input_last"] - frame["input_first"] + 1,
            "command_to_first_issue_cycles": issue_cycles[case_id] - frame["command"],
            "input_last_to_first_issue_cycles": issue_cycles[case_id] - frame["input_last"],
            "compute_cycles": result_cycles[case_id] - issue_cycles[case_id] + 1,
            "command_to_last_output_cycles": frame["output_last"] - frame["command"] + 1,
            "input_last_to_last_output_cycles": frame["output_last"] - frame["input_last"] + 1,
            "frame_interval_before_command_cycles": None if prior_output_cycle is None else
                frame["command"] - prior_output_cycle,
        }
        checked["cycles_per_frame"].append(row)
        prior_output_cycle = frame["output_last"]
    row_by_id = {row["case_id"]: row for row in checked["cycles_per_frame"]}
    mode_switch_pairs = (("mode0_return", 2, 3), ("mode1_switch", 1, 5)) \
        if size == 64 and len(case_map) >= 6 and all(
            case_map[index]["name"].startswith("control_") for index in range(6)
        ) else ()
    switch_results = {}
    for label, switched_id, control_id in mode_switch_pairs:
        switched, control = row_by_id[switched_id], row_by_id[control_id]
        switch_results[label] = {
            "switched_case_id": switched_id,
            "same_mode_control_case_id": control_id,
            "switched_compute_cycles": switched["compute_cycles"],
            "control_compute_cycles": control["compute_cycles"],
            "compute_overhead_cycles": switched["compute_cycles"] - control["compute_cycles"],
            "switched_command_to_last_output_cycles": switched["command_to_last_output_cycles"],
            "control_command_to_last_output_cycles": control["command_to_last_output_cycles"],
            "command_to_output_overhead_cycles": switched["command_to_last_output_cycles"] -
                control["command_to_last_output_cycles"],
            "control_frame_interval_cycles": control["frame_interval_before_command_cycles"],
        }
    checked["mode_switch_comparison"] = switch_results
    overheads = [max(result["compute_overhead_cycles"],
                      result["command_to_output_overhead_cycles"])
                 for result in switch_results.values()]
    checked["mode_switch_delta_cycles"] = max(overheads) if overheads else None
    if overheads and checked["mode_switch_delta_cycles"] > 1:
        checked["mismatches"].append({"kind": "mode_switch_overhead",
            "limit_cycles": 1, "observed_cycles": checked["mode_switch_delta_cycles"]})
    if checked["cases"] != len(case_map):
        raise ValueError(f"case count mismatch: expected {len(case_map)}, got {checked['cases']}")
    if trace_count != expected_trace_count:
        raise ValueError(f"trace count mismatch: expected {expected_trace_count}, got {trace_count}")
    if output_count != expected_output_count:
        raise ValueError(f"output count mismatch: expected {expected_output_count}, got {output_count}")
    checked["expected_trace_values"] = expected_trace_count
    checked["passed"] = not checked["mismatches"] and trace_count == expected_trace_count
    out_json = Path(args.json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(checked, indent=2) + "\n", encoding="utf-8")
    print(f"diff cases={checked['cases']} trace={trace_count}/{expected_trace_count} "
          f"outputs={output_count}/{expected_output_count} mismatches={len(checked['mismatches'])} "
          f"passed={checked['passed']} json={out_json}")
    if not checked["passed"]:
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("generate")
    make.add_argument("--size", type=int, choices=(64, 128), required=True)
    make.add_argument("--bank", required=True)
    make.add_argument("--evidence", required=True)
    make.add_argument("--out", required=True)
    make.add_argument("--seed", type=int, default=20261206)
    selection = make.add_mutually_exclusive_group()
    selection.add_argument("--count", type=int)
    selection.add_argument("--heldout-only", action="store_true",
                           help="Generate the two trained-export heldout frames at 64x64")
    make.set_defaults(func=generate)
    check = sub.add_parser("compare")
    check.add_argument("--vectors", required=True)
    check.add_argument("--trace", required=True)
    check.add_argument("--json", required=True)
    check.set_defaults(func=compare)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
