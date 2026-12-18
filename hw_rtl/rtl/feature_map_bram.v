`timescale 1ns / 1ps

module feature_map_bram #(
    parameter DEPTH = 4096, // 64x64 = 4096 byte per channel/tile
    parameter ADDR_W = 12
)(
    input  wire              clk,
    input  wire              wr_en,
    input  wire [ADDR_W-1:0] wr_addr,
    input  wire signed [7:0] wr_data,
    input  wire [ADDR_W-1:0] rd_addr,
    output reg  signed [7:0] rd_data
);
    (* ram_style = "block" *) reg signed [7:0] mem [0:DEPTH-1];

    always @(posedge clk) begin
        if (wr_en)
            mem[wr_addr] <= wr_data;
        rd_data <= mem[rd_addr];
    end
endmodule