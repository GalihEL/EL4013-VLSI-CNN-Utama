# Pengujian fisik ZERO7 melalui JTAG

Buka [grafik pengujian](docs/evidence/ZERO7_uji_fisik.html) dari folder hasil ekstraksi. Setiap grafik memuat data keluaran digital D5 dan D6 dari FPGA. Tombol CSV di laporan membuka deret waktu.

## Perangkat dan batas uji

Eksperimen memakai ZERO7 Spartan-7 XC7S25, Digilent JTAG-HS3 pada 3 MHz dan Vivado 2026.2. Setiap konfigurasi menjalankan dua citra sintetis 128 × 128 dengan bobot FULL. Rangkaian membandingkan 16.384 piksel untuk tiap mode dengan isi ROM. D5 beralih sesudah kedua mode lulus. D6 berkedip bila terjadi kesalahan yang terkunci sampai reset. Selama uji, Pico dan SPI tidak diperlukan. SRAM kembali kehilangan konfigurasi uji ketika daya dimatikan.

## Cara mengulang

Buka PowerShell di folder ZERO7_TEST. Perintah berikut memeriksa berkas, tanpa memprogram board.

~~~powershell
$run = '.\fpga\reports\speed_1797761023494584200'
python -B .\fpga\test_read_led.py
python -B .\fpga\physical_test.py $run 125
python -B .\fpga\physical_test.py $run 150
~~~

Dengan satu HS3 dan satu XC7S25 yang terhubung seperti pada uji 100 MHz, jalankan baris pertama di bawah. Pastikan status PASS sebelum melanjutkan ke baris kedua. Opsi --program mengganti konfigurasi aktif di SRAM. Flash tetap utuh.

~~~powershell
python -B .\fpga\physical_test.py $run 125 --program
python -B .\fpga\physical_test.py $run 150 --program
~~~

Sebagai alternatif untuk mengulang 100 MHz, muat berkas zero7_test_100MHz.bit lewat skrip JTAG.ps1 seperti dalam README. Untuk membangun ulang kedua versi lebih cepat, jalankan python -B .\fpga\speed_test.py dari sumber yang sama. Ganti variabel $run dengan direktori baru yang dicetak. Proses ini memakai sumber dan constraints 100 MHz, mengganti rasio PLL untuk implementasi 150 MHz, lalu menghasilkan 125 MHz dan 150 MHz dari hasil routing yang sama. Setiap hasil baru harus diperiksa kembali. Tata letak dan margin dapat berbeda antar-build.

## Cara membaca hasil

Vivado memeriksa ID chip, DONE, EOS dan CRC. Setelah startup selesai, [instruksi SAMPLE AMD](https://docs.amd.com/api/khub/documents/FOs3lXmlcWxBhTIFxVKyGA/content#page=161) membaca level keluaran melalui JTAG. Pemetaan berasal dari berkas AMD Vivado data/parts/xilinx/spartan7/public/bsdl/xc7s25_csga225.bsd. Register berisi 507 bit. Keluaran D5/R3 ada di bit 36 dan D6/R2 di bit 33. Bit 35 dan 32 memeriksa bahwa kedua keluaran aktif. Referensi perintah tersedia di [UG835](https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/scan_dr_hw_jtag).

Folder docs/evidence berisi data mentah samples.tsv, hasil dekode led.csv dan ringkasan result.json untuk tiap uji. Berkas sintetis synthetic_led_decoder_tests.json hanya memeriksa logika perangkat lunak. Pengukuran 100 MHz menggunakan konfigurasi yang telah dimuat sebelumnya. Eksperimen 125 dan 150 MHz masing-masing mencatat hash bitstream saat pemrograman.

D5 beralih setiap 2²⁵ siklus, sehingga satu periode memerlukan 2²⁶ siklus. Frekuensi kedip diperkirakan dari waktu komputer di tengah pemindaian dan transisi awal sampai akhir. Ketelitian dibatasi interval pengambilan sampel. Bukti ini menguji dua kasus bawaan. Pengukuran Fmax, uji ketahanan jangka panjang, pembacaan piksel oleh PC dan pengukuran FPS melalui SPI masih terpisah.

Kedua versi cepat memiliki satu peringatan DRC PLBUFGOPT-1 karena dua buffer clock berantai setelah optimasi skew. Keduanya tercakup dalam analisis timing Vivado. Pada 150 MHz jalur setup terlambat berasal dari ROM acuan y1_reg_0 menuju timeout_count_reg[20] dalam logika uji. Margin 0,003 ns perlu diperiksa lagi jika desain berubah.
