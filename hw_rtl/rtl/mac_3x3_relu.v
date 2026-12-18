`timescale 1ns / 1ps

module mac_3x3_relu #(
    parameter SHIFT = 7
)(
    input  wire        clk,
    input  wire        rst_n,
    input  wire        valid_in,
    input  wire        apply_relu, // 1 = Conv1/Conv2 (ReLU), 0 = Conv3 (Output)

    // 9 piksel jendela 3x3 (signed INT8)
    input  wire signed [7:0] p0, p1, p2,
    input  wire signed [7:0] p3, p4, p5,
    input  wire signed [7:0] p6, p7, p8,

    // 9 bobot kernel 3x3 (signed INT8)
    input  wire signed [7:0] w0, w1, w2,
    input  wire signed [7:0] w3, w4, w5,
    input  wire signed [7:0] w6, w7, w8,

    // Bias (signed INT32)
    input  wire signed [31:0] bias,

    // Output (signed INT8)
    output reg  signed [7:0]  out_data,
    output reg                valid_out
);

    // Stage 1: 9 Perkalian paralel (16-bit signed)
    wire signed [15:0] m0 = p0 * w0;
    wire signed [15:0] m1 = p1 * w1;
    wire signed [15:0] m2 = p2 * w2;
    wire signed [15:0] m3 = p3 * w3;
    wire signed [15:0] m4 = p4 * w4;
    wire signed [15:0] m5 = p5 * w5;
    wire signed [15:0] m6 = p6 * w6;
    wire signed [15:0] m7 = p7 * w7;
    wire signed [15:0] m8 = p8 * w8;

    // Stage 2: Adder Tree + Bias (32-bit signed)
    wire signed [31:0] acc = bias + m0 + m1 + m2 + m3 + m4 + m5 + m6 + m7 + m8;

    // Stage 3: Arithmetic Right Shift (>>> 7)
    wire signed [31:0] scaled = acc >>> SHIFT;

    // Stage 4: ReLU & Saturasi ke INT8
    reg signed [7:0] act_val;
    always @(*) begin
        if (apply_relu) begin
            if (scaled < 0)        act_val = 8'sd0;
            else if (scaled > 127) act_val = 8'sd127;
            else                   act_val = scaled[7:0];
        end else begin
            if (scaled < -128)     act_val = -8'sd128;
            else if (scaled > 127) act_val = 8'sd127;
            else                   act_val = scaled[7:0];
        end
    end

    // Output Register (1 clock latency)
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            out_data  <= 8'sd0;
            valid_out <= 1'b0;
        end else begin
            valid_out <= valid_in;
            if (valid_in)
                out_data <= act_val;
        end
    end

endmodule