`timescale 1ns / 1ps

module tb_cnn_top;

    localparam IMG_W = 8;
    localparam IMG_H = 8;
    localparam ADDR_W = 12;

    reg clk = 0;
    reg rst_n = 0;
    reg start = 0;
    reg mode_sel = 0;
    reg apply_relu = 1;
    reg pix_valid_in = 0;

    reg [2:0] filter_sel = 0;
    reg signed [7:0] pix_in = 0;
    reg [ADDR_W-1:0] out_rd_addr = 0;

    wire signed [7:0] out_rd_data;
    wire busy;
    wire done;
    wire pix_ready;

    // Input dan golden model
    reg [7:0] img_mem [0:63];
    reg [7:0] golden_mem [0:511];

    // Device Under Test
    cnn_top #(
        .IMG_W(IMG_W),
        .IMG_H(IMG_H),
        .ADDR_W(ADDR_W),
        .SHIFT(7)
    ) uut (
        .clk(clk),
        .rst_n(rst_n),
        .start(start),
        .mode_sel(mode_sel),
        .filter_sel(filter_sel),
        .apply_relu(apply_relu),

        .pix_valid_in(pix_valid_in),
        .pix_in(pix_in),

        .out_rd_addr(out_rd_addr),
        .out_rd_data(out_rd_data),

        .busy(busy),
        .done(done),
        .pix_ready(pix_ready)
    );

    // Clock 100 MHz
    always #5 clk = ~clk;

    // ==========================================
    // TASK: MENJALANKAN SATU MODE CNN
    // ==========================================

    task run_inference;
        input m_sel;

        integer i;
        integer row;
        integer col;
        integer golden_addr;
        integer mismatch;

        reg signed [7:0] expected;

        begin
            mismatch = 0;

            // Memuat input dan golden model
            if (m_sel == 0) begin
                $readmemh(
                    "test_vectors/mode0_denoise_input.mem",
                    img_mem
                );

                $readmemh(
                    "test_vectors/mode0_denoise_conv1_out.mem",
                    golden_mem
                );
            end else begin
                $readmemh(
                    "test_vectors/mode1_deblur_input.mem",
                    img_mem
                );

                $readmemh(
                    "test_vectors/mode1_deblur_conv1_out.mem",
                    golden_mem
                );
            end

            $display("");
            $display("====================================");
            $display("MENJALANKAN CNN MODE %0d", m_sel);
            $display("====================================");

            // Memulai inference
            @(negedge clk);
            mode_sel = m_sel;
            filter_sel = 3'd0;
            start = 1'b1;

            @(negedge clk);
            start = 1'b0;

            // Tunggu core siap menerima pixel
            wait(pix_ready === 1'b1);

            $display("[INFO] Core siap menerima pixel");

            // Mengirim 64 pixel
            for (i = 0; i < 64; i = i + 1) begin
                @(negedge clk);
                pix_valid_in = 1'b1;
                pix_in = img_mem[i];
            end

            @(negedge clk);
            pix_valid_in = 1'b0;

            // Tunggu pemrosesan selesai
            wait(done === 1'b1);

            $display("[INFO] Inference selesai");
            $display("[INFO] Memeriksa 36 output...");

            // ==================================
            // VERIFIKASI OUTPUT 6x6
            // ==================================

            for (i = 0; i < 36; i = i + 1) begin

                row = i / 6;
                col = i % 6;

                // Golden model memakai same padding.
                // RTL menghasilkan valid convolution.
                // Maka bandingkan bagian tengah 6x6.
                golden_addr = ((row + 1) * 8) + (col + 1);

                @(negedge clk);
                out_rd_addr = i;

                // BRAM menggunakan synchronous read
                @(posedge clk);
                #1;

                expected = $signed(golden_mem[golden_addr]);

                if (out_rd_data !== expected) begin
                    mismatch = mismatch + 1;

                    $display(
                        "[FAIL] Mode=%0d Addr=%0d RTL=%0d Golden=%0d",
                        m_sel,
                        i,
                        out_rd_data,
                        expected
                    );
                end
            end

            // ==================================
            // HASIL VERIFIKASI
            // ==================================

            if (mismatch == 0) begin
                $display(
                    "[PASS] MODE %0d: 36/36 OUTPUT COCOK",
                    m_sel
                );
            end else begin
                $display(
                    "[FAIL] MODE %0d: %0d/36 MISMATCH",
                    m_sel,
                    mismatch
                );

                $fatal(1, "Verifikasi output CNN gagal");
            end

        end
    endtask

    // ==========================================
    // MAIN TEST
    // ==========================================

    initial begin

        $dumpfile("tb_cnn_top.vcd");
        $dumpvars(0, tb_cnn_top);

        #20;
        rst_n = 1'b1;

        // Mode 0 - Denoising
        run_inference(1'b0);

        #30;

        // Mode 1 - Deblurring
        // Tanpa reset atau reload bitstream
        run_inference(1'b1);

        #30;

        $display("");
        $display("====================================");
        $display("FULL DUAL-MODE CNN TEST PASSED");
        $display("====================================");

        $finish;
    end

    // Timeout protection
    initial begin
        #50000;
        $fatal(1, "Simulation timeout");
    end

endmodule
