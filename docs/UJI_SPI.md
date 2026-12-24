# Uji ulang V3F dengan Pico H

Gunakan repositori final pada branch main. ZERO7 milik tim sudah memuat V3F 125 MHz dari flash. JTAG tidak diperlukan. Jangan tulis ulang flash. Jika sudah tersambung dan berjalan, mulai dari langkah 3.

1. Saat kedua papan tanpa daya, cocokkan tabel pada README. Pico GP16, GP17, GP18, GP19, GP20 dan GND masing-masing ke J6 fisik 21, 24, 23, 19, 15 dan 25. Kedua papan memiliki catu sendiri. Jangan hubungkan pin daya antarboard. GP20 harus tetap input. Jangan menjalankan fast_bridge.py lama saat terhubung.
2. Beri daya ZERO7 lewat jack yang sudah diuji. Hubungkan Pico ke USB data laptop. Tutup aplikasi yang memegang port serial Pico.
3. Buka PowerShell di root proyek. Gunakan Python virtual environment yang sudah terpasang pada laptop tim. Untuk komputer baru, buat venv dan instal mpremote==1.29.0, pyserial dan numpy. Pico memakai MicroPython RP2040 1.29.0 pada 125 MHz.
4. Jalankan setiap perintah terpisah. Periksa tepat satu Pico terdeteksi. Mulai 1 MHz dan hentikan jika ada error. Uji 2 MHz setelah semua vektor 1 MHz lulus.

~~~powershell
$py = Join-Path $env:LOCALAPPDATA 'ZERO7_Pico/venv/Scripts/python.exe'
& $py -m mpremote connect list
& $py -B verify.py
& $py -B sw/spi_bench.py --mode dma --mhz 1
& $py -B sw/spi_bench.py --mode dma --mhz 2 --repeat 3
~~~

5. Untuk perbandingan, jalankan perintah berikut dengan protokol USB yang sama.

~~~powershell
& $py -B sw/spi_bench.py --mode pio --mhz 1
~~~

6. Setiap baris terminal mencantumkan indeks vektor, ulangan, milidetik Pico, milidetik PC, status beserta CRC dan jumlah piksel berbeda. Terima hasil hanya jika proses berakhir dengan kode 0, semua delapan vektor per ulangan lengkap, status A4/A5 serta CRC input dan output benar, dan jumlah piksel berbeda nol. Simpan folder docs/evidence/spi_angka yang dicetak saat mulai. Isinya timing.json dan frame biner outN_J. Jangan menghitung run yang berhenti di tengah sebagai lulus.
7. Bila ada timeout, simpan pesan error. Tutup proses serial lain dan uji lagi pada 1 MHz. Matikan kedua papan sebelum mengubah kabel. Pengujian memakai program sementara di RAM Pico. Tidak ada perubahan firmware flash.

Pada pengembangan awal, transfer panjang ke PC pernah menghasilkan data tidak lengkap. Versi ini memakai sesi persisten dengan blok Base64 dan jeda USB. Percobaan awal di atas 2 MHz tidak stabil. Pengujian akhir hanya mendukung 1 dan 2 MHz. Laju ini tidak mengukur Fmax chip atau kecepatan tampilan browser.

## Instruksi untuk sesi berikutnya

Gunakan folder proyek yang berisi sw/spi_bench.py. Baca docs/UJI_SPI.md dan ikuti langkah 3–6. Bandingkan timing.json baru dengan docs/evidence/spi_final untuk vektor sama. Laporkan semua kegagalan, rata-rata Pico, rata-rata host dan mismatch. Pertahankan RTL, Vivado, isi flash dan berkas milik pemilik Pico.
