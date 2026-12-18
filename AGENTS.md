# AGENTS.md — EL4013 VLSI Final Project / LSI Design Contest 2027

Repository contract for Factory Droid (Orchestrator, Workers, Verifier) operating inside `C:\Users\rbmoh\Kuliah\Semester 7\VLSI\UAS`.

## 1. Primary Source Material (Read These Raw Files, Never Summaries)
- Contest & board specs:
  - `docs/specs/LSI_Contest_2027_Spec.html` (official 30th LSI Design Contest specification)
  - `docs/specs/ZERO7_Setup_Manual_EN.pdf` & `docs/specs/ZERO7_FPGA_Connection_Table.pdf`
  - `fpga/constraints/Zero7.xdc` (official pinout & 20 MHz `CLK20M` clock for ZERO7)
  - `fpga/zero7_sample/pi_button_receiver.v` & `raspi-zer07_button.py`
- Course deadlines & team scope:
  - `docs/specs/Timeline_Dosen.jpeg` (lecturer slide: UAS Dec 15/18, Tubes Jan 3, DNA Jan 8, IEEE paper 6–10 pages + Acknowledgement: AI statement, Contest Jan 31)
  - `docs/specs/Panduan_Final_Project_VLSI.pdf` (Teams announcements: UAS moved to Fri Dec 18 2026 08:00–11:00 WIB; 5 Tubes components due Sun Jan 3 2027 23:59 WIB)
  - `docs/specs/Mini_Proposal_BRAM_Aware_CNN_LSI2027.pdf` (Class 2 Level 3 topic specification)
  - `docs/specs/timeline_presentasi_uas_lsi_kontest.pdf`
  - `docs/chat/chat.txt` (raw team chat log)
- Existing legacy baseline (imported from `archive/tugas9.zip`) & Colab QAT setup:
  - `sw/train_colab_dual_mode.ipynb` (ready-to-run Google Colab QAT training & INT8 exporter), `sw/import_colab_bundle.py`
  - `sw/golden_model.py`, `sw/pynq_demo/test_cnn.ipynb`, `sw/test_vectors/`
  - `hw_rtl/rtl/*.v`, `hw_rtl/tb/*.v`
  - `fpga/pynq_reference/Panduan_Vivado_PYNQ_Z1_Tugas9.md`

## 2. Hard Constraints & Target Device
- Mandatory synthesis target part: **`xc7s25csga225-1`** (AMD Spartan-7 on ZERO7).
  - Hard resource ceiling (DS180): 14,600 LUT (3,650 slices), 29,200 FF, **45 × 36 Kb BRAM (202.5 KB)**, **80 DSP48E1 slices**.
- Mandatory deliverables for Tubes (Jan 3, 2027) & Contest (Jan 31, 2027):
  1. Final UAS Presentation (`docs/slides/`, `.pptx` + `.pdf`)
  2. Reproducible Tutorial Report (`docs/tutorial/`)
  3. Demo Tutorial Video (direct video file, ≤ 10 min)
  4. IEEE Conference Paper in English (`docs/paper/`, **6–10 pages**, mandatory sections: Title, Abstract, Introduction, Related Works, Proposed Architecture, Experimental Results, Conclusion, **Acknowledgement: AI Statement**)
  5. Clean Source Code ZIP (`sw/`, `hw_rtl/`, `fpga/`, `docs/`, `README.md` — reproducible from clean unzip without raw datasets or Vivado build caches)
- Academic integrity: if third-party RTL/code is adapted, cite it in both the IEEE paper and `README.md`. Follow the course's `Panduan_Penggunaan_AI_dalam_Penulisan_Paper_IEEE.pdf` once placed in `docs/specs/`.

## 3. Verified Local Toolchain (Windows)
- Python 3.13.4: `python` (`torch 2.10.0+cpu`, `torchvision 0.25.0+cpu`, `numpy 2.3.5`, `matplotlib 3.11.1`, `pymupdf`)
- Icarus Verilog: `C:\Users\rbmoh\Kuliah\Semester 7\VLSI\iverilog\bin\iverilog.exe`
- VVP: `C:\Users\rbmoh\Kuliah\Semester 7\VLSI\iverilog\bin\vvp.exe`
- GTKWave: `C:\Users\rbmoh\Kuliah\Semester 7\VLSI\iverilog\gtkwave\bin\gtkwave.exe`
- Vivado 2026.2 (installing under `C:\AMDDesignTools\`): check `C:\AMDDesignTools\2026.2\Vivado\bin\vivado.bat` or `PATH`.
- Simulation helper: `.\scripts\run_sim.ps1 -TopTb <tb_module>`
- Synthesis helper: `<vivado.bat> -mode batch -source fpga/synth_xc7s25.tcl -tclargs <top_module>`

## 4. Engineering & Verification Discipline
- All RTL under `hw_rtl/rtl/` must be strictly synthesizable Verilog-2001/SystemVerilog (no `#` delays, no `$display`, no `real` arithmetic; simulation-only logic belongs strictly in `hw_rtl/tb/`).
- No milestone passes on inspection alone: every milestone requires machine-generated evidence saved under `fpga/reports/`, `hw_rtl/sim/`, or `docs/evidence/` (bit-exact RTL-vs-Python logs, Vivado utilization/timing `.rpt`, PSNR/SSIM benchmark JSON/CSV).
- Keep `archive/` read-only; never commit `.exe`, `.vcd`, `.vvp`, raw datasets, or Vivado `.Xil`/cache directories.
