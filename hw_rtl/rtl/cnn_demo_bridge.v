
`timescale 1ns / 1ps

module cnn_demo_bridge (

    // =====================================
    // Clock dan Reset
    // =====================================

    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 clk CLK" *)
    (* X_INTERFACE_PARAMETER = "XIL_INTERFACENAME clk, ASSOCIATED_RESET rst_n" *)
    input wire clk,

    (* X_INTERFACE_INFO = "xilinx.com:signal:reset:1.0 rst_n RST" *)
    (* X_INTERFACE_PARAMETER = "XIL_INTERFACENAME rst_n, POLARITY ACTIVE_LOW" *)
    input wire rst_n,

    // =====================================
    // Antarmuka AXI GPIO
    // =====================================

    input  wire [31:0] gpio_cmd,
    output wire [31:0] gpio_status

);

    // =====================================
    // Sinyal CNN Internal
    // =====================================

    wire core_busy;
    wire core_done;
    wire core_ready;

    wire signed [7:0] result;

    // =====================================
    // Register Bridge
    // =====================================

    reg start_prev;
    reg push_prev;
    reg done_sticky;

    reg [6:0] accepted_pixels;
    reg [5:0] sampled_addr;

    // =====================================
    // Command Decoder
    // =====================================

    // Start hanya aktif selama satu clock
    // ketika GPIO bit 15 berubah dari 0 ke 1.

    wire start_pulse =
        gpio_cmd[15] &&
        !start_prev &&
        !core_busy;

    // CNN boleh menerima piksel selama
    // sedang RUN dan belum menerima 64 piksel.

    wire ready =
        core_ready &&
        (accepted_pixels < 7'd64);

    // Push hanya aktif selama satu clock
    // ketika GPIO bit 16 berubah dari 0 ke 1.

    wire push_pulse =
        gpio_cmd[16] &&
        !push_prev &&
        ready;

    // =====================================
    // Bridge Controller
    // =====================================

    always @(posedge clk or negedge rst_n) begin

        if (!rst_n) begin

            start_prev      <= 1'b0;
            push_prev       <= 1'b0;
            done_sticky     <= 1'b0;

            accepted_pixels <= 7'd0;
            sampled_addr    <= 6'd0;

        end

        else begin

            // Menyimpan nilai sebelumnya
            // untuk mendeteksi rising edge.

            start_prev <= gpio_cmd[15];
            push_prev  <= gpio_cmd[16];

            // Menyimpan alamat pembacaan BRAM.
            sampled_addr <= gpio_cmd[13:8];

            // Mulai pemrosesan baru.
            if (start_pulse) begin

                done_sticky     <= 1'b0;
                accepted_pixels <= 7'd0;

            end

            else begin

                // Menghitung piksel yang diterima.
                if (push_pulse)
                    accepted_pixels <= accepted_pixels + 7'd1;

                // Menahan indikator selesai sampai
                // proses berikutnya dimulai.
                if (core_done)
                    done_sticky <= 1'b1;

            end

        end

    end

    // =====================================
    // CNN Accelerator
    // =====================================

    cnn_top #(
        .IMG_W(8),
        .IMG_H(8),
        .ADDR_W(6),
        .SHIFT(7)
    ) u_cnn (

        .clk(clk),
        .rst_n(rst_n),

        .start(start_pulse),

        // 0 = Denoising
        // 1 = Deblurring
        .mode_sel(gpio_cmd[14]),

        // Prototipe hanya menggunakan Conv1
        .filter_sel(3'd0),
        .apply_relu(1'b1),

        // Streaming input
        .pix_valid_in(push_pulse),
        .pix_in(gpio_cmd[7:0]),

        // Pembacaan output BRAM
        .out_rd_addr(gpio_cmd[13:8]),
        .out_rd_data(result),

        // Status CNN
        .busy(core_busy),
        .done(core_done),
        .pix_ready(core_ready)

    );

    // =====================================
    // Status Encoder
    // =====================================

    assign gpio_status = {

        8'd0,              // [31:24] Reserved
        sampled_addr,      // [23:18] Read address
        accepted_pixels,   // [17:11] Pixel count

        done_sticky,       // [10] Done
        core_busy,         // [9] Busy
        ready,             // [8] Ready

        result             // [7:0] Output pixel

    };

endmodule