# Droid Mission Brief — BRAM-Aware Reconfigurable Dual-Mode CNN Accelerator (`xc7s25csga225-1`)

## Outcome Beyond the Task

When this mission ends, this repository (`C:\Users\rbmoh\Kuliah\Semester 7\VLSI\UAS`) must pass faculty defense on **Dec 18, 2026**, satisfy all five EL4013 Tubes deliverables by **Jan 3, 2027 (23:59 WIB)**, and meet the **30th LSI Design Contest 2027 — Class 2 (ZERO7, Level 3)** technical bar (submission **Jan 31, 2027**).

What must be true at completion:
1. A single synthesized RTL accelerator targeting **AMD Spartan-7 `xc7s25csga225-1`** runs a complete 3-layer INT8 image-restoration CNN (`Conv1 3×3 1→8 + ReLU`, `Conv2 3×3 8→8 + ReLU`, `Conv3 3×3 8→1`, same-padded `64×64` grayscale, scalable to `128×128`) in **both** Denoising (`mode_sel=0`) and Deblurring (`mode_sel=1`) modes via runtime weight/mode switching (`≤ 1` clock cycle overhead, `0` bitstream reloads).
2. Every architectural claim—BRAM reduction via tiled/line-buffered dataflow versus a full-feature-map baseline, compute latency versus end-to-end host I/O overhead, and FP32-versus-INT8 restoration fidelity—is backed by reproducible, machine-generated evidence (PyTorch metrics, Icarus Verilog bit-exact logs, and Vivado 2026.2 post-synthesis/post-implementation `.rpt` files on `xc7s25csga225-1`) with `0` fabricated or hand-estimated hardware numbers.
3. All five EL4013 Tubes deliverables match the exact same measured evidence (`0` cross-document numeric drift): (a) source ZIP (`sw/`, `hw_rtl/`, `fpga/`, `docs/`, `README.md`) with `0` build caches/raw datasets that passes end-to-end execution from an empty extraction directory (exit code `0`), (b) IEEE conference paper in English (`6–10 pages`, containing `Acknowledgement: AI Statement`), (c) tutorial report whose commands reproduce from an empty directory with exit code `0`, (d) UAS slide deck (`10–12 slides`, `.pptx` + `.pdf`) plus a Q&A defense sheet citing exact measured metrics, and (e) `≤ 10`-minute demo script and capture assets.

You own mission decomposition, milestone sequencing, and worker allocation across isolated worktrees. Do not expect a fixed task list from me—decide the architecture, split the work across workers, and hold every milestone to external tool verification.

---

## Primary Raw Material & Known Baseline Defects

Workers must start from the raw files already in this repository—never from second-hand summaries:
- **Official Contest & Board Specs**: `docs/specs/LSI_Contest_2027_Spec.html`, `docs/specs/ZERO7_Setup_Manual_EN.pdf`, `docs/specs/ZERO7_FPGA_Connection_Table.pdf`, `fpga/constraints/Zero7.xdc` (20 MHz `CLK20M` + 40-pin Raspberry Pi GPIO pinout), `fpga/zero7_sample/pi_button_receiver.v`, `fpga/zero7_sample/raspi-zer07_button.py`.
- **Course & Project Specs**: `docs/specs/Timeline_Dosen.jpeg`, `docs/specs/Panduan_Final_Project_VLSI.pdf`, `docs/specs/Mini_Proposal_BRAM_Aware_CNN_LSI2027.pdf`, `docs/specs/timeline_presentasi_uas_lsi_kontest.pdf`, `docs/chat/chat.txt`.
- **Existing Legacy Codebase & Colab Training Setup**: `sw/train_colab_dual_mode.ipynb` (Google Colab T4 QAT training & INT8 exporter), `sw/import_colab_bundle.py`, `sw/golden_model.py`, `sw/pynq_demo/test_cnn.ipynb`, `sw/test_vectors/`, `hw_rtl/rtl/*.v`, `hw_rtl/tb/*.v`, `fpga/pynq_reference/Panduan_Vivado_PYNQ_Z1_Tugas9.md`.

Direct inspection of the legacy codebase already exposed five concrete defects that this mission must eliminate and lock down as permanent regression tests:
1. `sw/golden_model.py` uses random weights (`rng.integers`) instead of trained denoising/deblurring models.
2. `hw_rtl/rtl/cnn_top.v` runs only 1 channel of Conv1 on an `8×8` input with valid convolution (`6×6` output); Conv2 (`8→8`), Conv3 (`8→1`), same-padding border handling, and multi-layer tiling do not exist yet, and `weight_rom_dual.v` stores only 72 Conv1 weights per mode.
3. `sw/pynq_demo/test_cnn.ipynb` exhibited `0/36` nonzero outputs (`100%` dead ReLU) on unnormalized input images until manual contrast rescaling.
4. `sw/pynq_demo/test_cnn.ipynb` measured `9.618 ms` FPGA runtime vs `4.297 ms` ARM software (`0.4467×` speedup) because of per-pixel AXI GPIO MMIO overhead.
5. No Vivado synthesis or timing report exists for `xc7s25csga225-1`, and no controlled Baseline-versus-Proposed BRAM ablation has been synthesized.

---

## Required Engineering Depth, Methods & Real Tools

Require workers to execute real tools on this machine—never substitute prose descriptions for tool output:

- **PyTorch Training & Hardware-Aligned Quantization (`python` 3.13.4 with `torch 2.10.0+cpu`, `torchvision 0.25.0+cpu`, `numpy 2.3.5`, `matplotlib 3.11.1`)**:
  - Train both Mode 0 (Gaussian denoising, `σ = 25` on grayscale natural image crops) and Mode 1 (deblurring on motion/Gaussian-blurred natural image pairs) using an identical 3-layer topology (`1→8→8→1`, `3×3` kernels) with hardware-aligned quantization-aware training (QAT) (`INT8` weights/activations, `INT32` accumulators & biases, round-half-up `(acc + 64) >>> 7`, plus residual skip `+ x` on Conv3 if exported in `sw/trained_64x64/quant_params.json` — keep software and RTL contracts 100% locked to `quant_params.json`). If `sw/trained_64x64/` already contains Colab-trained weights and `heldout_test_set.npz`, verify and build directly on them rather than retraining blindly on CPU.
  - Evaluate strictly on a held-out test split (≥ 20 unseen `64×64` images per mode, plus `128×128` stress images) computing paired PSNR and SSIM for degraded input, FP32 model, and bit-exact integer golden model.
- **Bit-Exact Golden Reference (`sw/`)**:
  - Replicate exact RTL integer arithmetic, border zero-padding, shift/rounding, clamping, and tiling boundaries across all 3 layers; export deterministic `.mem`/`.hex` weights and expected layer-by-layer feature maps plus SHA-256 checksums.
- **Synthesizable Verilog RTL & Icarus Verilog (`C:\Users\rbmoh\Kuliah\Semester 7\VLSI\iverilog\bin\iverilog.exe`, `vvp.exe`, `scripts/run_sim.ps1`)**:
  - All files under `hw_rtl/rtl/` must be strictly synthesizable (`iverilog -g2012 -Wall` with `0` errors and `0` unintended latch/width warnings; no `#` delays, `$display`, or `real` math inside RTL).
  - Implement a controlled **Baseline** (full intermediate feature-map buffering) and **Proposed** (BRAM-aware line-buffered / tiled shared compute engine with runtime `mode_sel` switching) under identical layer dimensions, precision, and clock constraints, plus a PE-parallelism sweep (e.g., `1`, `4`, `8` PEs) against the 80 DSP48E1 budget.
  - Design and account for the host-FPGA transfer interface separately from core compute latency (referencing `fpga/constraints/Zero7.xdc` GPIO pins for ZERO7 and documenting compute time vs I/O time honestly so the legacy `0.4467×` GPIO trap is solved or quantified).
- **Adversarial Verification (Hardware & Numerical Red-Teaming)**:
  - Build an automated adversarial testbench and Python fuzzer targeting boundary and failure modes: saturation frames (`-128`/`+127` checkerboards, all-`-128`, all-`+127`), single-pixel corner/edge impulses across all `4` padded borders, randomized `pix_valid_in` stalls (`1–5` idle cycles between beats), mid-frame synchronous/asynchronous reset followed by immediate restart, back-to-back `mode_sel` switches (`0→1→0`) without reset, and raw unnormalized natural images verifying `> 10%` nonzero hidden activations.
- **AMD Vivado 2026.2 Batch Synthesis & Implementation (`C:\AMDDesignTools\2026.2\Vivado\bin\vivado.bat -mode batch -source ...`)**:
  - **Target Device**: Strictly **`xc7s25csga225-1`** (`14,600` LUT, `29,200` FF, `45` BRAM36 = `202.5 KB`, `80` DSP48E1).
  - Run `synth_design`, `opt_design`, `place_design`, `route_design`, `report_utilization -hierarchical`, `report_timing_summary`, `report_power`, and `write_bitstream` (for the board wrapper using `fpga/constraints/Zero7.xdc`), saving all raw `.rpt` outputs under `fpga/reports/`.
  - If Vivado 2026.2 finishes installing mid-mission, run Vivado batch synthesis/implementation immediately; if Vivado is still unavailable when a worker reaches synthesis, stop and leave Gate 3 open rather than estimating or fabricating numbers.
- **Cross-Checked IEEE Paper & Deliverables (`docs/`)**:
  - Every metric in the IEEE paper (`docs/paper/`, `6–10 pages`, sections: Title, Abstract, Introduction, Related Works, Proposed Architecture, Experimental Results, Conclusion, `Acknowledgement: AI Statement`) and UAS slides (`docs/slides/`, `10–12 slides`) must be programmatically pulled or cross-verified against `docs/evidence/` and `fpga/reports/`.
  - Respect academic integrity: cite any adapted external reference in both paper and `README.md`, and comply with `docs/specs/Panduan_Penggunaan_AI_dalam_Penulisan_Paper_IEEE.pdf` once present.

---

## Reachable Quantitative Targets (Keep Iterating, Do Not Settle)

Every target below is physically reachable on Spartan-7 `xc7s25csga225-1` (a `64×64` 3-layer `1→8→8→1` CNN requires `~2.95M` MACs; with 8 parallel 3×3 PEs = 72 DSP48E1 at 50–80 MHz, compute completes in `< 1.0 ms`, and tiled/line-buffered storage fits well under half of the 45 BRAM36 blocks). Do not settle for the first compiling pass—iterate until every number clears:

1. **Bit-Exact Numerical Equivalence**: `0` pixel mismatches out of `4,096` output pixels (`100.0%` exact match) per mode at `64×64` across all 3 layers (Conv1, Conv2, Conv3) between RTL and Python golden model, plus `0` failures across `≥ 50` adversarial fuzz/corner-case frames and `0` regressions on all 5 legacy defect classes.
2. **BRAM-Aware Memory Reduction**: Proposed tiled/line-buffered architecture achieves **`≥ 50%` BRAM36 reduction** compared to the full-feature-map Baseline synthesized on the exact same `64×64` (and evaluated at `128×128`) workload, while total utilization stays strictly within **`≤ 27 / 45` BRAM36 (`≤ 60%`)**, **`≤ 10,220` LUT (`≤ 70%`)**, and **`≤ 80` DSP48E1 (`≤ 100%`)**.
3. **Compute Throughput & Switching**: Pure FPGA compute latency **`≤ 1.5 ms`** per `64×64` 3-layer frame (`≥ 660 FPS` compute throughput — **`> 10×` faster** per-frame than the legacy `9.618 ms` single-layer `8×8` prototype and `> 400×` faster per-pixel-layer), closing post-route timing at **`Fmax ≥ 50 MHz`** with **`WNS ≥ 0.000 ns`**, `0` inferred latches, and **`≤ 20 ns` (`1` clock cycle)** runtime `mode_sel` switch overhead without bitstream reload.
4. **Real Trained Restoration Quality**: On held-out grayscale test images (`≥ 20` unseen images), bit-exact INT8 hardware output achieves **`≥ +2.5 dB` PSNR gain** on Gaussian denoising (`σ = 25`) and **`≥ +1.0 dB` PSNR gain** on deblurring over degraded inputs, with **`≤ 0.5 dB` PSNR degradation** relative to FP32 and **`> 10%` nonzero hidden activations** on raw unnormalized images (eliminating the `0/36` dead-ReLU failure).
5. **Zero-Drift Documentation & Clean-Room Packaging**: `0` numerical discrepancies between paper/slide tables and raw `fpga/reports/*.rpt` / `docs/evidence/*.json`; clean unzip of the final Tubes ZIP into an empty directory passes full simulation + verification with exit code `0`.

---

## Mandatory External Verifier Gates (No Self-Review, No Unverified Closure)

The Verifier must never approve a milestone by reading code or asking a model if it looks correct. A milestone is **incomplete** until its external check runs, meets every numeric pass threshold, and writes raw evidence to disk:

- **Gate 1 — Model, QAT & Golden Export**:
  - *External check*: Run the standalone evaluation & export script on held-out test images (fresh execution, not cached notebook outputs).
  - *Saved evidence*: `docs/evidence/model_metrics.json`, `docs/evidence/golden_checksums.json`, `docs/evidence/restoration_samples.png`.
  - *Pass criteria*: `ΔPSNR_denoise ≥ +2.5 dB`, `ΔPSNR_deblur ≥ +1.0 dB`, `|PSNR_fp32 - PSNR_int8| ≤ 0.5 dB`, unnormalized activation density `> 10%`, exit code `0`.
- **Gate 2 — Full 3-Layer RTL, Bit-Exactness & Red-Team Fuzz Suite**:
  - *External check*: Execute `.\scripts\run_sim.ps1` across unit, full 3-layer dual-mode (`64×64`), and adversarial fuzz testbenches (`iverilog -g2012 -Wall` + `vvp` + Python diff checker).
  - *Saved evidence*: `docs/evidence/sim_regression.log`, `docs/evidence/rtl_vs_golden_diff.json`, `hw_rtl/sim/*.vcd`.
  - *Pass criteria*: Exit code `0`, `0` compile errors, `0` unintended latch/width warnings, `0 / 4,096` mismatches per mode, `0` failures across `≥ 50` adversarial frames (including mid-frame reset, random stalls, corner impulses, and back-to-back `mode_sel` toggle without reset), exact `cycles_per_frame` logged.
- **Gate 3 — Vivado `xc7s25csga225-1` Controlled Ablation & Timing Closure**:
  - *External check*: Execute Vivado batch Tcl for Baseline, Proposed, and PE-sweep variants (`synth_design` through `route_design` + `write_bitstream` on board top).
  - *Saved evidence*: Raw Vivado reports under `fpga/reports/` (`*_utilization_hier.rpt`, `*_timing_route.rpt`, `*_power.rpt`) and parsed summary `docs/evidence/vivado_summary.json`.
  - *Pass criteria*: Target part confirmed `xc7s25csga225-1`, `WNS ≥ 0.000 ns`, `0` inferred latches, BRAM36 reduction `≥ 50%` vs Baseline, Proposed BRAM36 `≤ 27/45`, LUT `≤ 10,220`, DSP `≤ 80`, computed `cycles_per_frame / Fmax ≤ 1.5 ms`.
- **Gate 4 — Paper, Slides, Tutorial & Clean-Room ZIP Audit**:
  - *External check*: (1) Automated script verifying every number in `docs/paper/` and `docs/slides/` against `docs/evidence/*.json` and `fpga/reports/*.rpt`; (2) IEEE PDF page count check (`6–10 pages`) + presence of `Acknowledgement: AI Statement`; (3) Clean-room test extracting the submission ZIP into a fresh empty folder and running `README.md` commands end-to-end.
  - *Saved evidence*: `docs/evidence/deliverables_audit.log` and `docs/evidence/cleanroom_repro.log`.
  - *Pass criteria*: `0` numeric mismatches between reports and manuscripts, IEEE paper strictly `6–10 pages`, ZIP excludes `.exe`/`archive/`/build caches/raw datasets, clean-room test exits `0`.

---

## Hard Boundaries

- Never modify or delete files inside `archive/` or touch running installer binaries (`*.exe`).
- Never fabricate Vivado utilization, timing, power, or board-demo numbers; if hardware/tool access is missing, record the exact blocker and keep the corresponding gate open.
- Never silently downgrade a failing test, loosen tolerances, or drop layers/resolutions to force a green check; if a physical resource or accuracy limit genuinely blocks a target, present the measured trade-off data and ask before changing scope.
