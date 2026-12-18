`timescale 1ns/1ps

// Out-of-context synthesis harness for the four stores in the frame core.
// Independent ports preserve the banking and byte-write requirements. This
// excludes the window reader, weight ROM, scheduler, MAC, and board wrapper.
module zero7_frame_store_probe #(
    parameter IMG_W = 64,
    parameter IMG_H = 64,
    parameter ROW_BUFFERED = 1,
    parameter FULL_DEPTH = IMG_W * ((IMG_H + 2) / 3),
    parameter HIDDEN_DEPTH = ROW_BUFFERED ? IMG_W : FULL_DEPTH,
    parameter FULL_ADDR_W = (FULL_DEPTH <= 1) ? 1 : $clog2(FULL_DEPTH),
    parameter HIDDEN_ADDR_W = (HIDDEN_DEPTH <= 1) ? 1 : $clog2(HIDDEN_DEPTH)
)(
    input wire clk,
    input wire [5:0] frame_rd_en,
    input wire [6*FULL_ADDR_W-1:0] frame_rd_addr,
    output wire [47:0] frame_rd_data,
    input wire [5:0] frame_wr_en,
    input wire [6*FULL_ADDR_W-1:0] frame_wr_addr,
    input wire [47:0] frame_wr_data,
    input wire [5:0] frame_wr_mask,
    input wire [5:0] hidden_rd_en,
    input wire [6*HIDDEN_ADDR_W-1:0] hidden_rd_addr,
    output wire [383:0] hidden_rd_data,
    input wire [5:0] hidden_wr_en,
    input wire [6*HIDDEN_ADDR_W-1:0] hidden_wr_addr,
    input wire [383:0] hidden_wr_data,
    input wire [47:0] hidden_wr_mask
);
    genvar store_index;
    generate
        for (store_index = 0; store_index < 2; store_index = store_index + 1) begin : stores
            cnn_row_bank3 #(
                .DATA_W(8), .MASK_W(1), .ADDR_W(FULL_ADDR_W), .DEPTH(FULL_DEPTH)
            ) frame_store (
                .clk(clk),
                .rd_en(frame_rd_en[3*store_index +: 3]),
                .rd_addr(frame_rd_addr[3*FULL_ADDR_W*store_index +: 3*FULL_ADDR_W]),
                .rd_data(frame_rd_data[24*store_index +: 24]),
                .wr_en(frame_wr_en[3*store_index +: 3]),
                .wr_addr(frame_wr_addr[3*FULL_ADDR_W*store_index +: 3*FULL_ADDR_W]),
                .wr_data(frame_wr_data[24*store_index +: 24]),
                .wr_mask(frame_wr_mask[3*store_index +: 3])
            );
            cnn_row_bank3 #(
                .DATA_W(64), .MASK_W(8), .ADDR_W(HIDDEN_ADDR_W), .DEPTH(HIDDEN_DEPTH)
            ) hidden_store (
                .clk(clk),
                .rd_en(hidden_rd_en[3*store_index +: 3]),
                .rd_addr(hidden_rd_addr[3*HIDDEN_ADDR_W*store_index +: 3*HIDDEN_ADDR_W]),
                .rd_data(hidden_rd_data[192*store_index +: 192]),
                .wr_en(hidden_wr_en[3*store_index +: 3]),
                .wr_addr(hidden_wr_addr[3*HIDDEN_ADDR_W*store_index +: 3*HIDDEN_ADDR_W]),
                .wr_data(hidden_wr_data[192*store_index +: 192]),
                .wr_mask(hidden_wr_mask[24*store_index +: 24])
            );
        end
    endgenerate
endmodule
