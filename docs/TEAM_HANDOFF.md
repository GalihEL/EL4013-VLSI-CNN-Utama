# Audit tim EL4013 — akselerator restorasi citra ZERO7

Aqib mengusulkan CNN untuk denoise dan deblur, dengan kontribusi utama berupa penghematan memori pada FPGA. PDF aslinya ada di `docs/Mini_Proposal_BRAM_Aware_CNN_LSI2027.pdf`; salinan di `docs/specs/` memiliki SHA-256 yang sama. Proyek UAS memakai spesifikasi LSI Design Contest Class 2 Level 3.

Contoh pemakaian sehari-hari dari fungsi yang sudah diusulkan: kamera Raspberry Pi mengambil potongan gambar detail kecil. Saat ruangan gelap, muncul bintik acak; saat kamera sedikit bergerak, tepi detail melebar. Perangkat menerima crop 64×64 grayscale, menjalankan mode yang dipilih operator, dan mengembalikan crop dengan ukuran yang sama. Ini contoh cara menjelaskan fungsi restorasi. Proposal belum memilih produk, pengguna, atau domain khusus. Tim perlu menyepakati konteks demo dan menguji manfaatnya sebelum menulis klaim aplikasi.

## Pembagian audit yang bisa dilakukan bertiga

| Auditor | Kode dan bukti yang diperiksa | Pertanyaan yang harus dijawab | Bukti selesai |
| --- | --- | --- | --- |
| Kamu — kontrak UAS, model, data | `docs/specs/LSI_Contest_2027_Spec.html`, `sw/train_colab_dual_mode.ipynb`, `sw/evaluate_export.py`, `sw/integer_reference.py`, `sw/trained_64x64/quant_params.json` | Kebutuhan resmi mana yang wajib? Kenapa fixture Flowers102 menggantikan rencana DIV2K/GoPro? Apakah split, degradasi, skala INT8, rounding, clamp dan residual mewakili klaim? Pilih apakah klaim dipersempit atau data perlu diperbaiki. | Matriks syarat, temuan provenance, plus hasil benchmark per mode dari perintah yang dicatat. |
| Anggota 2 — RTL, memori, pemetaan FPGA | `hw_rtl/rtl/cnn_shared_frame_core.v`, `cnn_row_banks.v`, `cnn_row_window3x3.v`, `cnn_spatial_mac.v`, `fpga/implement_cnn.tcl` | Apakah tiga baris per lapis tetap aman saat wrap, stall, dan reset? Bank mana masuk BRAM/LUTRAM/register? Apakah byte enable, port paralel, pemilih ROM atau operasi alamat memperbesar LUT atau jalur kritis? Pilih satu perubahan berdasarkan hasil ukur. | Paritas byte sebelum/sesudah, laporan Baseline/Proposed dengan part dan PE sama, pemetaan RAM per hierarki, DSP/LUT/FF, serta slack post-route. |
| Anggota 3 — uji sistem, SPI, reproduksi | `scripts/run_gate2.ps1`, `sw/gate2_regression.py`, `hw_rtl/tb/tb_gate2_stream.v`, `hw_rtl/rtl/zero7_cnn_top.v`, `fpga/zero7_sample/raspi_zero7_cnn.py`, `fpga/constraints/zero7_cnn.xdc` | Apakah golden benar-benar mengecek ketiga lapis, batas gambar, dua mode dan kasus adversarial? Apakah pin, reset, CDC, dan urutan SPI benar? Audit timing SPI secara terpisah karena XDC memakai false path untuk jalur SPI eksternal. | Replay terpisah dari commit final, daftar kasus dan mismatch, audit pin/CDC, lalu loopback atau pengujian Pi–ZERO7 yang mencatat transfer serta waktu inferensi. |

Setiap orang mencatat lokasi kode, bukti, dampak, dan tindakan: pertahankan, perbaiki, atau ukur dulu. Lakukan cross-review. Temuan harus bisa dicek dengan perintah dan commit yang dicatat. Fokus awal: jangan ubah topologi atau format data sebelum anggota model dan RTL menyetujui kontrak bersama.

## Audit perhitungan memori sebelum Vivado

Jalankan `python scripts/estimate_zero7_storage.py`. Perhitungan mengikuti kedalaman array, termasuk baris cadangan akibat pembagian menjadi tiga bank, dan membaca jumlah kata 12 file ROM dari dua mode. Jumlah ini belum memasukkan register, replikasi untuk port baca, dan overhead pemetaan FPGA.

| Resolusi | Frame input + output | Bobot + bias dua mode | Hidden Baseline | Hidden Proposed | Total Baseline / Proposed |
| --- | ---: | ---: | ---: | ---: | ---: |
| 64×64 | 8.448 B | 1.576 B | 67.584 B | 3.072 B | 77.608 B / 13.096 B |
| 128×128 | 33.024 B | 1.576 B | 264.192 B | 6.144 B | 298.792 B / 40.744 B |

XC7S25 memiliki 207.360 B kapasitas nominal BRAM. Pada 64×64 Proposed, kapasitas data mentah terlihat masuk akal; penggunaan tile, LUT, FF, dan DSP belum terukur. Baseline 128×128 tidak bisa menaruh semua payload itu dalam BRAM internal saja. Periksa pemetaan nyata dengan laporan hierarki Vivado. MAC 8 PE mendeklarasikan 72 perkalian paralel; jumlah DSP terpetakan tetap perlu diukur. Target ≥50% penghematan BRAM fisik belum terbukti.

Pada 64×64 Proposed ada enam bank frame 1.408 × 8 bit dan enam bank hidden 64 × 64 bit. Bank dapat dibaca bersamaan sehingga kapasitas nominal BRAM tidak bisa dipakai sebagai pembagi sederhana. Laporan `*_ram_utilization_opt.rpt` Vivado menunjukkan pemetaan RAM setelah `opt_design`. Audit juga menghitung batas mutlak akumulasi dari bobot dan bias nyata untuk setiap kanal. Batas terbesar 207.127 masih aman untuk INT32. Ini menjawab lebar accumulator, sedangkan paritas RTL tetap perlu uji.

Contoh pemetaan jika seluruh frame store ditempatkan di block RAM: gunakan RAMB18E1 dengan mode 2.048 × 9 untuk bank 8 bit, dan RAMB36E1 simple dual port 512 × 72 untuk bank 64 bit dengan delapan byte enable. Pada 64×64, Proposed memerlukan 6 RAMB18 dan 6 RAMB36 untuk frame store, setara **9 BRAM36**. Baseline dengan aturan yang sama setara **21**. Pada 128×128, contohnya **15** untuk Proposed dan **75** untuk Baseline. Ini satu cara mengemas bank, tanpa ROM bobot dan tanpa mengasumsikan Vivado memilih pemetaan tersebut. [Konfigurasi RAM AMD 7 Series](https://docs.amd.com/r/2025.2-English/ug953-vivado-7series-libraries/BRAM_SDP_MACRO)

## Jalankan uji dua citra Proposed 64×64

Jalankan dari akar repo dengan PowerShell. Uji ini menggunakan satu citra golden hasil ekspor untuk tiap mode. Dua kasus ini tidak menggantikan regresi penuh.

Pemeriksaan sementara Baseline 8 PE memakai 32 frame 64×64 dan menemukan 0 mismatch dari 2.228.224 nilai per lapis serta 131.072 nilai keluaran. Bukti ada di `docs/evidence/rtl_baseline_p8_64x64_progress.json`. Regresi 58 kasus masih berjalan.

Uji Proposed 8 PE di bawah lulus untuk dua citra 64×64 (denoise dan deblur) dengan 0 mismatch dari 139.264 nilai per lapis dan 8.192 piksel keluaran. Keduanya menghabiskan 102.975 siklus komputasi. Pada rancangan clock 50 MHz, hasil ini setara 2,0595 ms. Untuk target 1,5 ms pada 50 MHz, controller harus menurunkan waktu komputasi ke 75.000 siklus atau kurang. Dengan jumlah siklus sekarang, target memerlukan clock setidaknya 68,65 MHz dan bukti post-route pada clock tersebut. Ini hitungan dari simulasi, bukan angka board. Periksa overhead scheduler dan pengambilan window sebelum mengusulkan clock lebih tinggi atau PE lebih banyak.

### Temuan untuk auditor RTL

Trace kedua citra memiliki distribusi yang sama. Dari 102.975 siklus, 40.960 menghasilkan data lapis, 60.480 tidak menghasilkan data di sela perpindahan ke kolom berikutnya, 1.534 di sela perpindahan baris/lapis, dan 1 sebelum hasil pertama. Di dalam window yang sama, 28.672 perpindahan hasil terjadi dengan jarak satu siklus. Di antara kolom, 12.096 perpindahan memiliki jarak enam siklus. Angka ini mengukur jarak hasil pada trace; pembagian siklus itu belum merupakan hitungan langsung per state FSM.

Prioritas eksperimen adalah mengambil window kolom berikutnya saat MAC masih menggunakan salinan window saat ini di `input_window_hold` atau `hidden_window_hold`. Audit sinyal valid, hak baca bank, kestabilan baris, dan kondisi batas sebelum mengubah FSM. Coba turunkan jarak antarkolom dari enam ke tiga siklus. Jika jarak lain dan clock tetap, anggaran menjadi 66.687 siklus (1,334 ms di 50 MHz). Ini sasaran eksperimen, bukan hasil implementasi. Uji harus mempertahankan output semua lapis, kedua mode, pola stall/reset, dan pemetaan BRAM/timing di Vivado.

Kandidat terisolasi di `dist/zero7-prefetch-experiment.zip` sudah diuji. Pada dua citra 64×64 yang sama dengan uji acuan, kandidat menurunkan 102.975 menjadi **62.655 siklus** per frame, dengan 0 mismatch dari 139.264 nilai lapis dan 8.192 byte keluaran. Jarak antarkolom menjadi tiga siklus di Conv1/Conv3 dan dua siklus di Conv2. Estimasi dari simulasi pada 50 MHz adalah 1,2531 ms. Kandidat juga lulus 32 kasus sintetis 8×8 (6 kontrol dan 26 adversarial), serta tiga kontrol di masing-masing konfigurasi 1 dan 4 PE yang menonaktifkan prefetch. RTL utama tetap di revision acuan. Sebelum memilih kandidat untuk rilis, jalankan regresi lengkap pada checkout kandidat dan bandingkan laporan RAM, LUT, FF, DSP, WNS/WHS serta kecepatan clock sebenarnya.

Uji 64×64 tambahan meloloskan empat frame: dua impuls sudut dan dua checkerboard ekstrem, satu frame per mode di tiap suite. Jeda input 1–5 siklus dan backpressure output diaktifkan mulai frame pertama. Semua 278.528 nilai lapis dan 16.384 byte keluaran cocok dengan golden. Komputasi tetap 62.655 siklus per frame, sedangkan perintah sampai keluaran terakhir membutuhkan sekitar 88.600 siklus termasuk transfer dan stall simulasi. Paket kandidat memuat trace, ringkasan `rtl_experimental_prefetch_p8_64x64_stalled_summary.json` dan resep uji yang bisa diulang.

Regresi kandidat lengkap **untuk konfigurasi 64×64 P8** memakai `dist/zero7-prefetch-experiment/run_full_64.ps1`. Perintah ini memuat 58 kasus yang sama dengan Gate 2 dan memakai folder vector/trace terpisah. Jika selesai, skrip menyimpan hasil pembandingan beserta SHA-256 sumber kandidat dan trace. Bukti ini tidak mencakup build Vivado, resolusi 128×128, atau board fisik.

```powershell
python -B sw/gate2_regression.py generate --size 64 --bank sw/trained_64x64 --evidence docs/evidence --out sw/gate2_work/audit_proposed_64_p8_heldout --heldout-only
.\scripts\run_sim.ps1 -TopTb tb_gate2_stream -OutputTag audit_proposed_64_p8_heldout -Parameter @('IMG_W=64','IMG_H=64','P=8','NCASES=2') -PlusArg @('+VECTORS=gate2_work/audit_proposed_64_p8_heldout','+TRACE=../hw_rtl/sim/audit_proposed_64_p8_heldout.csv','+NCASES=2')
python -B sw/gate2_regression.py compare --vectors sw/gate2_work/audit_proposed_64_p8_heldout --trace hw_rtl/sim/audit_proposed_64_p8_heldout.csv --json docs/evidence/rtl_proposed_p8_64x64_heldout_probe.json
python -B scripts/profile_gate2_cycles.py --trace hw_rtl/sim/audit_proposed_64_p8_heldout.csv --comparison docs/evidence/rtl_proposed_p8_64x64_heldout_probe.json | Set-Content docs/evidence/rtl_proposed_p8_64x64_cycle_profile.json -Encoding utf8
```

## Build terhenti dan langkah lanjut

Run board satu thread berhenti pada optimisasi area karena RAM komputer tidak cukup. Log asli memuat `out of memory allocating 8388640 bytes`. Run ini tidak menghasilkan utilisasi, timing, atau bitstream. `run_vivado_ablation.ps1` sekarang memeriksa headroom sebelum memulai dan menghentikan sweep jika mendeteksi kegagalan memori. Run ulang hanya setelah kapasitas host cukup. Jalankan satu build sekaligus dan prioritaskan Board serta pasangan Baseline/Proposed 64×64. Ambang guard hanya batas awal.

Untuk mengisolasi pemetaan penyimpanan dari masalah datapath atau ROM, gunakan probe bank dengan Vivado:

```powershell
pwsh -NoProfile -File scripts/run_vivado_ablation.ps1 -Variant BankProposed -Size 64
pwsh -NoProfile -File scripts/run_vivado_ablation.ps1 -Variant BankBaseline -Size 64
```

Keduanya menjalankan sintesis out-of-context dari `fpga/probes/zero7_frame_store_probe.v`, yang mewakili empat instance `cnn_row_bank3` milik frame core. Port baca, tulis, alamat, dan byte mask berdiri sendiri agar Vivado tidak dapat menghapus bank yang diperlukan. Harness ini tidak memuat CNN, ROM bobot, atau wrapper board. Cocokkan hasil `*_ram_utilization_synth.rpt` dengan contoh pemetaan 9/21 BRAM36, lalu periksa ulang pada desain lengkap. Keempat kombinasi ukuran dan kedalaman bank lolos elaborasi Icarus. Pada PC ini, run Vivado untuk BankProposed ditolak oleh guard sebelum dimulai.

Untuk mengambil laporan RAM terlebih dulu pada host yang siap, jalankan satu per satu:

```powershell
pwsh -NoProfile -File scripts/run_vivado_ablation.ps1 -Variant Proposed -Size 64 -PE 8 -SynthesisOnly
pwsh -NoProfile -File scripts/run_vivado_ablation.ps1 -Variant Baseline -Size 64 -PE 8 -SynthesisOnly
```

Simpan direktori laporan setiap kali run selesai. Untuk kandidat prefetch, jalankan Proposed lagi dari checkout terpisah yang sudah menerapkan patch dan catat hash revision-nya. Mode ini berhenti setelah laporan sintetis, termasuk pemetaan RAM. Ia masih memerlukan RAM yang cukup untuk tahap sintesis sendiri. Jika hasil awal muat, ulangi tanpa `-SynthesisOnly` untuk pembuktian timing dan jalankan varian Board untuk bitstream. Bandingkan resource hasil sintesis hanya dengan hasil sintesis pada konfigurasi sepadan; jangan samakan dengan angka post-route.

Di PC lain, mulai dari `zero7-github-handoff.zip`. Sumber RTL, constraint, dan ROM `.mem` yang diperlukan desain sudah ada di sana. Gunakan `-Vivado "<path ke vivado.bat>"` jika instalasinya berbeda. Simpan seluruh folder hasil di `fpga/reports/`, termasuk `run.json`, console, dan `.rpt`, lalu kembalikan folder tersebut ke workspace tanpa mengganti nama direktori. Untuk uji kualitas Gate 1, sediakan checkpoint privat secara terpisah sesuai README. Vivado tidak memerlukan checkpoint `.pt` untuk memakai ROM .mem yang sudah diekspor.

## Batas demo pada Raspberry Pi

XDC cocok dengan tabel koneksi untuk CLK20M, SW1, LED, dan lima pin J6 yang dipakai wrapper. Pada konektor J6, tabel juga mencantumkan label JP9(CUT) pada GPIO10/MOSI dan JP11(CUT) pada GPIO11/SCLK. Auditor perlu memastikan kondisi unit board yang nyata dan mengukur SPI; tabel pin saja belum membuktikan jalur fisik atau timing.

Host saat ini membatasi SPI ke 1 MHz. Transfer 64×64 memakai 4.097 byte untuk kirim dan 4.097 byte untuk ambil hasil. Waktu bit di kabel saja paling sedikit 65,552 ms per frame, sebelum inferensi, polling, dan kerja OS. Gunakan ini sebagai alasan mengapa demo yang pas adalah mengambil dan memperjelas satu crop. Ukur waktu total sendiri sebelum mengklaim video real-time. Host juga memerlukan buffer spidev sekurangnya 4.097 byte dan xfer3 untuk paket ini.

## Apa yang perlu diregresi setelah perubahan?

- Dokumentasi: cek isi terhadap data. Host atau protokol: uji SPI dan board.
- Buffer, scheduler, atau PE: uji golden dan ulangi sintesis serta timing. XDC: ulangi implementasi dan verifikasi timing.
- Bobot, presisi, ukuran, atau topologi: evaluasi ulang model, ekspor golden lagi, ulangi uji bit-exact serta build yang menggunakan parameter baru.

Snapshot GitHub privat dapat ditinjau sebelum diunggah. Simpan chat, installer, checkpoint lokal, dump dan cache di luar repo; cek izin distribusi fixture sebelum menjadikannya publik.
