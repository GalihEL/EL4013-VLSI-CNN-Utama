# Demo CNN Tugas 9 di PYNQ-Z1 dengan Vivado

## 1. Target demo

Kirim **64 piksel INT8** dari Jupyter ke FPGA. Jalankan **filter 0 Conv1** dengan ReLU, lalu baca **36 output INT8** dalam urutan baris. Ulangi dengan bank bobot yang lain memakai overlay yang sama. RTL menggunakan konvolusi 3×3 tanpa padding, jadi input 8×8 menghasilkan output 6×6. Referensinya adalah bagian tengah 6×6 dari output Conv1 8×8 di golden model.

Gunakan **PYNQ-Z1** dengan part **`xc7z020clg400-1`**. Mulai dari **50 MHz** untuk clock PL dan periksa timing hasil implementasi. Pilihan clock dan lebar bus di bawah ditujukan untuk demo fungsional.

```text
Jupyter → Zynq PS M_AXI_GP0 → AXI GPIO → cnn_demo_bridge → cnn_top
Jupyter ← Zynq PS M_AXI_GP0 ← AXI GPIO ← cnn_demo_bridge ← hasil dan status
```

## 2. Siapkan project dan RTL

1. Buka **Vivado → Create Project → RTL Project**. Beri nama `cnn_pynq_demo`. Pilih **Boards → PYNQ-Z1**.
2. Kalau board belum muncul, daftarkan board repository yang memuat folder `pynq-z1/1.0`. Pada workspace saat panduan ini dibuat, `../pynq-z1/1.0` di sebelah `tugas9` memuat `board.xml`, `part0_pins.xml`, dan `preset.xml`. Jalankan ini dari Tcl Console lalu buka ulang pemilihan board. Sesuaikan path jika foldernya berbeda.

   ```tcl
   set demo_board_repo {C:/Users/MSI/Documents/VLSI}
   set_param board.repoPaths [concat [get_param board.repoPaths] [list $demo_board_repo]]
   get_board_parts -quiet *pynq*
   ```

3. Ke **Add Sources → Add or Create Design Sources**. Salin tujuh sumber dari Tugas 9 ke project agar penyesuaian demo dilakukan pada salinan.

   | Sumber RTL | Fungsi |
   |---|---|
   | `cnn_top.v` | FSM, streaming piksel, dan penyimpanan output |
   | `line_buffer_3x3.v` | Jendela 3×3 |
   | `conv_pe.v`, `mac_3x3.v`, `relu_sat.v` | Datapath Conv1 |
   | `feature_map_bram.v` | Memori output |
   | `weight_rom_dual.v` | Dua bank bobot dan bias |

### Ekspor sinyal siap menerima piksel

Di salinan `cnn_top.v`, tambahkan port `output wire pix_ready` setelah `done`. Tambahkan koma setelah deklarasi `done` dan tambahkan baris ini setelah deklarasi `state`.

```verilog
assign pix_ready = (state == S_RUN);
```

Koneksi `valid_in` ke line buffer boleh tetap memakai kondisi `state == S_RUN` yang sudah ada. `busy` naik saat pemuatan bobot dimulai. `pix_ready` baru naik saat core bisa menerima piksel.

### Masukkan inisialisasi ROM

Salin empat file di bawah dari `test_vectors/`, lalu ubah ekstensi salinannya menjadi `.mem`. Tambahkan salinan ke project sebagai **Memory Initialization Files**. Di salinan `weight_rom_dual.v`, ubah blok `initial` agar merujuk nama file yang sudah ditambahkan.

```verilog
initial begin
    $readmemh("mode0_denoise_w1.mem", rom_w_mode0, 0, 71);
    $readmemh("mode1_deblur_w1.mem",  rom_w_mode1, 0, 71);
    $readmemh("mode0_denoise_b1.mem", rom_b_mode0, 0, 7);
    $readmemh("mode1_deblur_b1.mem",  rom_b_mode1, 0, 7);
end
```

Tambahkan file `.mem` sebelum sintesis. AMD mendukung `$readmemh` untuk menginisialisasi memori dan menyarankan indeks awal dan akhir yang eksplisit. [AMD UG901](https://docs.amd.com/r/en-US/ug901-vivado-synthesis/Loading-Memory-Contents-With-File-I/O-Tasks)

## 3. Tambahkan bridge untuk AXI GPIO

Buat `cnn_demo_bridge.v` sebagai **Design Source**. Register AXI GPIO menyimpan bit perintah hingga ditulis kembali, jadi bridge mengubah tepi naik `START` dan `PUSH` menjadi pulsa satu clock. Bridge menghitung piksel yang diterima dan menyimpan `done` sampai transaksi berikutnya.

```verilog
`timescale 1ns / 1ps

module cnn_demo_bridge (
    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 clk CLK" *)
    (* X_INTERFACE_PARAMETER = "XIL_INTERFACENAME clk, ASSOCIATED_RESET rst_n" *)
    input  wire        clk,
    (* X_INTERFACE_INFO = "xilinx.com:signal:reset:1.0 rst_n RST" *)
    (* X_INTERFACE_PARAMETER = "XIL_INTERFACENAME rst_n, POLARITY ACTIVE_LOW" *)
    input  wire        rst_n,
    input  wire [31:0] gpio_cmd,
    output wire [31:0] gpio_status
);
    wire core_busy;
    wire core_done;
    wire core_ready;
    wire signed [7:0] result;

    reg start_prev;
    reg push_prev;
    reg done_sticky;
    reg [6:0] accepted_pixels;
    reg [5:0] sampled_addr;

    wire start_pulse = gpio_cmd[15] && !start_prev && !core_busy;
    wire ready = core_ready && (accepted_pixels < 7'd64);
    wire push_pulse = gpio_cmd[16] && !push_prev && ready;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            start_prev      <= 1'b0;
            push_prev       <= 1'b0;
            done_sticky     <= 1'b0;
            accepted_pixels <= 7'd0;
            sampled_addr    <= 6'd0;
        end else begin
            start_prev   <= gpio_cmd[15];
            push_prev    <= gpio_cmd[16];
            sampled_addr <= gpio_cmd[13:8];

            if (start_pulse) begin
                done_sticky     <= 1'b0;
                accepted_pixels <= 7'd0;
            end else begin
                if (push_pulse)
                    accepted_pixels <= accepted_pixels + 7'd1;
                if (core_done)
                    done_sticky <= 1'b1;
            end
        end
    end

    cnn_top #(.IMG_W(8), .IMG_H(8), .ADDR_W(6), .SHIFT(7)) u_cnn (
        .clk(clk),
        .rst_n(rst_n),
        .start(start_pulse),
        .mode_sel(gpio_cmd[14]),
        .filter_sel(3'd0),
        .apply_relu(1'b1),
        .pix_valid_in(push_pulse),
        .pix_in(gpio_cmd[7:0]),
        .out_rd_addr(gpio_cmd[13:8]),
        .out_rd_data(result),
        .busy(core_busy),
        .done(core_done),
        .pix_ready(core_ready)
    );

    assign gpio_status = {
        8'd0, sampled_addr, accepted_pixels,
        done_sticky, core_busy, ready, result
    };
endmodule
```

| Offset dari AXI GPIO | Bit | Isi |
|---|---|---|
| `0x00`, tulis | `[7:0]` | Byte piksel INT8 dalam two’s complement |
| `0x00`, tulis | `[13:8]` | Alamat baca output `0–35` |
| `0x00`, tulis | `[14]` | Bank bobot `0` atau `1` |
| `0x00`, tulis | `[15]`, `[16]` | Perintah `START`, `PUSH` pada tepi naik |
| `0x08`, baca | `[7:0]` | Byte hasil |
| `0x08`, baca | `[8]`, `[9]`, `[10]` | `READY`, `BUSY`, `DONE` |
| `0x08`, baca | `[17:11]` | Jumlah piksel yang diterima `0–64` |
| `0x08`, baca | `[23:18]` | Alamat yang sudah disampling oleh pembacaan sinkron |

Offset register mengikuti **AXI GPIO dual-channel**. Alamat base IP mengikuti Address Editor dan dibaca dari metadata overlay. [AMD PG144](https://docs.amd.com/r/en-US/pg144-axi-gpio/Register-Space)

## 4. Buat Block Design di Vivado

1. Pilih **Create Block Design** dan beri nama `cnn_demo_bd`. Tambahkan **ZYNQ7 Processing System**. Jalankan **Run Block Automation**, terapkan preset PYNQ-Z1, dan buat `DDR` serta `FIXED_IO` eksternal.
2. Pada konfigurasi PS, pastikan **M_AXI_GP0** dan **FCLK_CLK0** aktif. Set frekuensi `FCLK_CLK0` ke 50 MHz.
3. Tambahkan **AXI GPIO** dan ubah nama instansinya menjadi `gpio_cnn`. Pada konfigurasi GPIO, aktifkan **Enable Dual Channel**. Set kedua channel ke **32 bit**, **Channel 1 All Outputs**, dan **Channel 2 All Inputs**. Set **Default Output Value** channel 1 ke 0.
4. Jalankan **Run Connection Automation** untuk antarmuka `S_AXI` dari `gpio_cnn`. Pilih master `M_AXI_GP0` dan clock `FCLK_CLK0`. Biarkan Vivado membuat interconnect dan **Processor System Reset**. Hubungkan bus GPIO secara internal.
5. Klik kanan kanvas → **Add Module** → pilih `cnn_demo_bridge`. Hubungkan port sesuai tabel. Jika port GPIO muncul sebagai antarmuka yang diringkas, perluas untuk melihat pin sinyalnya.

   | Sumber | Tujuan |
   |---|---|
   | PS `FCLK_CLK0` | Bridge `clk` dan domain clock AXI GPIO/interconnect |
   | Processor System Reset `peripheral_aresetn` | Bridge `rst_n` dan AXI GPIO `s_axi_aresetn` |
   | `gpio_cnn/gpio_io_o[31:0]` | Bridge `gpio_cmd[31:0]` |
   | Bridge `gpio_status[31:0]` | `gpio_cnn/gpio2_io_i[31:0]` |

6. Buka **Address Editor** dan jalankan **Assign All** jika `gpio_cnn` belum mendapat alamat. Jalankan **Validate Design**, lalu simpan.
7. Di **Sources**, klik kanan `cnn_demo_bd` → **Create HDL Wrapper** → **Let Vivado manage wrapper**. Pastikan `cnn_demo_bd_wrapper` menjadi top. [AMD UG994](https://docs.amd.com/r/en-US/ug994-vivado-ip-subsystems/Referencing-a-Module)

## 5. Generate overlay

1. Jalankan **Run Synthesis**. Periksa log untuk memastikan keempat file `.mem` terbaca dan semua sumber RTL ada dalam hierarki.
2. Jalankan **Run Implementation**. Buka **Implemented Design → Report Timing Summary** dan pastikan clock PL terdeteksi, `WNS ≥ 0` untuk setup, dan `WHS ≥ 0` untuk hold. Periksa DRC sebelum memakai bitstream.
3. Pilih **Generate Bitstream**. Ambil kedua file dari build yang sama. Lokasi tipikalnya:

   | File | Lokasi relatif dari folder project Vivado |
   |---|---|
   | Bitstream | `cnn_pynq_demo.runs/impl_1/cnn_demo_bd_wrapper.bit` |
   | Hardware handoff | `cnn_pynq_demo.gen/sources_1/bd/cnn_demo_bd/hw_handoff/cnn_demo_bd.hwh` |

4. Salin ke folder notebook di PYNQ-Z1 dan samakan basename menjadi `cnn_demo.bit` dan `cnn_demo.hwh`. Di folder yang sama, salin `test_vectors/` dari Tugas 9. Notebook memakai pasangan `*_input.hex` dan `*_conv1_out.hex` untuk masing-masing mode. [PYNQ Overlay Design](https://pynq.readthedocs.io/en/latest/overlay_design_methodology/overlay_design.html)

## 6. Uji dua mode dari Jupyter

Jalankan sel di bawah pada notebook PYNQ-Z1. Saat diuji, filter 0 mengambil 64 nilai pertama dari file golden Conv1 karena Python mengekspor feature map dalam urutan kanal, baris, lalu kolom.

```python
from pathlib import Path
from time import monotonic

from pynq import Overlay

overlay = Overlay("cnn_demo.bit")
gpio = overlay.gpio_cnn.mmio

CMD, STATUS = 0x00, 0x08
START, PUSH = 1 << 15, 1 << 16
READY, BUSY, DONE = 1 << 8, 1 << 9, 1 << 10
vectors = Path("test_vectors")

gpio.write(CMD, 0)

def wait_status(label, predicate, timeout=2.0):
    start = monotonic()
    while True:
        value = gpio.read(STATUS)
        if predicate(value):
            return value
        if monotonic() - start > timeout:
            raise TimeoutError(f"{label}, status={value:#010x}")

def pulse(word, mask):
    gpio.write(CMD, word | mask)
    gpio.write(CMD, word)

def read_hex(path):
    return [int(word, 16) for word in path.read_text().split()]

def signed8(byte):
    return byte - 256 if byte >= 128 else byte

def run_mode(mode, prefix):
    pixels = read_hex(vectors / f"{prefix}_input.hex")
    golden = read_hex(vectors / f"{prefix}_conv1_out.hex")
    assert len(pixels) == 64 and len(golden) == 8 * 64

    base = mode << 14
    wait_status("menunggu core idle", lambda status: not (status & BUSY))
    pulse(base, START)
    wait_status(
        "menunggu core siap",
        lambda status: (status & (BUSY | READY | DONE)) == (BUSY | READY),
    )

    for count, pixel in enumerate(pixels, start=1):
        wait_status("menunggu READY", lambda status: bool(status & READY))
        pulse(base | pixel, PUSH)
        wait_status(
            f"menunggu piksel {count} diterima",
            lambda status: ((status >> 11) & 0x7F) == count,
        )

    wait_status("menunggu DONE", lambda status: bool(status & DONE))
    actual = []
    for address in range(36):
        gpio.write(CMD, base | (address << 8))
        status = wait_status(
            f"menunggu data alamat {address}",
            lambda value: ((value >> 18) & 0x3F) == address,
        )
        actual.append(signed8(status & 0xFF))

    expected = [
        signed8(golden[row * 8 + col])
        for row in range(1, 7)
        for col in range(1, 7)
    ]
    differences = [
        (index, hw, ref)
        for index, (hw, ref) in enumerate(zip(actual, expected))
        if hw != ref
    ]
    assert not differences, (
        f"Mode {mode}, {len(differences)}/36 mismatch. "
        f"(alamat, FPGA, golden) = {differences[:5]}"
    )
    print(f"Mode {mode} PASS 36/36. Empat output awal {actual[:4]}")
    return actual

result0 = run_mode(0, "mode0_denoise")
result1 = run_mode(1, "mode1_deblur")
```

| Uji | Hasil yang diharapkan berdasarkan vektor Tugas 9 saat ini |
|---|---|
| Mode 0 | `PASS 36/36`, empat output awal `[0, 14, 11, 0]` |
| Mode 1 | `PASS 36/36`, empat output awal `[0, 0, 6, 23]` |
| Switching | Dua uji selesai berurutan dari satu pemanggilan `Overlay(...)` |

## Jika uji berhenti

| Gejala | Periksa |
|---|---|
| `overlay.gpio_cnn` tidak ditemukan | Nama instansi di Vivado, `overlay.ip_dict`, dan pasangan `.bit/.hwh` |
| Timeout menunggu `READY` | Arah channel GPIO, clock PS, reset bridge, dan koneksi `START` |
| Jumlah piksel berhenti di bawah 64 | Koneksi `PUSH`, `pix_ready`, dan acknowledgement pada status `[17:11]` |
| `DONE` tidak muncul setelah 64 piksel | Cek FSM dan `pe_valid` dengan simulasi atau ILA. Core menunggu 36 penulisan |
| `DONE` muncul, tetapi nilainya meleset | Nama dan isi ROM `.mem`, mode/input yang dipasangkan, filter 0, serta crop interior `[1:7, 1:7]` |

Untuk laporan demo, simpan screenshot Block Design, **Timing Summary**, **Utilization Report**, dan hasil **36/36 untuk setiap mode**. Sel Jupyter menghasilkan 36/36 untuk setiap mode pada uji lokal dengan simulasi MMIO dan perhitungan Conv1 independen. Sintesis Vivado dan pengujian di board masih perlu dijalankan.

