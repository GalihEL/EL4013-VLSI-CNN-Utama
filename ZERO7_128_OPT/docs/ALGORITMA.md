# Mengapa dua mode dipertahankan

**Mode 0** memperbaiki gambar dengan noise. **Mode 1** memperbaiki motion blur, dengan tingkat noise mulai nol. Pada model y = k ∗ x + n, denoising memakai k berupa impuls, deblurring murni memakai n = 0, dan kasus gabungan memiliki keduanya. Penajaman dapat ikut memperbesar noise. Karena itu pelatihan mode 1 mengikutsertakan noise, dengan peluang 22% menghasilkan blur tanpa noise tambahan. Kedua mode tetap dipilih pengguna. Hanya indeks bias dan orientasi yang ditentukan perangkat keras.

## Uji peran masing-masing mode

Saya menjalankan **kedua bank FULL pada byte yang sama**. Eksperimen pertama mengulang 760 pasangan dari laporan Colab dan memeriksa hash hasil mode asal. Pada noise saja σ5, mode 0 mencapai 35,83 dB dan mode 1 mencapai 32,26 dB. Pada blur 25° tanpa noise, mode 0 mencapai 30,07 dB dan mode 1 mencapai 32,00 dB. [Semua hasil per kondisi](evidence/modes.json) dan [CSV per gambar](evidence/modes.csv).

Pada pengujian kedua, panjang blur dipertahankan lima piksel, campuran Gaussian 20%, dengan sudut 0°, 25°, 45°, 65°, 90°, 115°, 135° dan 155°. Sebanyak 76 gambar × 8 sudut × 4 tingkat noise menghasilkan 2.432 input. Foto, sudut dan realisasi noise dipasangkan. Sebagian input sudah ada pada pengujian sebelumnya. Tidak ada penjumlahan kedua ukuran sampel sebagai bukti independen.

| Noise | PSNR input | Mode 0 | Mode 1 | Δ mode 1 terhadap 0 | Tambahan dari pemilihan arah |
|---|---:|---:|---:|---:|---:|
| σ0 | 30,12 | 30,10 | 31,68 | +1,58 | +0,273 |
| σ5 | 27,96 | 28,71 | 29,96 | +1,25 | +0,107 |
| σ15 | 23,13 | 27,08 | 27,65 | +0,57 | +0,014 |
| σ25 | 19,78 | 26,12 | 25,97 | −0,16 | +0,005 |

Nilai dalam dB. Kolom terakhir memakai mode 1 dengan bobot sama dan orientasi otomatis aktif atau dimatikan. [Rekap dan interval bootstrap](evidence/controlled_blur.json) memakai 5.000 pengambilan ulang per citra setelah rata-rata delapan sudut. [CSV](evidence/controlled_blur.csv) memuat data sumber. Pada σ25 interval selisih mode 1 terhadap mode 0 sekitar −0,30 sampai −0,03 dB. Pada σ15 dan σ25, interval pengaruh arah mencakup nol. Jangan menyatakan estimator arah selalu membantu. Besaran σ di sini ditentukan saat membuat data uji. Indeks RTL 0–7 bukan nilai σ yang diketahui.

## Tiga kontribusi yang layak dibahas

1. **Bias adaptif pada mesin bersama.** Dua set 720 bobot INT8 digunakan bersama oleh delapan kelompok bias dalam masing-masing mode. Dua mode menyimpan total 2.528 byte parameter. Pada kondisi panjang 5, sudut 115°, σ15, [kontrol dengan bias konstan](evidence/quality.json) menghasilkan 20,84 dB dan mode 1 adaptif 27,59 dB. Ini efek mengubah kondisi pada model yang sama. Untuk menilai metode training secara adil, latih juga kontrol satu bias dengan anggaran yang sama.
2. **Estimasi orientasi dan noise selama input.** Jendela bergeser 7×7 menyediakan empat selisih Laplacian serta filter beda kedua 3×3 pada 961 posisi. Nilai absolut respons noise dibatasi 381, lalu dijumlahkan. Empat biaya arah dan jumlah noise diperiksa langsung terhadap Python. Dua bit orientasi membalik atau mentransposisi alamat RAM, sehingga hanya satu orientasi yang melewati CNN. Gagasan penyusun telah diteliti, antara lain [Immerkær](https://doi.org/10.1006/cviu.1996.0060) tentang estimasi noise dan [Cohen & Welling](https://proceedings.mlr.press/v48/cohenc16.html) tentang transformasi filter. Kontribusi di sini ialah implementasi dan pengukuran kombinasi pada ZERO7.
3. **Penggunaan ulang mesin 8 × 9 DSP.** Lapisan pertama memakai sembilan tap untuk masing-masing dari delapan keluaran. Lapisan kedua memakai seluruh 72 pengali untuk satu kanal keluar tiap siklus, delapan siklus per posisi. Lapisan ketiga menggabungkan delapan kanal menjadi koreksi. Pemrosesan berjalan per baris dalam urutan L1(r), L2(r−1), L3(r−2). Empat bank berputar per hidden layer menyederhanakan alamat. Mesin mengosongkan pipeline pada akhir tiap baris. Hasil akhir ditulis langsung ke buffer staging yang sebelumnya dipakai input.

## Mengapa 72 dari 80 DSP?

Delapan DSP tersisa tidak cukup untuk membentuk PE identik kesembilan. Lebar delapan kanal juga tidak terbagi rata menjadi sembilan. Menjadwalkan 80 DSP memungkinkan dengan organisasi operasi lain, namun perlu pengemasan ulang data dan jalur reduksi berbeda. Pada 11.796.480 MAC per frame, batas ideal tanpa overhead adalah 163.840 siklus dengan 72 DSP dan 147.456 dengan 80 DSP. Bahkan mesin 80 DSP ideal mengurangi jumlah siklus perkalian minimum sebesar 10%. Pada topologi ini, mengurangi jeda eksekusi dan waktu pemindahan data memberi hasil lebih besar tanpa mengubah bobot.

Dari 168.833 siklus mulai operasi MAC pertama sampai hasil terakhir, 163.840 siklus menerima satu kelompok 72 perkalian. Rasio ini 97,04%. Ini rasio penerbitan operasi nominal, termasuk padding dan bobot nol. Angka itu tidak mengukur daya, persentase switching setiap DSP, atau keterisian selama transfer SPI. Frekuensi lebih tinggi bisa meningkatkan konsumsi daya. Tidak ada klaim efisiensi energi tanpa pengukuran daya.

## Cara memaksimalkan kualitas selanjutnya

- Pertahankan bobot FULL sebagai acuan. [Checkpoint](evidence/training.json) dipilih pada langkah 7.800 dan 9.600 dari 12.000 berdasarkan validasi INT8 selama QAT. Optimasi RTL tidak memerlukan training ulang.
- Gunakan data validasi yang seimbang menurut mode dan jenis gangguan. Pantau PSNR, SSIM, persentase gambar yang makin buruk dan waktu inferensi. Catat metrik blur murni dan gabungan terpisah agar satu kelompok tidak menutupi kelompok lain.
- Bandingkan kontrol khusus blur murni terhadap mode 1 saat ini dengan seed, jumlah langkah dan jumlah crop sama. Tambahkan contoh bertekstur pada σ rendah dan lebih banyak campuran dengan σ15–25. Uji estimasi tingkat gangguan yang kurang peka terhadap detail tekstur. Jangan memilih parameter dari 76 ID pengujian ini.
- Gunakan checkpoint validasi terbaik serta penghentian dini setelah beberapa evaluasi tanpa perbaikan. Ulangi dengan beberapa seed. Konfirmasi pada adegan kamera baru, termasuk blur nonseragam. Seluruh akurasi yang disajikan sekarang menggunakan degradasi sintetis pada foto DIV2K.

Panduan untuk menjelaskan hasil kepada dosen dapat dimulai dengan pertanyaan ini. Berapa besar waktu komputasi yang dapat dihemat lewat penjadwalan data tanpa mengubah hasil satu piksel pun? Pisahkan jawaban ini dari pertanyaan tentang perbaikan PSNR melalui training.
