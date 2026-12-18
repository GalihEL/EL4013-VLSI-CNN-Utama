`timescale 1ns / 1ps

// Fetch a 3x3 window from three synchronous row-residue banks. Reads for
// consecutive columns overlap their captures. Taps are row-major with tap 0
// at the least-significant end of window_data.
module cnn_row_window3x3 #(
    parameter DATA_W = 64,
    parameter IMG_W = 64,
    parameter IMG_H = 64,
    parameter RING_MODE = 1,
    parameter X_W = (IMG_W <= 1) ? 1 : $clog2(IMG_W),
    parameter Y_W = (IMG_H <= 1) ? 1 : $clog2(IMG_H),
    parameter BANK_DEPTH = RING_MODE ? IMG_W : IMG_W * ((IMG_H + 2) / 3),
    parameter ADDR_W = (BANK_DEPTH <= 1) ? 1 : $clog2(BANK_DEPTH)
)(
    input  wire                  clk,
    input  wire                  rst_n,
    input  wire                  start,
    input  wire                  reuse_previous,
    input  wire [X_W-1:0]        center_x,
    input  wire [Y_W-1:0]        center_y,
    output reg                   busy,
    output reg                   done,
    output reg  [2:0]            rd_en,
    output reg  [3*ADDR_W-1:0]  rd_addr,
    input  wire [3*DATA_W-1:0]  rd_data,
    output reg                   window_valid,
    output reg  [9*DATA_W-1:0]  window_data
);
    reg [X_W-1:0] x;
    reg [Y_W-1:0] y;
    reg [1:0] issue_col;
    wire issue = busy && (issue_col != 2'd3);
    // The caller enables reuse only while the selected source rows are stable.
    wire slide = reuse_previous && window_valid && (center_y == y)
               && (int'(center_x) == int'(x) + 1);

    reg [2:0] issue_rows;
    reg [5:0] issue_banks;
    reg capture_valid;
    reg [1:0] capture_col;
    reg [2:0] capture_rows;
    reg [5:0] capture_banks;
    integer row_offset;
    integer row_number;
    integer col_number;
    integer bank_number;
    integer bank_address;

    always @* begin
        rd_en = 3'b000;
        rd_addr = {3*ADDR_W{1'b0}};
        issue_rows = 3'b000;
        issue_banks = 6'b000000;
        row_number = 0;
        col_number = int'(x) + int'(issue_col) - 1;
        bank_number = 0;
        bank_address = 0;
        if (issue && col_number >= 0 && col_number < IMG_W) begin
            for (row_offset = 0; row_offset < 3; row_offset = row_offset + 1) begin
                row_number = int'(y) + row_offset - 1;
                if (row_number >= 0 && row_number < IMG_H) begin
                    bank_number = row_number % 3;
                    bank_address = RING_MODE ? col_number : (row_number / 3) * IMG_W + col_number;
                    rd_en[bank_number] = 1'b1;
                    rd_addr[bank_number*ADDR_W +: ADDR_W] = bank_address[ADDR_W-1:0];
                    issue_rows[row_offset] = 1'b1;
                    issue_banks[row_offset*2 +: 2] = bank_number[1:0];
                end
            end
        end
    end

    integer tap_row;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            x <= 0;
            y <= 0;
            busy <= 0;
            done <= 0;
            issue_col <= 0;
            capture_valid <= 0;
            capture_col <= 0;
            capture_rows <= 0;
            capture_banks <= 0;
            window_valid <= 0;
            window_data <= 0;
        end else begin
            done <= 0;
            capture_valid <= issue;
            if (issue) begin
                capture_col <= issue_col;
                capture_rows <= issue_rows;
                capture_banks <= issue_banks;
                issue_col <= issue_col + 1'b1;
            end
            if (capture_valid) begin
                for (tap_row = 0; tap_row < 3; tap_row = tap_row + 1) begin
                    window_data[(tap_row*3 + capture_col)*DATA_W +: DATA_W] <= capture_rows[tap_row]
                        ? rd_data[capture_banks[tap_row*2 +: 2]*DATA_W +: DATA_W]
                        : {DATA_W{1'b0}};
                end
                if (capture_col == 2'd2) begin
                    busy <= 0;
                    done <= 1;
                    window_valid <= 1;
                end
            end
            if (start && !busy) begin
                x <= center_x;
                y <= center_y;
                busy <= 1;
                issue_col <= slide ? 2'd2 : 2'd0;
                window_valid <= 0;
                if (slide) begin
                    for (tap_row = 0; tap_row < 3; tap_row = tap_row + 1) begin
                        window_data[(tap_row*3)*DATA_W +: 2*DATA_W]
                            <= window_data[(tap_row*3 + 1)*DATA_W +: 2*DATA_W];
                    end
                end
            end
        end
    end
endmodule
