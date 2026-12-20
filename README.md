# ZERO7 | Restorasi citra 128 × 128

Proyek EL4013 VLSI untuk [LSI Design Contest 2027, Class 2 Level 3](https://www.lsi-contest.com/shiyou_1e.html). FPGA Spartan-7 XC7S25CSGA225-1 menjalankan CNN residual INT8 dengan tiga konvolusi 3 × 3 dan kanal 1 → 8 → 8 → 1. Mode 0 mengurangi noise. Mode 1 menangani motion blur dengan atau tanpa noise.

**Mulai demo SPI pada clock inti 125 MHz dan SCLK 1 MHz.** Uji mandiri pada ZERO7 fisik lulus di 100, 125 dan 150 MHz. Uji transfer gambar dari Pico H ke FPGA fisik masih belum dilakukan.

![Peta aliran gambar ZERO7](ZERO7_PETA/docs/evidence/screen0.png)

## Mulai dari sini

| Tujuan | Berkas |
|---|---|
| Memahami blok dari SPI sampai DSP | [Peta interaktif](ZERO7_PETA/Peta_ZERO7.html) · [Cara membuka checkpoint Vivado](ZERO7_PETA/README.md) |
| Menelusuri perhitungan piksel | [Tutorial FULL](zero7_full_piksel.html) · [Algoritma dan pengujian kualitas](ZERO7_128_OPT/docs/ALGORITMA.md) |
| Memuat uji mandiri tanpa Pico | [Wiring HS3](ZERO7_TEST/README.md) · [Skrip dan prosedur](ZERO7_TEST/UJI_FISIK.md) · [Grafik JTAG](ZERO7_TEST/docs/evidence/ZERO7_uji_fisik.html) |
| Mengirim gambar dengan Pico H | [Panduan bagian C](ZERO7_TEST/README.md#c-opsional-kirim-dan-baca-gambar-dengan-raspberry-pi-pico-h) · [Bitstream SPI 125 MHz](ZERO7_TEST/pico/spi_125MHz.bit) |
| Melihat desain utama | [RTL](ZERO7_128_OPT/hw_rtl/rtl) · [Testbench](ZERO7_128_OPT/hw_rtl/tb) · [Bobot FULL](ZERO7_128_OPT/weights) · [Reproduksi](ZERO7_128_OPT/docs/REPRODUKSI.md) |
| Melatih ulang | [Notebook Colab](ZERO7_128.ipynb) · [Kode pelatihan](ZERO7_128_OPT/sw/train.py) |

Unduh repository melalui **Code → Download ZIP**, ekstrak, lalu buka HTML secara lokal. Notebook memakai profil FULL dengan batch 24 dan 12.000 langkah. Profil VERIFY di notebook menggunakan bobot pilot yang tertanam untuk pemeriksaan awal. Untuk mereproduksi hasil implementasi akhir, pakai bobot di ZERO7_128_OPT dan skrip verifikasi di bawah.

## Bukti pengujian

| Clock inti nominal | Setup uji mandiri | Hasil JTAG pada board | Setup SPI setelah routing | Hold SPI |
|---|---:|---|---:|---:|
| 100 MHz | +1,250 ns | PASS · 422 sampel | +3,550 ns | +0,050 ns |
| 125 MHz | +1,337 ns | PASS · 407 sampel | +1,550 ns | +0,050 ns |
| 150 MHz | +0,003 ns | PASS · 411 sampel | +0,216 ns | +0,050 ns |

Setiap uji mandiri memeriksa dua citra sintetis dengan total 32.768 piksel di FPGA. JTAG SAMPLE merekam keluaran D5 dan D6 selama sekitar 12 detik per konfigurasi. [Data mentah dan ringkasan](ZERO7_TEST/docs/evidence) tersedia untuk diperiksa. Durasi ini belum membuktikan ketahanan jangka panjang atau Fmax absolut. Uji mandiri 125 dan 150 MHz memiliki peringatan PLBUFGOPT-1 terkait buffer clock berantai. Implementasi 100 MHz memakai routing berbeda.

Desain SPI memakai 3.232 LUT, 3.165 FF, 16 BRAM36 dan 72 DSP. [Hierarki Vivado](ZERO7_PETA/fpga/reports/hier.rpt) dan [sapuan PLL](ZERO7_128_OPT/fpga/reports/final_m45_d6_phys/sweep.tsv) menunjukkan hasil pada satu routing. Pemeriksaan timing internal tidak mencakup delay eksternal SPI. Latensi dari piksel masuk terakhir sampai hasil pertama adalah 185.231 siklus dalam simulasi, sekitar 1,482 ms pada 125 MHz. Transfer SPI 1 MHz untuk data dan status memerlukan sedikitnya 262,32 ms, di luar jeda dan overhead host.

## Verifikasi luring

Jalankan dari akar repository dengan Python 3.11 atau lebih baru.

~~~bash
python verify_release.py
~~~

Pemeriksaan ini memvalidasi bobot, data simulasi, hash bitstream dan rekaman JTAG yang disimpan. Perintah ini tidak memprogram board. Untuk membangun ulang, ikuti panduan masing-masing folder. Desain SPI dan uji mandiri mempunyai top module berbeda dan harus dibangun secara terpisah.

## Referensi dan kontribusi

Pengembangan melanjutkan proyek tim EL4013 dan latihan Tugas 9. Pelatihan menggunakan [DIV2K](https://data.vision.ee.ethz.ch/cvl/DIV2K/) dan inisialisasi dari eksperimen Flowers102. Lihat [kajian literatur](ZERO7_128_OPT/docs/prior_art.md) untuk dasar algoritma. Pin dan target mengikuti dokumen panitia. AI membantu pengembangan kode, analisis, dokumentasi dan otomasi pengujian. Tim bertanggung jawab atas verifikasi dan pelaporan hasil.

Nama host dan jalur pengguna pada laporan teks disamarkan untuk publikasi. Hash berkas publik yang terpengaruh dihitung ulang. Ringkasan JTAG memakai penanda log tanpa nomor seri. Hash log asli tetap disimpan sebagai referensi.
