`timescale 1ns / 1ps

module tb_memory_blocks;
    localparam IMG_W = 8;
    localparam IMG_H = 8;

    reg clk = 0;
    reg rst_n = 0;

    // Sinyal Weight ROM
    reg               mode_sel = 0;
    reg  [6:0]        w_addr = 0;
    reg  [2:0]        b_addr = 0;
    wire signed [7:0]  weight_out;
    wire signed [31:0] bias_out;

    // Sinyal Line Buffer
    reg               valid_in = 0;
    reg  signed [7:0] pixel_in = 0;
    wire signed [7:0] w00, w01, w02, w10, w11, w12, w20, w21, w22;
    wire              window_valid;

    // Memori acuan (Golden Reference)
    reg [7:0]  ref_img [0:IMG_W*IMG_H-1];
    reg [7:0]  ref_w0  [0:71];
    reg [7:0]  ref_w1  [0:71];
    reg [31:0] ref_b0  [0:7];
    reg [31:0] ref_b1  [0:7];

    // Instansiasi DUT
    weight_rom_dual u_wrom (
        .clk(clk), .mode_sel(mode_sel),
        .w_addr(w_addr), .b_addr(b_addr),
        .weight_out(weight_out), .bias_out(bias_out)
    );

    line_buffer_3x3 #(.IMG_W(IMG_W), .IMG_H(IMG_H)) u_lb (
        .clk(clk), .rst_n(rst_n), .valid_in(valid_in), .pixel_in(pixel_in),
        .w00(w00), .w01(w01), .w02(w02),
        .w10(w10), .w11(w11), .w12(w12),
        .w20(w20), .w21(w21), .w22(w22),
        .window_valid(window_valid)
    );

    always #5 clk = ~clk; // 100 MHz

    integer i, r, c;
    integer rom_err = 0;
    integer lb_pass = 0;
    integer lb_err  = 0;

    reg signed [7:0]  exp_w00, exp_w01, exp_w02;
    reg signed [7:0]  exp_w10, exp_w11, exp_w12;
    reg signed [7:0]  exp_w20, exp_w21, exp_w22;

    initial begin
        $dumpfile("tb_memory_blocks.vcd");
        $dumpvars(0, tb_memory_blocks);

        // Muat file test vector dari golden_model.py
        $readmemh("test_vectors/mode0_denoise_input.hex", ref_img);
        $readmemh("test_vectors/mode0_denoise_w1.hex",    ref_w0);
        $readmemh("test_vectors/mode1_deblur_w1.hex",     ref_w1);
        $readmemh("test_vectors/mode0_denoise_b1.hex",    ref_b0);
        $readmemh("test_vectors/mode1_deblur_b1.hex",     ref_b1);

        for (i = 0; i < IMG_W * IMG_H; i = i + 1) begin
            if ((^ref_img[i]) === 1'bx)
                $fatal(1, "[FAIL] fixture test_vectors/mode0_denoise_input.hex index %0d contains X/Z stimulus", i);
        end
        for (i = 0; i < 72; i = i + 1) begin
            if ((^ref_w0[i]) === 1'bx)
                $fatal(1, "[FAIL] fixture test_vectors/mode0_denoise_w1.hex index %0d contains X/Z stimulus", i);
            if ((^ref_w1[i]) === 1'bx)
                $fatal(1, "[FAIL] fixture test_vectors/mode1_deblur_w1.hex index %0d contains X/Z stimulus", i);
        end
        for (i = 0; i < 8; i = i + 1) begin
            if ((^ref_b0[i]) === 1'bx)
                $fatal(1, "[FAIL] fixture test_vectors/mode0_denoise_b1.hex index %0d contains X/Z stimulus", i);
            if ((^ref_b1[i]) === 1'bx)
                $fatal(1, "[FAIL] fixture test_vectors/mode1_deblur_b1.hex index %0d contains X/Z stimulus", i);
        end

        #15 rst_n = 1;

        // =====================================================================
        // TEST 1: DUAL-MODE WEIGHT & BIAS ROM (Mode 0 vs Mode 1)
        // =====================================================================
        $display("\n=== TEST 1: DUAL-MODE WEIGHT & BIAS ROM ===");
        for (i = 0; i < 72; i = i + 1) begin
            // Cek Mode 0 (Denoising)
            @(negedge clk); mode_sel = 0; w_addr = i[6:0]; b_addr = i[2:0];
            @(posedge clk); #1;
            if (weight_out !== $signed(ref_w0[i]) || bias_out !== $signed(ref_b0[i % 8])) begin
                $display("[FAIL] ROM Mode 0 idx %0d", i);
                rom_err = rom_err + 1;
            end

            // Cek Mode 1 (Deblurring)
            @(negedge clk); mode_sel = 1; w_addr = i[6:0]; b_addr = i[2:0];
            @(posedge clk); #1;
            if (weight_out !== $signed(ref_w1[i]) || bias_out !== $signed(ref_b1[i % 8])) begin
                $display("[FAIL] ROM Mode 1 idx %0d", i);
                rom_err = rom_err + 1;
            end
        end
        if (rom_err == 0)
            $display("[PASS] Dual-Mode Weight & Bias ROM: 144/144 akses (Mode 0 & 1) COCOK!");
        else
            $display("[FAIL] Dual-Mode ROM terdapat %0d error.", rom_err);

        // =====================================================================
        // TEST 2: LINE BUFFER 3x3 (Streaming 8x8 -> 36 jendela valid)
        // =====================================================================
        $display("\n=== TEST 2: LINE BUFFER 3x3 (8x8 STREAMING) ===");
        for (r = 0; r < IMG_H; r = r + 1) begin
            for (c = 0; c < IMG_W; c = c + 1) begin
                @(negedge clk);
                valid_in = 1'b1;
                pixel_in = ref_img[r * IMG_W + c];

                @(posedge clk); #1;

                if (r >= 2 && c >= 2) begin
                    exp_w00 = ref_img[(r-2)*IMG_W + (c-2)];
                    exp_w01 = ref_img[(r-2)*IMG_W + (c-1)];
                    exp_w02 = ref_img[(r-2)*IMG_W + (c)];
                    exp_w10 = ref_img[(r-1)*IMG_W + (c-2)];
                    exp_w11 = ref_img[(r-1)*IMG_W + (c-1)];
                    exp_w12 = ref_img[(r-1)*IMG_W + (c)];
                    exp_w20 = ref_img[(r)*IMG_W   + (c-2)];
                    exp_w21 = ref_img[(r)*IMG_W   + (c-1)];
                    exp_w22 = ref_img[(r)*IMG_W   + (c)];

                    if (window_valid === 1'b1 &&
                        w00 === exp_w00 && w01 === exp_w01 && w02 === exp_w02 &&
                        w10 === exp_w10 && w11 === exp_w11 && w12 === exp_w12 &&
                        w20 === exp_w20 && w21 === exp_w21 && w22 === exp_w22) begin
                        lb_pass = lb_pass + 1;
                    end else begin
                        $display("[FAIL] Window (%0d,%0d) mismatch! valid=%b", r, c, window_valid);
                        lb_err = lb_err + 1;
                    end
                end else begin
                    if (window_valid !== 1'b0) begin
                        $display("[FAIL] window_valid seharusnya 0 di (%0d,%0d)", r, c);
                        lb_err = lb_err + 1;
                    end
                end
            end
        end

        @(negedge clk); valid_in = 1'b0;
        #20;

        if (lb_err == 0 && lb_pass == 36)
            $display("[PASS] Line Buffer 3x3: 36/36 jendela valid COCOK 100%%!");
        else
            $display("[FAIL] Line Buffer 3x3: pass=%0d, err=%0d", lb_pass, lb_err);

        $display("\n=== SIMULASI SELESAI ===\n");
        $finish;
    end
endmodule