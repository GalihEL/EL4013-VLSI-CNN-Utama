`timescale 1ns / 1ps

module tb_row_window_case #(
    parameter RING_MODE = 0,
    parameter DEPTH = RING_MODE ? 4 : 8,
    parameter ADDR_W = $clog2(DEPTH)
)(
    input wire clk,
    output reg passed = 0
);
    reg rst_n = 0;
    reg start = 0;
    reg reuse_previous = 0;
    reg [1:0] x = 0;
    reg [2:0] y = 0;
    wire busy;
    wire done;
    wire valid;
    wire [2:0] rd_en;
    wire [3*ADDR_W-1:0] rd_addr;
    wire [23:0] rd_data;
    wire [71:0] data;
    reg [2:0] wr_en = 0;
    reg [3*ADDR_W-1:0] wr_addr = 0;
    reg [23:0] wr_data = 0;

    cnn_row_bank3 #(.DATA_W(8), .ADDR_W(ADDR_W), .DEPTH(DEPTH)) bank_memory (
        .clk(clk), .rd_en(rd_en), .rd_addr(rd_addr), .rd_data(rd_data),
        .wr_en(wr_en), .wr_addr(wr_addr), .wr_data(wr_data), .wr_mask(3'b111)
    );
    cnn_row_window3x3 #(.DATA_W(8), .IMG_W(4), .IMG_H(5), .RING_MODE(RING_MODE)) dut (
        .clk(clk), .rst_n(rst_n), .start(start), .reuse_previous(reuse_previous), .center_x(x), .center_y(y),
        .busy(busy), .done(done), .rd_en(rd_en), .rd_addr(rd_addr), .rd_data(rd_data),
        .window_valid(valid), .window_data(data)
    );

    function [7:0] sample;
        input integer sample_x;
        input integer sample_y;
        begin
            if (sample_x < 0 || sample_x >= 4 || sample_y < 0 || sample_y >= 5)
                sample = 0;
            else
                sample = 1 + sample_y * 10 + sample_x;
        end
    endfunction

    task start_window;
        input integer at_x;
        input integer at_y;
        begin
            @(negedge clk);
            x = at_x[1:0];
            y = at_y[2:0];
            start = 1;
            @(negedge clk);
            start = 0;
            if (!busy || valid)
                $fatal(1, "Start must make the pending window busy and invalidate prior data");
        end
    endtask

    task check_window;
        input integer at_x;
        input integer at_y;
        input reuse;
        integer row;
        integer col;
        time started;
        reg [71:0] expected;
        begin
            reuse_previous = reuse;
            start_window(at_x, at_y);
            started = $time;
            for (row = 0; row < 3; row = row + 1)
                for (col = 0; col < 3; col = col + 1)
                    expected[(row*3 + col)*8 +: 8] = sample(at_x + col - 1, at_y + row - 1);
            wait (done);
            if (($time - started) != (reuse ? 15 : 35))
                $fatal(1, "Window capture used the wrong number of column reads, reuse=%0d", reuse);
            @(negedge clk);
            if (busy || !valid || data !== expected)
                $fatal(1, "Ring=%0d x=%0d y=%0d wanted %h got %h", RING_MODE, at_x, at_y, expected, data);
            @(negedge clk);
            if (done || !valid || data !== expected)
                $fatal(1, "Output must hold after the done pulse");
        end
    endtask

    integer load_row;
    integer load_col;
    integer load_bank;
    initial begin
        @(negedge clk);
        rst_n = 1;
        for (load_row = 0; load_row < 5; load_row = load_row + 1) begin
            load_bank = load_row % 3;
            for (load_col = 0; load_col < 4; load_col = load_col + 1) begin
                @(negedge clk);
                wr_en = 3'b001 << load_bank;
                wr_addr[load_bank*ADDR_W +: ADDR_W] = RING_MODE ? load_col : (load_row / 3)*4 + load_col;
                wr_data[load_bank*8 +: 8] = sample(load_col, load_row);
            end
        end
        @(negedge clk);
        wr_en = 0;
        if (!RING_MODE) begin
            check_window(0, 0, 0);
            check_window(3, 0, 0);
            check_window(0, 4, 0);
        end
        check_window(1, 3, 0);
        check_window(2, 3, 1);
        check_window(3, 3, 1);
        check_window(3, 4, 0);
        start_window(1, 3);
        #2;
        rst_n = 0;
        #1;
        if (busy || done || valid || rd_en != 0)
            $fatal(1, "Reset must abort the in-flight window");
        @(negedge clk);
        rst_n = 1;
        check_window(0, 4, 0);
        passed = 1;
    end
endmodule

module tb_cnn_row_window3x3;
    reg clk = 0;
    always #5 clk = ~clk;
    wire full_passed;
    wire ring_passed;
    tb_row_window_case full_map (.clk(clk), .passed(full_passed));
    tb_row_window_case #(.RING_MODE(1)) row_ring (.clk(clk), .passed(ring_passed));
    initial begin
        wait (full_passed && ring_passed);
        $display("[PASS] row windows across banks, full-map and ring, borders, hold and reset");
        $finish;
    end
    initial begin
        #2000;
        $fatal(1, "Window test timeout");
    end
endmodule
