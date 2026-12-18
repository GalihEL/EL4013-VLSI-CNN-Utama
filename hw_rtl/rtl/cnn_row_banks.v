`timescale 1ns / 1ps

// Each bank has one synchronous read port and one byte-masked write port.
// The scheduler maps rows by residue modulo three. It keeps validity and
// padding separate from the stored words, so reset needs no RAM clearing.
module cnn_row_bank3 #(
    parameter DATA_W = 64,
    parameter MASK_W = DATA_W / 8,
    parameter ADDR_W = 6,
    parameter DEPTH = 64
)(
    input  wire                  clk,
    input  wire [2:0]            rd_en,
    input  wire [3*ADDR_W-1:0]  rd_addr,
    output wire [3*DATA_W-1:0]  rd_data,
    input  wire [2:0]            wr_en,
    input  wire [3*ADDR_W-1:0]  wr_addr,
    input  wire [3*DATA_W-1:0]  wr_data,
    input  wire [3*MASK_W-1:0]  wr_mask
);
    localparam LANE_W = DATA_W / MASK_W;
    genvar bank;
    generate
        for (bank = 0; bank < 3; bank = bank + 1) begin : banks
            reg [DATA_W-1:0] words [0:DEPTH-1];
            reg [DATA_W-1:0] read_word;
            wire [ADDR_W-1:0] write_index = wr_addr[bank*ADDR_W +: ADDR_W];
            wire [ADDR_W-1:0] read_index = rd_addr[bank*ADDR_W +: ADDR_W];
            wire [DATA_W-1:0] write_word = wr_data[bank*DATA_W +: DATA_W];
            wire [MASK_W-1:0] write_mask = wr_mask[bank*MASK_W +: MASK_W];
            integer lane;

            always @(posedge clk) begin
                for (lane = 0; lane < MASK_W; lane = lane + 1) begin
                    if (wr_en[bank] && write_mask[lane])
                        words[write_index][lane*LANE_W +: LANE_W] <= write_word[lane*LANE_W +: LANE_W];
                end
                if (rd_en[bank])
                    read_word <= words[read_index];
            end

            assign rd_data[bank*DATA_W +: DATA_W] = read_word;
        end
    endgenerate
endmodule
