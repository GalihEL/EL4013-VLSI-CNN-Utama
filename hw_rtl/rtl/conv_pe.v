`timescale 1ns / 1ps
module conv_pe #(
    parameter SHIFT = 7
)(
    input  wire               clk,
    input  wire               rst_n,
    input  wire               valid_in,
    input  wire               apply_relu,
    input  wire signed [7:0]  p0, p1, p2, p3, p4, p5, p6, p7, p8,
    input  wire signed [7:0]  w0, w1, w2, w3, w4, w5, w6, w7, w8,
    input  wire signed [31:0] bias,
    output reg  signed [7:0]  pe_out,
    output reg                valid_out
);
    wire signed [31:0] acc_wire;
    wire signed [7:0]  act_wire;

    mac_3x3 u_mac (
        .p0(p0), .p1(p1), .p2(p2), .p3(p3), .p4(p4), .p5(p5), .p6(p6), .p7(p7), .p8(p8),
        .w0(w0), .w1(w1), .w2(w2), .w3(w3), .w4(w4), .w5(w5), .w6(w6), .w7(w7), .w8(w8),
        .bias(bias), .acc_out(acc_wire)
    );

    relu_sat #(.SHIFT(SHIFT)) u_act (
        .acc_in(acc_wire), .apply_relu(apply_relu), .data_out(act_wire)
    );

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            pe_out    <= 8'sd0;
            valid_out <= 1'b0;
        end else begin
            valid_out <= valid_in;
            if (valid_in) pe_out <= act_wire;
        end
    end
endmodule