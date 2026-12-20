# Reproduksi desain ZERO7 128Ã—128

Jalankan dari akar folder ZERO7_128_OPT. Sumber aktif berada di hw_rtl/rtl, menggunakan SystemVerilog, termasuk untuk file berekstensi .v. Jalur relatif weights/*.mem harus dapat dibaca dari direktori kerja. 

## Validasi CPU dan simulasi

Python 3.11â€“3.13, PyTorch, NumPy, SciPy, Pillow, scikit-image, tqdm, requests, matplotlib. Simulasi hanya memerlukan Python standar, Verilator 5.032, g++ dan make di Linux. Untuk simulasi gunakan folder tanpa spasi di Linux. Berkas hasil simulasi diperbarui pada setiap perintah. Untuk mempertahankan semua hash rilis simpan hasil eksperimen baru di salinan folder.

```bash
python sw/verify.py
python sw/verify.py --spi --half 50 --core-ps 3333 --count 2
python sw/verify.py --spi --half 125 --core-ps 3333 --count 2
python sw/verify.py --spi --half 500 --core-ps 3333 --count 2
python sw/verify.py --spi --half 50 --core-ps 3226 --count 2
python fpga/test_host.py
```

`--core-ps` adalah setengah periode clock inti dalam ps. 3333 ps berarti sekitar 150 MHz pada resolusi waktu simulator. `--half` adalah setengah periode SCLK dalam ns. Ini clock ideal untuk simulasi tanpa delay fisik dan tanpa model PLL. Nilai input dan output diperiksa pada 24 frame sintetis, termasuk semua 16 pasangan mode dan indeks, empat orientasi, titik ambang serta checkerboard. Testbench menguji pemulihan frame terpotong dan jeda ready/valid. Statistik internal dibandingkan terhadap NumPy integer melalui probe khusus simulasi. Berkas .mem dan seluruh checkpoint adalah hasil training FULL yang sama.

Untuk membangkitkan 24 kasus dari DIV2K gunakan perintah berikut. Folder data berada di luar paket. Target heldout harus baru. Prosedur memilih gambar dengan perbaikan terburuk dan sekitar median di tiap kondisi, ditambah peringkat kedua terburuk untuk empat kondisi noise. Ini uji kebenaran fungsi, tidak digunakan untuk memperkirakan PSNR seluruh dataset.

```bash
python sw/data.py --data ../DIV2K
python sw/heldout.py ../DIV2K/valid ../selected_frames
python sw/verify.py --heldout ../selected_frames
python sw/compare_modes.py ../DIV2K/valid
python sw/controlled_blur.py ../DIV2K/valid
```

Bila DIV2K valid 0801â€“0900 sudah tersedia, tahap unduh dapat dilewati. Referensi sumber data [DIV2K](https://data.vision.ee.ethz.ch/cvl/DIV2K/). Data mentah tidak didistribusikan. Pengukuran kualitas menggunakan crop tengah dengan noise dan blur sintetis. Sumber model awal berasal dari [proyek tim](https://github.com/GalihEL/EL4013-VLSI-CNN-Utama), pengalaman Tugas 9, Flowers102 dan DIV2K. Catat adaptasi, literatur pada [catatan riset](prior_art.md), dan penggunaan AI dalam paper dan README sesuai ketentuan akademik.

## Alur Vivado

Part xc7s25csga225-1. Tool yang dipakai Vivado 2026.2. Di Windows, path default dalam fpga/build.py adalah C:\AMDDesignTools\2026.2\Vivado\bin\vivado.bat. Opsi --vivado menerima lokasi lain. Build memakai direktori sementara dan menghindari penimpaan laporan yang sudah ada.

```powershell
python fpga/build.py final 45/6 --directive phys --sweep --bit
python fpga/refine.py --run final_m45_d6_phys
```

Paket rilis sudah memuat folder laporan. Bila nama run sudah dipakai, build.py memberi akhiran angka pada folder baru. Untuk membangun kembali dari awal, buat salinan proyek terpisah tanpa direktori fpga/reports dan fpga/build. Jalankan tahapan di atas dari salinan tersebut. Salin atau jalankan kembali hasil simulasi untuk tiap revisi bila hendak membandingkan jumlah siklus. Laporan dan arsip asli tetap tersedia di salinan rilis. refine.py memerlukan checkpoint routed.dcp yang dihasilkan build.py dengan --sweep, tidak disertakan dalam ZIP. Jika menggunakan run berakhiran angka, berikan nama folder itu kepada --run.

Angka M/D menentukan pengali dan pembagi PLLE2_BASE dengan DIVCLK_DIVIDE=1. Rumus keluaran 20 MHz Ã— M / D. CLK20M B13 tetap 20 MHz. XDC versi akhir menetapkan CFGBVS ke VCCO dan tegangan konfigurasi 3,3 V sesuai tabel koneksi ZERO7, pin H5 halaman 3 serta E6 dan P5 pada bank 0. Lihat [spesifikasi dan dokumen panitia](https://www.lsi-contest.com/shiyou_1e.html), [PLLE2_BASE UG953](https://docs.amd.com/r/en-US/ug953-vivado-7series-libraries/PLLE2_BASE) dan [karakteristik PLL DS189](https://docs.amd.com/r/en-US/ds189-spartan-7-data-sheet/PLL-Switching-Characteristics).


### Cara membaca laporan

- synth_util.rpt mencatat penggunaan pascasintesis. util.rpt dan hier.rpt untuk pasca-route.
- timing.rpt, paths.rpt, route.rpt, drc.rpt dan cdc.rpt mengacu pada target saat place-and-route. Periksa setup, hold, pulse width, endpoint internal, route errors dan DRC.
- sweep.tsv mengubah hanya parameter PLL pada hasil route yang sama, meminta update_timing dan memeriksa periode clock yang benar-benar dihasilkan. Baris berbeda bukan hasil place-and-route independen. Ini menghasilkan batas pada rute tersebut. Fmax universal untuk semua strategi dan seed tidak dibuktikan.
- best_timing.rpt, best_route.rpt dan best_drc.rpt dievaluasi ulang pada titik tertinggi yang lolos sapuan. Nama best_mM_dD.bit mengkodekan PLL yang dipilih. File zero7_128.bit bila ada adalah konfigurasi awal yang lolos. Laporan run.json menyimpan hash sumber sebelum sapuan.
- fine/refine.tsv memeriksa kembali interval di antara frekuensi lulus dan gagal pada rute akhir dengan M dari 40 hingga 64 dan D dari 1 hingga 128. Pilihan M/D lebih rapat memungkinkan pengukuran 155 MHz. fine/fine_timing.rpt memuat timing konfigurasi ini. fine/demo_timing.rpt menguji 125 MHz pada desain akhir yang sama.
- cdc.rpt dan pengecualian XDC pada GPIO asinkron tidak memverifikasi hubungan fase SPI eksternal. Perlu pemeriksaan fisik setup/hold pada pin, osiloskop atau logic analyzer serta pengukuran integritas data sebenarnya.

## Uji fisik sesudah konfigurasi board

Tidak ada pemrograman fisik otomatis. Ikuti [manual board](https://www.lsi-contest.com/shiyou_1e.html) dan pastikan pin reset aktif rendah. Gunakan SPI0 khusus, mode 0, CE0. GPIO11 SCLK, GPIO10 MOSI, GPIO9 MISO, GPIO8 CS, GPIO22 ready. MISO didorong rendah saat tidak aktif sehingga bus ini tidak boleh dibagi dengan peripheral lain yang juga menggerakkan MISO. Gunakan spidev, gpiozero dan Pillow di Pi. Setiap transaksi data memerlukan bufsiz setidaknya 2.049 byte. Driver mengirim blok input/output, membaca status selesai dan mengecek CRC-16 sebelum menerima hasil.

```bash
python fpga/pi_demo.py vectors/in0.mem out0.png --mode 0 --check vectors/out0.mem
python fpga/pi_demo.py vectors/in1.mem out1.png --mode 1 --check vectors/out1.mem
python fpga/bench_pi.py --bitstream path/to/programmed.bit --rates 1000000 --repeats 3
```

Ganti path/to/programmed.bit dengan berkas yang benar-benar dipakai. Host hanya mencatat hash berkas yang diberikan operator, tanpa mendeteksi identitas konfigurasi di chip. Dahulukan 1 MHz. Setelah memeriksa waveform serta CRC dan piksel pada kecepatan rendah, gunakan daftar menaik bertahap, misalnya --rates 1000000 2000000 4000000. 5 dan 10 MHz bersifat eksperimen. Hentikan saat terjadi kegagalan. Catatan JSONL berisi waktu per fase, P95, FPS dan status piksel. Kinerja program mock tidak mewakili board.
