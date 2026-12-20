# Uji fisik ZERO7 dengan JTAG-HS3 dan Pico H

**Tujuan pertama adalah melihat D5 berkedip tanpa Pico.** Gunakan bitstream [zero7_test_100MHz.bit](fpga/reports/zero7_test_100MHz.bit). Dua citra sintetis, dua hasil acuan dan bobot FULL ada di dalam bitstream. Ini uji mandiri terpisah dari bitstream SPI 125 MHz yang menunggu kiriman data.

## A. Cek USB

Colok JTAG-HS3 ke port USB Windows dengan kabel data. Pada tahap ini tidak perlu menyalakan ZERO7. Windows mestinya mendeteksi perangkat USB HS3. Periksa Device Manager jika adaptor tidak muncul. Kabel USB ke jack DC hanya untuk daya. FPGA baru dapat dipindai lewat JTAG setelah Vref, GND, jalur data dan daya target tersedia. [Manual resmi Digilent HS3, halaman 1â€“2](https://digilent.com/reference/_media/jtag_hs3/jtag-hs3_rm.pdf).

## B. Jalankan uji LED

1. Lepas daya dan USB sebelum memasang jumper. Gunakan [foto panduan ZERO7 halaman 42](https://www.lsi-contest.com/Initialize_20260618_EN.pdf#page=42) dan tanda pin 1 pada konektor HS3. Cocokkan **nama sinyal**, bukan warna kabel. Jika label header berbeda, hentikan dan periksa pinout revisi board tersebut.
2. Pasang enam sambungan di bawah. Angka di kolom tengah adalah nomor pada konektor standar 14 pin HS3. Jangan menghitung sisi kabel terbalik. Cek Figure 3 dan 4 di manual Digilent. Vref adalah referensi tegangan dari target. Jangan menghubungkan pin Vref ke USB 5 V.
3. Gunakan satu sumber daya ZERO7 yang cocok dengan board. Foto referensi panitia menandai jack DC 5V. Untuk memakai jack, cocokkan tegangan, polaritas tengah, ukuran dan kebutuhan arus dengan spesifikasi unit dan keluaran kabel yang digunakan. Bentuk konektor USB ke jack tidak membuktikan tegangan atau polaritasnya. Jika belum pasti, gunakan sumber yang telah diverifikasi oleh lab. Jangan gabungkan daya jack dengan catu melalui header. Jangan pasang atau pindahkan jumper saat kedua perangkat bertegangan.
4. Nyalakan ZERO7 dengan daya yang sudah diverifikasi, lalu sambungkan USB HS3. Di Vivado pilih **Open Hardware Manager â†’ Open Target â†’ Open New Target â†’ Local server**. Pilih HS3 dan atur clock JTAG **3.000.000 Hz** sesuai [panduan halaman 46](https://www.lsi-contest.com/Initialize_20260618_EN.pdf#page=46). Cari xc7s25, biasanya bernama xc7s25_0. Jika tidak muncul, jangan lanjut memprogram.
5. Klik kanan perangkat â†’ **Program Device** â†’ pilih `fpga/reports/zero7_test_100MHz.bit`. Kolom probes kosong karena desain ini tidak memakai ILA. Program Device mengubah konfigurasi SRAM yang sedang aktif. Tidak perlu menulis flash. Amati D5 dan D6 selama 10 detik.

| ZERO7 | Digilent HS3 | Fungsi |
|---|---:|---|
| Vref | 2 | Referensi logika target |
| GND | 1 | Ground bersama |
| TMS | 4 | Pemilihan keadaan JTAG |
| TCK | 6 | Clock JTAG |
| TDO | 8 | Data keluar target |
| TDI | 10 | Data masuk target |

Gunakan enam jumper yang cocok dengan kedua konektor. Tidak perlu menyilangkan TDO dan TDI. Posisi fisik pin harus mengikuti label board. Pada foto manual ZERO7 urutan yang ditandai adalah Vref, GND, TCK, TDO, TDI, TMS, khusus jika dilihat dari arah yang sama dengan foto.

### Membaca hasil

| Pengamatan | Arti |
|---|---|
| D5 berkedip lambat, D6 tidak berkedip | Kedua mode dan semua 32.768 piksel cocok. Siklus kedip D5 sekitar 0,67 detik. |
| D6 berkedip cepat, D5 tidak berkedip | Gagal. Periode D6 sekitar 0,17 detik. Simpan rekaman untuk diagnosis. |
| Tidak ada kedipan | Belum ada bukti lulus. Periksa bitstream, daya, JTAG, clock dan penamaan LED. LED power tidak menunjukkan hasil CNN. |

[Daftar koneksi ZERO7](https://www.lsi-contest.com/ZERO7FPGA_Connection-table_261109_001.pdf) memetakan R3 ke D5 dan R2 ke D6. Gunakan kedipan, bukan level nyala statis. Uji diulang otomatis. Kegagalan ditahan hingga reset atau konfigurasi ulang. Self-test ini tidak memakai tombol dan tidak menguji SPI.

### Alternatif lewat PowerShell

Dari folder ZERO7_TEST jalankan perintah berikut satu per satu setelah wiring selesai. Tutup koneksi GUI Vivado ke kabel sebelum memakainya. Baris pertama hanya memindai, baris kedua memuat uji mandiri ke SRAM. Skrip membutuhkan satu kabel dan satu xc7s25 yang terdeteksi.

```powershell
.\JTAG.ps1 -Action detect
.\JTAG.ps1 -Action program
```

Bila PowerShell memblokir skrip, gunakan langkah GUI di atas. Log JTAG tersimpan di docs/evidence/jtag_*. Keberhasilan program JTAG saja belum memastikan uji LED lulus.

## C. Opsional, kirim dan baca gambar dengan Raspberry Pi Pico H

Pico H adalah mikrokontroler RP2040 yang menjalankan MicroPython. Gunakan kabel USB data Pico terpisah dari HS3. Program yang disertakan tidak membutuhkan Raspberry Pi OS. Pastikan Pico menjalankan [MicroPython untuk RPI_PICO](https://micropython.org/download/RPI_PICO/). Jangan mengganti firmware Pico yang berisi pekerjaan lain tanpa backup. Bila memang perlu memasang MicroPython, tahan BOOTSEL saat mencolokkan Pico dan salin UF2 yang sesuai ke RPI-RP2. Tutup Thonny atau aplikasi lain yang memakai COM sebelum menjalankan mpremote.

Dengan semua daya dilepas, hubungkan enam kabel di bawah. Gunakan header ZERO7 J6 dengan susunan standar Raspberry Pi 40 pin. Tentukan tanda pin 1 pada J6 dan Pico terlebih dahulu. [Pinout Pico](https://datasheets.raspberrypi.com/pico/Pico-R3-A4-Pinout.pdf) dan [dokumentasi SPI Raspberry Pi](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) menjadi referensi. Semua sinyal memakai logika 3,3 V. **Jangan sambungkan VBUS, VSYS, 5 V atau 3V3 antarpapan.** Kedua papan perlu ground bersama. Jangan menjalankan program SPI bila ZERO7 tidak mendapat daya atau jika ada sumber lain yang menggerakkan SPI.

| Pico H | Pin fisik Pico H | ZERO7, pin fisik J6 | Sinyal |
|---|---:|---|---|
| GP16 | 21 | 21 Â· GPIO9 | MISO, dari FPGA |
| GP17 | 22 | 24 Â· GPIO8 | CS aktif rendah, ke FPGA |
| GND | 23 | 20 Â· GND | Ground bersama |
| GP18 | 24 | 23 Â· GPIO11 | SCLK, ke FPGA |
| GP19 | 25 | 19 Â· GPIO10 | MOSI, ke FPGA |
| GP20 | 26 | 15 Â· GPIO22 | READY, dari FPGA |

Pastikan Pico tidak menjalankan program lama yang menggerakkan pin ini secara tidak sesuai. Setelah ZERO7 mendapat daya dan koneksi JTAG siap, program **pico/spi_125MHz.bit** lewat GUI, atau `.\JTAG.ps1 -Action spi`. Ini bitstream SPI hasil optimasi yang berbeda dari self-test. Jangan mengharapkan kedipan uji mandiri. Kedua bitstream tidak bisa aktif bersamaan.

Jalankan `.\Pico.ps1` untuk melihat port USB. Ganti COM7 dengan port Pico yang benar. Skrip menggunakan Python venv lokal yang berisi mpremote dan Pillow. Pada komputer lain skrip memasangnya ke lingkungan terpisah bila belum tersedia.

```powershell
.\Pico.ps1
.\Pico.ps1 -Port COM7
.\Pico.ps1 -Port COM7 -Image .\gambar128.png -Mode 0
.\Pico.ps1 -Port COM7 -Image .\gambar128.png -Mode 1
```

Tanpa gambar, skrip menguji dua mode dengan vektor FULL. Harapkan `verified_pixels=16384` dan `crc_ok=true` per mode. Hasil disimpan di docs/evidence/pico_* dalam format JSON, PGM dan PNG bila Pillow tersedia. Untuk gambar sendiri, `verified_pixels=0` karena tidak ada jawaban acuan. Input harus 128Ã—128 dan dikonversi ke grayscale. Mode 0 untuk noise dan mode 1 untuk blur dengan atau tanpa noise. Setiap paket berisi satu opcode dan 2.048 byte payload. Status dan CRC diperiksa di PC. SCLK yang diminta 1 MHz. Waktu di laporan mencakup sisi SPI pada Pico dan tidak mencakup seluruh overhead USB PC. [mpremote run dan mount](https://docs.micropython.org/en/latest/reference/mpremote.html) menjalankan kode dari RAM setelah soft reset, memakai folder sementara untuk input tanpa memasang main.py.

## D. Yang telah diverifikasi

- Self-test memakai CNN FULL, 100 MHz, xc7s25csga225-1. [Timing](fpga/reports/timing.rpt) WNS +1,250 ns, WHS +0,040 ns, [DRC](fpga/reports/drc.rpt) nol temuan, [route](fpga/reports/route.rpt) nol kesalahan.
- [Utilisasi](fpga/reports/util.rpt) 3.204 LUT, 3.144 FF, 32 BRAM36 dan 72 DSP. Tambahan BRAM menyimpan 64 KiB data uji dan referensi. Pemetaan clock dan top berbeda dari desain SPI.
- [Simulasi Verilator](docs/evidence/selftest_sim.json) cocok pada 32.768 piksel. Uji negatif mengubah piksel pertama mode 0 dan piksel terakhir mode 1 dalam dua run terpisah. Keduanya terdeteksi. Jalankan ulang dengan python fpga/simulate.py di Linux dengan Verilator 5, g++ dan make. Untuk membangun ulang self-test di Windows jalankan python fpga/build.py. Build ulang tidak memprogram perangkat.
- [Uji protokol Pico](docs/evidence/pico_mock.json) memakai CPython dan emulator respons SPI. Tidak ada hasil fisik yang diklaim. Hasil uji mandiri fisik tersedia di [UJI_FISIK.md](UJI_FISIK.md). Tidak ada penulisan flash FPGA.
- Sumber mesin berasal dari proyek tim EL4013 ZERO7_128_OPT. Bobot menggunakan training FULL dua mode pada DIV2K dan seed Flowers102. Atribusikan sumber dan bantuan AI di laporan.
