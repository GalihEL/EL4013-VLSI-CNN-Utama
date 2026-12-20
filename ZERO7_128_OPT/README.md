# ZERO7 128 Ã— 128 Â· RTL teroptimasi dengan bobot FULL

**Mulai demo dengan inti 125 MHz dan SPI 1 MHz.** Desain ini melalui sintesis, placement, routing dan pembuatan bitstream menggunakan Vivado 2026.2 pada **xc7s25csga225-1**. Pada rute akhir yang sama, frekuensi tertinggi yang lulus analisis timing statis adalah 155 MHz, dengan sisa slack setup 0,002 ns. Pengujian fisik menggunakan [desain uji mandiri](../ZERO7_TEST/UJI_FISIK.md). Transfer SPI fisik masih perlu diverifikasi.

## Bitstream untuk desain akhir

Semua file di tabel berasal dari rute revisi 2 yang sama dan 12 berkas parameter FULL yang sama. Pilih satu bitstream sesuai tujuan. Jangan memakai bitstream dari direktori revisi sebelumnya untuk demo akhir.

| Kegunaan | Berkas | Setup | Hold | Lebar pulsa minimum, slack |
|---|---|---:|---:|---:|
| Uji awal dengan margin lebih besar | [125 MHz](fpga/reports/final_m45_d6_phys/fine/demo_125MHz.bit) | +1,550 ns | +0,050 ns | +2,633 ns |
| Konfigurasi utama RTL | [150 MHz](fpga/reports/final_m45_d6_phys/zero7_128.bit) | +0,216 ns | +0,050 ns | +2,353 ns |
| Eksperimen batas atas | [155 MHz](fpga/reports/final_m45_d6_phys/fine/fine_m62_d8.bit) | +0,002 ns | +0,050 ns | +2,246 ns |

[Laporan timing 125 MHz](fpga/reports/final_m45_d6_phys/fine/demo_timing.rpt) Â· [150 MHz](fpga/reports/final_m45_d6_phys/timing.rpt) Â· [155 MHz](fpga/reports/final_m45_d6_phys/fine/fine_timing.rpt) Â· [Sapuan PLL](fpga/reports/final_m45_d6_phys/sweep.tsv) Â· [Pengujian lebih rapat](fpga/reports/final_m45_d6_phys/fine/refine.tsv)

Pada 156,67 MHz slack setup âˆ’0,067 ns dan pada 160 MHz âˆ’0,200 ns. Keduanya gagal untuk rute ini. Menaikkan clock dari 150 ke 155 MHz hanya menghemat sekitar 40 Âµs komputasi. Margin 2 ps tidak saya rekomendasikan untuk pengujian awal. Untuk demonstrasi, mulai dengan 125 MHz dan SPI 1 MHz, kemudian verifikasi 150 MHz setelah memeriksa CRC dan mencocokkan semua piksel. [Cara pengujian](docs/REPRODUKSI.md).

## Hasil per implementasi

| Desain | Target yang lulus setelah route | LUT | FF | BRAM36 | DSP | Siklus mode 0 / mode 1 | Latensi internal mode 0 / mode 1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| FULL asli | 50 MHz | 4.769 | 2.639 | 22 | 72 | 349.023 / 377.853 | 6,980 / 7,557 ms |
| Revisi 1 | 125 MHz | 3.298 | 2.560 | 16 | 72 | 185.230 / 185.230 | 1,482 / 1,482 ms |
| **Revisi 2** | **150 MHz** | **3.232** | **3.165** | **16** | **72** | **185.231 / 185.231** | **1,235 / 1,235 ms** |

Waktu dihitung dari siklus simulasi RTL dan frekuensi yang lulus, dari piksel input terakhir diterima sampai piksel output pertama siap. Penurunan jumlah siklus pada clock sama mencapai 46,93% dan 50,98%. Dengan tambahan kenaikan clock dari 50 ke 150 MHz, latensi tersebut membaik **5,65Ã— untuk denoising dan 6,12Ã— untuk deblurring**. Waktu dari Pi sampai Pi belum diukur. Pada SPI 1, 4 dan 10 MHz, batas atas teoretis masing-masing sekitar 3,79, 14,97 dan 36,41 FPS pada inti 150 MHz. Hitungan memakai 16 paket data dan satu pembacaan status, tanpa overhead host, reset dan sela transaksi. Daya belum diukur.

![Perbandingan tiga implementasi dan dua mode](docs/evidence/hasil.png)

- [utilisasi per modul](fpga/reports/final_m45_d6_phys/hier.rpt).
- [Laporan sintesis target](fpga/reports/final_m45_d6_phys/synth_util.rpt) dan [utilisasi setelah routing](fpga/reports/final_m45_d6_phys/util.rpt). Gunakan kolom pasca-route untuk perbandingan di atas.
- [Analisis model, tiga kontribusi, dan cara meningkatkan training](docs/ALGORITMA.md) serta [perbandingan literatur](docs/prior_art.md).
- [Petunjuk membangun ulang dan menguji board](docs/REPRODUKSI.md).

## Perubahan penting

1. Statistik noise dan orientasi dihitung saat piksel masuk, dengan enam baris penundaan dan jendela 7Ã—7. Pemilihan bias dan orientasi tetap memakai kontrak matematika FULL. Satu frame tetap disimpan untuk mengubah urutan alamat setelah keputusan orientasi tersedia.
2. Mesin 8 PE Ã— 9 pengali memakai register operand, produk, pohon penjumlahan dan tag hasil. Empat bank bergilir per hidden layer mempermudah pengalamatan. Hasil ditulis langsung ke RAM staging. Ini mengurangi 6 blok BRAM dan 1.537 LUT dibanding desain asli, sambil menambah 526 FF.
3. Revisi kedua membatasi fan-out kontrol kanal dan layer, mempertahankan register bobot serta memisahkan dua tahap pemilihan skor minimum. Satu siklus tambahan memberi waktu untuk membandingkan dua pasangan skor. Kontrol RAM menggunakan reset sinkron. Tegangan konfigurasi diperjelas di XDC berdasarkan tabel koneksi ZERO7. Clock masukan tetap 20 MHz. PLL 45/6 menghasilkan 150 MHz.
4. Jumlah DSP yang dialokasikan tetap 72/80. Mesin menerbitkan 163.840 kelompok berisi 72 perkalian selama 168.833 siklus dari issue pertama sampai hasil MAC terakhir, atau 97,04%. Rasio terhadap semua 185.231 siklus setelah input terakhir adalah 88,45%. Ini menghitung operasi terjadwal termasuk padding, bukan pengukuran switching atau daya.
5. Jalur setup terlama sekarang dari sinyal pemilih kanal ke register bobot. Dari 6,357 ns delay data, 5,584 ns berasal dari routing. [Jalur kritis](fpga/reports/final_m45_d6_phys/paths.rpt) menjadi acuan jika penempatan akan dioptimalkan lagi.

## Bukti dan batas klaim

- [24 frame sintetis](docs/evidence/core.log) dan [24 kasus berbasis foto DIV2K](docs/evidence/heldout.log) menghasilkan 786.432 piksel cocok, termasuk total noise dan keempat skor arah. Pemilihan 24 kasus sengaja memasukkan hasil kualitas terburuk. Bukan 24 foto independen tambahan.
- [Simulasi SPI 1 MHz](docs/evidence/spi_500ns_core3333ps.log), [4 MHz](docs/evidence/spi_125ns_core3333ps.log), [10 MHz](docs/evidence/spi_50ns_core3333ps.log) pada clock ideal sekitar 150 MHz dan [10 MHz pada sekitar 155 MHz](docs/evidence/spi_50ns_core3226ps.log) masing-masing memakai dua frame yang sama. CRC dan pemeriksaan status lulus. [Uji driver mock](docs/evidence/host_mock.json) mencakup paket rusak. Simulasi tidak memodelkan metastabilitas atau karakteristik kelistrikan.
- [Status routing akhir](fpga/reports/final_m45_d6_phys/route.rpt) mencatat semua 8.269 net yang perlu dirutekan telah tersambung. [DRC](fpga/reports/final_m45_d6_phys/drc.rpt) tidak mencatat temuan. Peringatan sintesis 8-6014 terkait pembuangan register jendela yang tidak terpakai. [CDC](fpga/reports/final_m45_d6_phys/cdc.rpt) mencatat sinkronisasi GPIO dan reset. Tidak ada endpoint internal tanpa constraint. Empat port input dan empat output eksternal tidak memiliki delay eksternal dalam STA, termasuk jalur SPI asinkron yang dikecualikan. Karena itu, frekuensi tertinggi ini berlaku untuk timing internal hasil route, bukan jaminan clock board atau SPI fisik.
- Bobot, kuantisasi dan struktur CNN tidak dilatih ulang. Laporan [perbandingan dua mode pada input sama](docs/evidence/controlled_blur.json) menunjukkan mode 1 juga memproses blur murni. Pada noise berat, mode 0 terkadang menghasilkan PSNR lebih tinggi.

## Asal dan penggunaan

Implementasi berdasarkan [proyek EL4013 tim](https://github.com/GalihEL/EL4013-VLSI-CNN-Utama), baseline pengajaran Tugas 9, parameter awal Flowers102 dan training FULL dari [DIV2K](https://data.vision.ee.ethz.ch/cvl/DIV2K/). Pin dan clock mengacu pada [dokumen panitia ZERO7](https://www.lsi-contest.com/shiyou_1e.html). Cantumkan rujukan, kontribusi anggota dan bantuan AI dalam penulisan akademik. Gunakan hanya hw_rtl/rtl sebagai desain aktif. 
