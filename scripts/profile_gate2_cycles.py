"""Attribute the compute time in a passing Gate 2 trace to result cycles and gaps."""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path


def profile_trace(trace: Path, comparison: Path) -> dict:
    verdict = json.loads(comparison.read_text(encoding="utf-8"))
    if not verdict["passed"] or verdict["mismatches"]:
        raise ValueError("The numerical comparison must have passed")
    frames = {}
    with trace.open(encoding="ascii", newline="") as stream:
        for row in csv.reader(stream):
            if row[0] == "I":
                _, case, cycle = row
                record = frames.setdefault(int(case), {"results": {}, "values": 0})
                if "issue" in record:
                    raise ValueError(f"Duplicate first issue for frame {case}")
                record["issue"] = int(cycle)
            elif row[0] == "T":
                _, case, layer, _, y, x, _, cycle = row
                record = frames[int(case)]
                coord = tuple(map(int, (layer, y, x)))
                if record["results"].setdefault(int(cycle), coord) != coord:
                    raise ValueError(f"Multiple result locations in cycle {cycle}")
                record["values"] += 1

    if sum(frame["values"] for frame in frames.values()) != verdict["trace_values"]:
        raise ValueError("Trace value count does not match the passing comparison")

    profiles = []
    for expected in verdict["cycles_per_frame"]:
        case = expected["case_id"]
        frame = frames.pop(case)
        results = sorted(frame["results"].items())
        if frame["issue"] != expected["first_mac_issue_cycle"] or results[-1][0] != expected["last_layer_result_cycle"]:
            raise ValueError(f"Cycle endpoints differ from the comparison for frame {case}")
        gaps = {key: Counter() for key in ("same_window", "next_column", "row_or_layer_transition")}
        columns_by_layer = {}
        for (prev_cycle, prev), (cycle, coord) in zip(results, results[1:]):
            if prev == coord:
                bucket = "same_window"
            elif prev[:2] == coord[:2] and coord[2] == prev[2] + 1:
                bucket = "next_column"
                columns_by_layer.setdefault(coord[0], Counter())[cycle - prev_cycle] += 1
            else:
                bucket = "row_or_layer_transition"
            gaps[bucket][cycle - prev_cycle] += 1
        initial = results[0][0] - frame["issue"]
        no_result = {bucket: sum((gap - 1) * count for gap, count in spans.items())
                     for bucket, spans in gaps.items()}
        total = initial + len(results) + sum(no_result.values())
        if initial < 0 or total != expected["compute_cycles"]:
            raise ValueError(f"Cycle totals differ from the comparison for frame {case}")
        profiles.append({
            "case_id": case,
            "mode": expected["mode"],
            "compute_cycles": total,
            "result_cycles": len(results),
            "first_issue_before_first_result_cycles": initial,
            "cycles_without_result_by_transition": no_result,
            "result_to_result_gap_histograms": gaps,
            "next_column_gap_histograms_by_layer": columns_by_layer,
        })
    if frames:
        raise ValueError("Trace has cases missing from the comparison")
    with trace.open("rb") as capture:
        trace_sha256 = hashlib.file_digest(capture, "sha256").hexdigest()
    return {
        "scope": "Measured result gaps; no-result cycles are not direct counts of internal FSM states",
        "trace_sha256": trace_sha256,
        "comparison_sha256": hashlib.sha256(comparison.read_bytes()).hexdigest(),
        "size": verdict["size"],
        "frames": profiles,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--comparison", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(profile_trace(args.trace, args.comparison), indent=2))


if __name__ == "__main__":
    main()
