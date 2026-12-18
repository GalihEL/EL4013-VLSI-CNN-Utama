`timescale 1ns / 1ps

module weight_rom_dual (
    input  wire               clk,
    input  wire               mode_sel,    // 0 = Denoising, 1 = Deblurring
    input  wire [6:0]         w_addr,      // 0..71 (8 filter x 9 bobot Conv1)
    input  wire [2:0]         b_addr,      // 0..7  (8 bias Conv1)
    output reg  signed [7:0]  weight_out,
    output reg  signed [31:0] bias_out
);

    // Memori Bobot (INT8)
    reg [7:0]  rom_w_mode0 [0:71];
    reg [7:0]  rom_w_mode1 [0:71];

    // Memori Bias (INT32)
    reg [31:0] rom_b_mode0 [0:7];
    reg [31:0] rom_b_mode1 [0:7];

    initial begin
        $readmemh("test_vectors/mode0_denoise_w1.mem", rom_w_mode0);
        $readmemh("test_vectors/mode1_deblur_w1.mem",  rom_w_mode1);
        $readmemh("test_vectors/mode0_denoise_b1.mem", rom_b_mode0);
        $readmemh("test_vectors/mode1_deblur_b1.mem",  rom_b_mode1);
    end

    always @(posedge clk) begin
        if (mode_sel == 1'b0) begin
            weight_out <= rom_w_mode0[w_addr];
            bias_out   <= rom_b_mode0[b_addr];
        end else begin
            weight_out <= rom_w_mode1[w_addr];
            bias_out   <= rom_b_mode1[b_addr];
        end
    end

endmodule