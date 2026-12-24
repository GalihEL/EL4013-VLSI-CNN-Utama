# Uji ZERO7 V3F · Pico H · SPI 2 MHz

## A. Koneksi satu kabel USB data

Gunakan ZERO7 yang sudah terprogram V3F. Tidak perlu memasang JTAG. Matikan daya kedua perangkat sebelum menyentuh jumper. Gunakan ground bersama, catu terpisah dan logika 3,3 V. Jangan hubungkan pin suplai antarboard. Pastikan tanda kontak 1 serta sisi ganjil J6 terlihat. Nomor fisik berbeda dari nomor GPIO. [Dokumen ZERO7](https://www.lsi-contest.com/shiyou_1e.html) dan [pinout Pico](https://datasheets.raspberrypi.com/pico/pico-datasheet.pdf).

| Fungsi | Pico | Pin fisik Pico | J6 ZERO7 |
|---|---|---:|---:|
| Ground | GND | 23 | 25 |
| Clock | GP18 | 24 | 23 |
| Kirim ke FPGA | GP19 | 25 | 19 |
| Terima dari FPGA | GP16 | 21 | 21 |
| Pilih FPGA | GP17 | 22 | 24 |
| Hasil siap | GP20 | 26 | 15 |

Pertahankan MISO pendek dan kabel panjang di READY. Gunakan Pico H MicroPython 1.29.0 pada 125 MHz. GP20 harus menjadi input. Jangan menjalankan program lain yang menggerakkan GP20. Nyalakan ZERO7 lewat jack yang sesuai dan Pico dari USB laptop. Tutup Thonny dan program serial lain.

## B. Langkah demonstrasi

1. Ekstrak ZIP terbaru. Jalankan START_DEMO.cmd dari folder yang memuat README.md. Tetap buka terminal dan pilih http://127.0.0.1:8765.
2. Periksa USB menampilkan satu port, misalnya COM6. Pilih ZERO7 live · SPI 2 MHz. Tekan Full screen.
3. Pilih 01 Dark gradient dan tekan Process image. Panel kiri adalah masukan, tengah hasil dari FPGA, kanan citra acuan. Acuan tidak dikirim ke FPGA. Angka dB lebih tinggi berarti galat kuadrat lebih kecil.
4. Periksa CRC OK dan nol selisih. Catat Pico transaction, USB + Pico dan Click to display secara terpisah. Jangan menjumlahkan tiga angka itu. Permintaan pertama membuka koneksi. Ulangi satu kali jika ingin mengukur setelah koneksi siap.
5. Pilih 02 Diagonal lines untuk K7, 03 Cell edge untuk K5, 04 Bright boundary untuk K9, dan 05 Fine texture untuk denoising. Run all five memberi jeda 2,2 detik sesudah timer selesai agar hasil terbaca. Fitur ini tidak mengukur FPS video kontinu.
6. Save PNG mengunduh gambar. Setiap hasil hardware yang lolos juga disimpan di demo/runs dalam output.png dan metrics.json. Software only ditujukan untuk belajar tanpa perangkat. Mode langsung tidak diam-diam mengganti hasil error dengan keluaran CPU.
7. Tekan Ctrl+C di terminal setelah selesai. Matikan kedua perangkat sebelum melepas jumper.

## C. Pengukuran terpisah tanpa browser

Hentikan server terlebih dahulu. Dari folder proyek, jalankan di PowerShell setelah langkah B1 menyiapkan lingkungan Python.

~~~powershell
$py = Join-Path $env:LOCALAPPDATA 'ZERO7_Pico/venv/Scripts/python.exe'
& $py -m mpremote connect list
& $py -B verify.py
& $py -B sw/spi_bench.py --mode dma --mhz 2 --repeat 3
~~~

Periksa 24 baris lengkap. Urutannya adalah nomor vektor, ulangan, waktu Pico dan PC dalam ms, status ditambah dua CRC, serta jumlah piksel berbeda. Nilai terakhir harus nol. Folder docs/evidence/spi_angka menyimpan timing.json dan output biner. Setiap outN_J adalah 128 × 128 byte tanpa header. File browser.json berisi urutan mode, sampel, dB masuk, dB keluar, perubahan, waktu layar, PC dan Pico. Baris cpu adalah verifikasi offline.

## D. Jika gagal

Jika USB offline, periksa kabel data, tutup aplikasi serial lain dan muat ulang halaman. Pastikan hanya satu Pico MicroPython tersambung. Jika muncul error READY, CRC atau E1, simpan teks error dan hentikan pengujian. Periksa posisi pin saat daya mati. Jalankan kembali tanpa menulis flash. Untuk diagnosis kecepatan lebih rendah, ganti --mhz 2 menjadi --mhz 1 pada perintah terminal. Jangan laporkan percobaan gagal sebagai lulus.

## Instruksi untuk sesi berikutnya

Buka folder proyek yang memuat sw/spi_bench.py. Ikuti bagian C dengan persetujuan pengguna ketika Pico dan ZERO7 sudah terpasang. Periksa semua respons, hitung rata-rata dan jumlah mismatch. Bandingkan dengan docs/evidence/spi_final/dma2.json. Jangan mengubah RTL, flash atau file milik pemilik Pico. Gunakan bagian B untuk demonstrasi layar.
