"""Read Vivado timing and utilization reports from one or more ablation runs."""

import argparse
import json
from pathlib import Path
import re


def utilization(report: Path) -> dict[str, int | float]:
    table = {}
    for line in report.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.startswith("|"):
            continue
        name, *values = [cell.strip() for cell in line.split("|")[1:-1]]
        if values and re.fullmatch(r"\d[\d,]*(?:\.\d+)?", values[0]):
            value = values[0].replace(",", "")
            table[name] = float(value) if "." in value else int(value)

    def used(*names):
        for name in names:
            if name in table:
                return table[name]
        raise ValueError(f"{report}: missing utilization rows {names}")

    return {
        "lut": used("Slice LUTs", "Slice LUTs*", "CLB LUTs", "CLB LUTs*"),
        "ff": used("Register as Flip Flop"),
        "bram36_equivalent": used("Block RAM Tile"),
        "dsp": used("DSPs", "DSP48E1"),
    }


def summarize(record_path: Path) -> dict:
    record = json.loads(record_path.read_text(encoding="utf-8-sig"))
    report_dir = record_path.parent
    requested_stage = record["requested"].get("stage", "all")
    runs = {}
    for declaration in record["runs"]:
        name = declaration["name"]
        result = runs[name] = {"exit_code": declaration["exit_code"]}
        result["console"] = declaration["console"]
        if declaration.get("failure_kind"):
            result["failure_kind"] = declaration["failure_kind"]
        elif result["exit_code"] != 0:
            console = report_dir / result["console"]
            if console.is_file() and re.search(
                r"out of memory|unable to allocate \d+ bytes",
                console.read_text(encoding="utf-8", errors="replace"),
                re.IGNORECASE,
            ):
                result["failure_kind"] = "host_memory"
        synth = report_dir / f"{name}_utilization_synth.rpt"
        if synth.is_file():
            result["synthesis"] = utilization(synth)
        metadata = report_dir / f"{name}_route_metrics.tsv"
        if not metadata.is_file():
            if result["exit_code"] == 0:
                if requested_stage != "synth":
                    raise ValueError(f"{name}: missing route timing data after successful exit")
                memory_report = report_dir / f"{name}_ram_utilization_synth.rpt"
                if "synthesis" not in result or not memory_report.is_file() or not memory_report.stat().st_size:
                    raise ValueError(f"{name}: missing utilization reports after successful synthesis")
                result["ram_report"] = memory_report.name
            continue
        fields = dict(line.split("\t", 1) for line in metadata.read_text().splitlines())
        if fields["part"].lower() != "xc7s25csga225-1":
            raise ValueError(f"{name}: unexpected FPGA part {fields['part']}")
        if fields["vivado_version"] != "2026.2":
            raise ValueError(f"{name}: unexpected tool version {fields['vivado_version']}")
        for suffix in ("timing_route.rpt", "utilization_hier.rpt", "power.rpt"):
            if (report_dir / f"{name}_{suffix}").stat().st_size == 0:
                raise ValueError(f"{name}: empty {suffix}")
        result["implementation"] = {
            **utilization(report_dir / f"{name}_utilization_route.rpt"),
            "part": fields["part"],
            "wns_ns": float(fields["wns_ns"]),
            "whs_ns": float(fields["whs_ns"]),
            "latch_count": int(fields["latch_count"]),
            "clock_period_ns": {
                field.removeprefix("clock_period_ns:"): float(period)
                for field, period in fields.items() if field.startswith("clock_period_ns:")
            },
        }
        if name.startswith("board_"):
            bitstream = report_dir / f"{name}.bit"
            result["bitstream"] = bitstream.name if bitstream.is_file() else None
            if result["exit_code"] == 0 and not result["bitstream"]:
                raise ValueError(f"{name}: missing bitstream after successful exit")

    summary = {
        "target_part": record["target_part"],
        "report_dir": record["report_dir"],
        "requested": record["requested"],
        "rtl_sha256": record.get("rtl_sha256"),
        "vivado_launch_license_failure": record["vivado_launch_license_failure"],
        "runs": runs,
        "bram36_reduction_percent": compare_bram(runs),
    }
    if record.get("probe_sha256"):
        summary["probe_sha256"] = record["probe_sha256"]
    return summary


def compare_bram(runs: dict) -> dict:
    comparisons = {}
    for name, variant in runs.items():
        if not name.startswith("proposed_"):
            continue
        baseline = runs.get("baseline_" + name.removeprefix("proposed_"), {})
        for stage in ("synthesis", "implementation"):
            if stage not in baseline or stage not in variant:
                continue
            old = baseline[stage]["bram36_equivalent"]
            new = variant[stage]["bram36_equivalent"]
            if old:
                comparisons.setdefault(name, {})[stage] = 100 * (old - new) / old
    return comparisons


def combine_runs(reports: list[dict]) -> dict:
    if len(reports) == 1:
        return reports[0]
    first = reports[0]
    if not first["rtl_sha256"]:
        raise ValueError("Cannot combine Vivado runs without RTL hashes")
    runs = {}
    for report in reports:
        if report["target_part"] != first["target_part"] or report["rtl_sha256"] != first["rtl_sha256"]:
            raise ValueError(f"Incompatible target part or RTL in {report['report_dir']}")
        for name, run in report["runs"].items():
            if name in runs:
                raise ValueError(f"Multiple records for {name}; select one build per configuration")
            runs[name] = {**run, "report_dir": report["report_dir"]}
            if report.get("probe_sha256"):
                runs[name]["probe_sha256"] = report["probe_sha256"]
    return {
        "target_part": first["target_part"],
        "report_dirs": [report["report_dir"] for report in reports],
        "rtl_sha256": first["rtl_sha256"],
        "vivado_launch_license_failure": any(report["vivado_launch_license_failure"] for report in reports),
        "runs": runs,
        "bram36_reduction_percent": compare_bram(runs),
    }


def add_deployment_checks(report: dict, rtl_evidence: Path) -> None:
    """Join the default 64x64 deployment build to stall-free simulation controls."""
    candidate = report["runs"].get("board_64_p8", {})
    board = candidate.get("implementation")
    proposed = report["runs"].get("proposed_64_p8", {}).get("implementation")
    reduction = report["bram36_reduction_percent"].get("proposed_64_p8", {}).get("synthesis")
    checks = {
        "board_bitstream": candidate.get("exit_code") == 0 and bool(candidate.get("bitstream")),
        "bram_reduction_ge_50_percent": None if reduction is None else reduction >= 50,
    }
    report["default_64x64_p8_checks"] = checks
    if proposed:
        checks["proposed_resource_budget"] = (
            proposed["lut"] <= 10_220 and proposed["ff"] <= 29_200
            and proposed["bram36_equivalent"] <= 27 and proposed["dsp"] <= 80
        )
    if not board:
        return

    # Core performance uses the clock actually constrained and closed in the
    # board implementation. It cannot establish the maximum achievable clock.
    core_periods = [period for name, period in board["clock_period_ns"].items() if name != "CLK20M"]
    timing_closed = candidate["exit_code"] == 0 and board["wns_ns"] >= 0 and board["whs_ns"] >= 0
    checks["board_no_latches"] = board["latch_count"] == 0
    checks["board_timing_closed_ge_50_mhz"] = (
        timing_closed and len(core_periods) == 1 and 0 < core_periods[0] <= 20
    )
    if not checks["board_timing_closed_ge_50_mhz"] or not rtl_evidence.is_file():
        return

    rtl = json.loads(rtl_evidence.read_text(encoding="utf-8-sig"))
    if rtl.get("status") != "passed" or not report["rtl_sha256"] or rtl.get("rtl_sha256") != report["rtl_sha256"]:
        return
    for config in rtl["configurations"]:
        if (config["tag"] != "proposed_p8_64x64" or config["cases"] < 50
                or config["mismatches"]):
            continue
        controls = [row for row in config["cycles_per_frame"] if row["case_id"] < 3]
        if len(controls) != 3:
            raise ValueError("Expected three stall-free mode controls for the deployment build")
        cycles = max(row["compute_cycles"] for row in controls)
        switch_cycles = config["mode_switch_delta_cycles"]
        period = core_periods[0]
        latency_ms = cycles * period / 1_000_000
        report["default_64x64_p8_performance"] = {
            "rtl_evidence": str(rtl_evidence),
            "routed_core_mhz": 1000 / period,
            "compute_cycles_worst_control": cycles,
            "compute_latency_ms": latency_ms,
            "compute_frames_per_second": 1000 / latency_ms,
            "mode_switch_extra_cycles": switch_cycles,
            "mode_switch_extra_ns": switch_cycles * period,
        }
        checks["compute_latency_le_1_5_ms"] = latency_ms <= 1.5
        checks["switch_overhead_le_1_cycle_and_20_ns"] = switch_cycles <= 1 and switch_cycles * period <= 20
        break


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_record", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, default=Path("docs/evidence/vivado_summary.json"))
    parser.add_argument("--rtl-evidence", type=Path, default=Path("docs/evidence/rtl_vs_golden_diff.json"))
    args = parser.parse_args()
    report = combine_runs([summarize(record) for record in args.run_record])
    add_deployment_checks(report, args.rtl_evidence)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 1 if any(run["exit_code"] for run in report["runs"].values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
