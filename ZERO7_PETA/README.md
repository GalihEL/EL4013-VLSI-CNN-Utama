# Peta ZERO7 untuk desain SPI

Buka Peta_ZERO7.html di browser. Data sudah tertanam di HTML. Pada Jalur gambar, klik Konvolusi lalu Cari sel terkait untuk membuka seluruh 72 DSP. Pilih salah satu pin dan nama net untuk menelusuri komponen yang tersambung. Tab Satu piksel menghitung dua contoh uji langsung dari parameter FULL. Tab Clock & slack membandingkan hasil analisis waktu.

## Buka di Vivado 2026.2

Pilih File → Checkpoint → Open, kemudian vivado/SPI_125MHz.dcp. Alternatif di Tcl Console Vivado dari direktori ZERO7_PETA, jalankan perintah berikut pada sesi kosong.

~~~tcl
open_checkpoint ./vivado/SPI_125MHz.dcp
report_timing_summary
report_utilization -hierarchical
set macs [get_cells -hier -filter {REF_NAME == DSP48E1}]
show_schematic [lindex $macs 0]
~~~

Gunakan Netlist untuk memilih sel lain, tekan F4 dan perluas pin. Buka Device untuk mengecek lokasi. Pilih jalur setup paling lambat di Timing, lalu buka Schematic agar jalur yang menjadi batas terlihat. Buka checkpoint kedua di sesi terpisah jika ingin membandingkan dengan 150 MHz. DCP adalah snapshot implementasi. Untuk memprogram board, gunakan bitstream SPI di folder ZERO7_TEST/pico dari proyek asli. Tidak ada tindakan pemrograman di paket ini.

## Sumber dan cakupan

SPI_150MHz.dcp berasal dari ZERO7_128_OPT/fpga/build/final_m45_d6_phys/routed.dcp. SPI_125MHz.dcp memakai rute sama dengan PLL 50/8. Penelusuran pin menggunakan ekspor sel primitif 125 MHz dan pin terhubung. Segmen yang melintasi hierarki dikelompokkan berdasarkan nama pertama dalam urutan alfabet. Jumlah kelompok mencakup koneksi lokal dan konstanta. Ini berbeda dari jumlah net yang membutuhkan routing. Kolom BEL menunjukkan elemen logika di dalam lokasi fisik. GND dan VCC dapat memiliki lokasi kosong.

Kedua desain SPI lulus analisis timing internal. Uji fisik terdahulu memakai zero7_test dengan pembanding ROM. Transfer gambar SPI belum diuji di board. Jalur input asinkron dan keluaran SPI tidak memiliki batas waktu eksternal di XDC.

Untuk membuat ulang peta di workspace asli, tempatkan folder ini sejajar dengan ZERO7_128_OPT dan ZERO7_TEST. Jalankan python generate.py. Ekspor mentah telah disertakan. Jika perlu mengekspor ulang, simpan salinan paket terlebih dulu. Jalankan Vivado batch dengan sumber ../extract.tcl dari direktori fpga/reports yang baru dan kosong di salinan paket. Proses itu menulis kembali checkpoint 125 MHz pada salinan. check.py memerlukan Python, Playwright dan Edge di Windows.

Rujukan [AMD UG901](https://docs.amd.com/r/en-US/ug901-vivado-synthesis/Exploring-the-Logical-Schematic), [AMD UG906](https://docs.amd.com/r/2026.1-English/ug906-vivado-design-analysis/Timing-Path-Summary), [panitia ZERO7](https://www.lsi-contest.com/shiyou_1e.html), dan [proyek tim EL4013](https://github.com/GalihEL/EL4013-VLSI-CNN-Utama). Materi belajar disusun dengan bantuan AI dan diperiksa terhadap kode, data uji serta laporan Vivado.
