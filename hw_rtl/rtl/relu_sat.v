`timescale 1ns / 1ps
module relu_sat #(
    parameter SHIFT = 7
)(
    input  wire signed [31:0] acc_in,
    input  wire               apply_relu, // 1: ReLU (0..127), 0: Linear (-128..127)
    output reg  signed [7:0]  data_out
);
    wire signed [31:0] scaled = acc_in >>> SHIFT;

    always @(*) begin
        if (apply_relu) begin
            if (scaled < 0)        data_out = 8'sd0;
            else if (scaled > 127) data_out = 8'sd127;
            else                   data_out = scaled[7:0];
        end else begin
            if (scaled < -128)     data_out = -8'sd128;
            else if (scaled > 127) data_out = 8'sd127;
            else                   data_out = scaled[7:0];
        end
    end
endmodule