# EL4013 CNN FPGA - proyek Utama

Repo ini mengumpulkan artefak proyek CNN dua mode Utama dan hasil board yang relevan.

## Isi

- `el4013-source-and-evidence.zip` — sumber proyek dan bukti verifikasi yang dikemas dari workspace.
- `board-pynq/Utama_PYNQ_Z1_50MHz.zip` — overlay PYNQ-Z1 Utama 50 MHz, notebook demo, data fixture, dan petunjuk.
- `board-pynq/Utama_flowers60_60_frames.zip` — rekaman hasil uji fisik PYNQ-Z1 untuk 60 frame, termasuk capture, tabel, dan laporan transfer.
- `board-pynq/reports/` — catatan build, timing, penggunaan resource, dan DRC untuk overlay PYNQ-Z1.
- `board-zero7/` — bitstream dan laporan post-route ZERO7 XC7S25 50 MHz. Ini bukti implementasi Vivado, bukan pengujian fisik di board ZERO7.
- `UAS_Utama.pdf` dan `UAS_Utama.pptx` — slide presentasi Utama.

## Catatan pengujian

Hasil 60 frame direkam pada PYNQ-Z1. Paket ZERO7 berisi bitstream dan laporan hasil implementasi Vivado. Keduanya memakai chip dan jalur board yang berbeda.

## Penggunaan

Ekstrak `board-pynq/Utama_PYNQ_Z1_50MHz.zip` pada PYNQ-Z1, lalu ikuti `MULAI.txt` dan notebook di dalam paket. Bitstream ZERO7 hanya ditujukan untuk board ZERO7 yang cocok.
