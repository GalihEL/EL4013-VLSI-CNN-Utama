`timescale 1ns / 1ps

module tb_cnn_row_banks;
    reg clk = 0;
    always #5 clk = ~clk;

    reg [2:0] rd_en = 0;
    reg [2:0] wr_en = 0;
    reg [8:0] rd_addr = 0;
    reg [8:0] wr_addr = 0;
    reg [191:0] wr_data = 0;
    reg [23:0] wr_mask = 0;
    wire [191:0] rd_data;

    cnn_row_bank3 #(.ADDR_W(3), .DEPTH(7)) dut (
        .clk(clk), .rd_en(rd_en), .rd_addr(rd_addr), .rd_data(rd_data),
        .wr_en(wr_en), .wr_addr(wr_addr), .wr_data(wr_data), .wr_mask(wr_mask)
    );

    localparam [63:0] WORD0 = 64'h0123456789abcdef;
    localparam [63:0] WORD1 = 64'h1020304050607080;
    localparam [63:0] WORD2 = 64'hfedcba9876543210;
    localparam [63:0] REPLACEMENT = 64'haabbccddeeff1122;

    initial begin
        @(negedge clk);
        wr_en = 3'b111;
        wr_addr = {3'd5, 3'd3, 3'd1};
        wr_data = {WORD2, WORD1, WORD0};
        wr_mask = 24'hffffff;

        @(negedge clk);
        wr_en = 0;
        rd_en = 3'b111;
        rd_addr = {3'd5, 3'd3, 3'd1};
        @(posedge clk);
        #1;
        if (rd_data !== {WORD2, WORD1, WORD0})
            $fatal(1, "Simultaneous reads must preserve bank order");

        @(negedge clk);
        rd_en = 0;
        wr_en = 3'b010;
        wr_data = {REPLACEMENT, REPLACEMENT, REPLACEMENT};
        wr_mask = 24'hff81ff;
        @(posedge clk);
        #1;
        if (rd_data !== {WORD2, WORD1, WORD0})
            $fatal(1, "Read data must hold when reads are disabled");

        @(negedge clk);
        wr_en = 0;
        rd_en = 3'b010;
        @(posedge clk);
        #1;
        if (rd_data !== {WORD2, 64'haa20304050607022, WORD0})
            $fatal(1, "Write mask must update only the enabled bank and bytes");

        $display("[PASS] cnn_row_bank3 concurrent reads, byte-mask write, and read hold");
        $finish;
    end
endmodule
