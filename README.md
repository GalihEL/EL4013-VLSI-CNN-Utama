# ZERO7 V3F · Restorasi citra EL sel surya

EL4013 VLSI · LSI Design Contest 2027 · Class 2 Level 3

**[Unduh laporan HTML interaktif](https://raw.githubusercontent.com/GalihEL/EL4013-VLSI-CNN-Utama/main/Laporan.html)** atau unduh [ZIP proyek](https://github.com/GalihEL/EL4013-VLSI-CNN-Utama/archive/refs/heads/main.zip), ekstrak dan buka [Laporan.html](Laporan.html) di browser. Galeri publik memakai citra ELPV. Tabel pembanding, kegagalan per gambar, ekspor CSV, hasil deteksi, serta laporan Vivado tersedia offline.

## Pembaruan pengujian SPI eksternal · 24 Desember 2026

**[Panduan uji ulang Pico dan ZERO7](docs/UJI_SPI.md)** · [Laporan sintesis bawaan Vivado](fpga/reports/synth.rpt) · [Timing](fpga/reports/timing.rpt) · [Utilisasi](fpga/reports/util.rpt) · [XDC](fpga/spi.xdc)

V3F tetap menggunakan RTL dan bitstream 125 MHz yang sama. Perubahan ada di software Pico dan host. Pengukuran berikut menggunakan delapan vektor yang sama, satu sesi serial persisten per baris. Angka 992,72 ms di Laporan.html merupakan hasil PIO awal 22 Desember.

| Mode | Transaksi cocok | Rerata Pico | Rerata PC termasuk USB |
|---|---:|---:|---:|
| [PIO 1 MHz](docs/evidence/spi_final/pio1.json) | 8/8 | 986,28 ms | 1.415,78 ms |
| [PIO + DMA 1 MHz](docs/evidence/spi_final/dma1.json) | 8/8 | 316,59 ms | 801,33 ms |
| [PIO + DMA 2 MHz](docs/evidence/spi_final/dma2.json) | 24/24 | 178,08 ms | 662,97 ms |

Semua piksel dan CRC sesuai. Timer Pico mencakup pertukaran SPI, jeda dan pemeriksaan status. Timer PC mencakup kirim hingga terima melalui USB, di luar pembukaan sesi dan render. Frekuensi nominal berlaku saat burst. DMA memakai polling READY menggantikan jeda tetap 4 ms. Pengujian ini juga mencakup perbaikan transport USB. Pengaruh DMA secara terpisah belum diisolasi.

## Desain final

Satu sel EL berukuran 128 × 128 grayscale 8 bit masuk lewat SPI. Mode diam melakukan denoising. Mode bergerak menangani blur horizontal K5, K7 atau K9 dan noise. Host memasok profil. FIR simetris 15 tap memakai empat DSP. Statistik antarbaris memilih bank bobot untuk satu CNN residual INT8 tiga lapis 3 × 3 dengan 72 DSP. V3F menyaring SCLK dan CS memakai lima sampel berurutan.

| Pengukuran | Hasil |
|---|---|
| Target dan top | xc7s25csga225-1 · el_spi_top |
| Clock | 20 MHz → 125 MHz |
| LUT · FF · BRAM36 · DSP | 3.716 · 3.173 · 20 · 76 |
| WNS setup · WHS hold | +0,515 ns · +0,054 ns |
| SPI eksternal dengan PIO | 32/32 transaksi, 8 vektor unik, 0 dari 524.288 piksel berbeda |
| Durasi rata-rata transaksi Pico | 992,72 ms, tanpa USB dan deteksi di PC |

Hasil berasal dari dua sesi dengan konfigurasi terpilih setelah percobaan SPI standar gagal. Frekuensi burst nominal 1 MHz belum diukur dengan osiloskop. Ada satu peringatan DPIP-1 pada input DSP FIR. Dalam evaluasi software, PSNR turun terhadap input pada 472 dari 6.340 pasangan. Deteksi retak masih eksploratif. Degradasi dihasilkan secara sintetis. Angka daya dan sweep V3 pada laporan adalah data pembanding.

## Verifikasi tanpa board

Dari direktori utama, gunakan Python 3.11 atau lebih baru.

~~~sh
python -m pip install numpy
python -B verify.py
~~~

Skrip menghitung ulang [referensi integer](sw/reference.py), memeriksa [log RTL](hw_rtl/sim), membandingkan setiap byte hasil [dua sesi Pico](docs/evidence) dan memeriksa laporan timing, routing serta SHA-256 bitstream. Status external_spi_tested dalam installed_v3f.json dicatat saat boot, sebelum kedua sesi.

## Simulasi dan implementasi

- Untuk simulasi ulang gunakan Bash, Verilator 5.032, make dan kompiler C++. Jalankan **bash sim.sh**. Testbench menyisipkan gangguan pendek pada SCLK dan CS. Hasil baru disimpan di build/.
- Untuk implementasi ulang gunakan terminal Vivado 2026.2 di Windows dengan dukungan Spartan-7. Jalankan **vivado -mode batch -source fpga/build.tcl** dari root. Hasil baru ditulis ke build/. Laporan [sintesis](fpga/reports/synth.rpt), [utilisasi](fpga/reports/util.rpt), [timing](fpga/reports/timing.rpt) dan [bitstream teruji](fpga/v3f_spi_125.bit) disimpan terpisah.
- RTL ada di [hw_rtl/rtl](hw_rtl/rtl). Bobot final, koefisien dan vektor tersedia di weights/, gold/ dan vectors/. Arsip ini mencakup inferensi dan verifikasi. Eksperimen pelatihan terdahulu tidak disertakan.

## Pico H dan ZERO7

Untuk pengujian eksternal, pastikan ZERO7 sudah menjalankan bitstream V3F. Konfigurasi SRAM hilang saat daya dilepas. Jika harus menukar kabel, gunakan board dengan boot mandiri yang sudah diverifikasi. Matikan kedua perangkat sebelum mengubah kabel. Pasang ground bersama dan gunakan daya terpisah. Jangan menghubungkan pin daya antarboard. Konfirmasi orientasi header memakai [dokumen ZERO7 dan XDC resmi](https://www.lsi-contest.com/shiyou_1e.html) serta [pinout Pico H](https://datasheets.raspberrypi.com/pico/pico-datasheet.pdf).

| Sinyal | Pico H | Pin fisik Pico | J6 ZERO7 |
|---|---|---:|---:|
| GND | GND | 23 | 25 |
| SCLK | GP18 | 24 | 23 |
| MOSI | GP19 | 25 | 19 |
| MISO | GP16 | 21 | 21 |
| CS | GP17 | 22 | 24 |
| READY | GP20 | 26 | 15 |

Untuk pengujian terbaru ikuti [panduan DMA](docs/UJI_SPI.md). Perintah di bawah mereproduksi baseline lama. Gunakan Pico RP2040 125 MHz dengan MicroPython, GP20 sebagai input dan tanpa program startup yang menggerakkan pin READY. Ganti COM6 sesuai perangkat. Jalankan satu ulangan dahulu. Tiga ulangan berikutnya bersifat opsional.

~~~sh
python -m pip install mpremote pyserial
python -m mpremote connect list
python -B sw/pio_bench.py --port COM6 --repeats 1
python -B sw/pio_bench.py --port COM6 --repeats 3
~~~

Skrip PIO dijalankan sementara melalui mpremote. Folder docs/evidence/pio_* menampung log dan keluaran baru. Berkas outN_J berisi 16.384 byte urutan per baris. Vektor 0–3 dan 4–7 masing-masing mewakili satu sel dalam urutan diam, K7, K5 dan K9.

## Atribusi

RTL dan software dikembangkan tim EL4013 dengan dukungan AI untuk kode, analisis dan dokumentasi. Vektor uji dan galeri berasal dari [ELPV oleh Buerhop-Lutz, Deitsch dkk.](https://github.com/zae-bayern/elpv-dataset). Citra diubah ukurannya, diberi gangguan dan direstorasi. Turunan tersebut mengikuti [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Data pembanding berasal dari [MSPS](https://zenodo.org/records/21549573), [E-SCDD](https://huggingface.co/datasets/snt-ubix/escdd) dan [PVEL-AD Expanding](https://huggingface.co/datasets/MisakaMikoto128/PVELAD2021_Expanding).
