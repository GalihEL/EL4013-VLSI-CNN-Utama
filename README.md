# ZERO7 V3F · Restorasi citra EL sel surya

**Konfigurasi final untuk demonstrasi adalah ZERO7 125 MHz dengan Pico H melalui SPI 2 MHz, dikendalikan PIO + DMA.** Laptop mengirim satu citra 128 × 128. FPGA melakukan denoising atau deblurring bersama denoising. Laptop memeriksa hasil dan menampilkan perbandingannya.

## Cara menjalankan

1. [Unduh ZIP proyek](https://github.com/GalihEL/EL4013-VLSI-CNN-Utama/archive/refs/heads/main.zip) dan ekstrak. Board tim sudah berisi V3F. Jika perlu memasang kabel, ikuti [tabel pin dan persiapan](docs/UJI_SPI.md) saat kedua perangkat mati.
2. Nyalakan ZERO7. Hubungkan Pico H ke laptop dengan USB data. Tutup Thonny dan aplikasi serial lainnya.
3. Klik dua kali **START_DEMO.cmd**. Biarkan terminal terbuka. Jika perlu buka http://127.0.0.1:8765 secara manual. Gunakan Windows dengan Python 3.11–3.13. Instalasi awal memerlukan internet.
4. Pilih **ZERO7 live · SPI 2 MHz**. Tekan **Process image** untuk satu sampel atau **Run all five** untuk lima sampel. Pastikan muncul **CRC OK** dan **0 / 16,384 mismatches**. Mode Software only hanya menghitung di laptop.
5. Tutup server dengan Ctrl+C di terminal sebelum menjalankan pengujian lain. Simpan hasil di demo/runs.

## Bahan tim

- **[Laporan.html](Laporan.html)** — buka dari hasil ekstraksi di browser. Berisi judul, teori dari dasar, arsitektur, peta seluruh file, hasil board, galeri dan evaluasi 6.340 kasus. Halaman ini dapat dibaca offline tanpa menjalankan server.
- **[Panduan uji ulang](docs/UJI_SPI.md)** — langkah koneksi, pengukuran, troubleshooting dan instruksi sesi berikutnya.
- **[Sintesis](fpga/reports/synth.rpt)** · [Utilisasi](fpga/reports/util.rpt) · [Timing](fpga/reports/timing.rpt) · [Constraints](fpga/spi.xdc) · [Bitstream](fpga/v3f_spi_125.bit). Identitas host pada laporan publik disamarkan.
- **[Pengukuran SPI](docs/evidence/spi_final/dma2.json)** dan [waktu browser](docs/evidence/spi_final/browser.json). Uji langsung 24/24 transaksi cocok. Rerata 178,08 ms di Pico dan 662,97 ms termasuk USB. Waktu layar diukur terpisah. Hasil ini untuk gambar tunggal.

## Reproduksi teknis

Jalankan dari root proyek. Verifikasi offline memakai NumPy. Simulasi memerlukan Bash, Verilator 5.032, make dan C++. Implementasi memakai terminal Vivado 2026.2 dengan dukungan Spartan-7 xc7s25csga225-1. Hasil build baru masuk ke build/. Tidak diperlukan untuk demo board tim.

~~~sh
python -m pip install numpy
python -B verify.py
bash sim.sh
vivado -mode batch -source fpga/build.tcl
~~~

## Atribusi

Tim RAJIN VLSI · EL4013 · LSI Design Contest 2027, Class 2 Level 3. AI membantu kode, evaluasi dan dokumentasi. Sumber citra [ELPV oleh Buerhop-Lutz, Deitsch dkk.](https://github.com/zae-bayern/elpv-dataset). Citra diperkecil, diberi gangguan sintetis dan direstorasi. Turunan berlisensi [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Data pembanding dan batas pengujian terdapat dalam laporan.
