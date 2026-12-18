`timescale 1ns / 1ps

module tb_cnn_spatial_mac #(parameter P = 4);
    reg clk = 1'b0;
    always #5 clk = ~clk;

    reg rst_n = 1'b0;
    reg op_valid = 1'b0;
    wire op_ready;
    reg op_reduce = 1'b0;
    reg [P*32-1:0] bias_data = {(P*32){1'b0}};
    reg apply_relu = 1'b0;
    reg [P*8-1:0] residual_data = {(P*8){1'b0}};
    reg term_valid = 1'b0;
    wire term_ready;
    reg term_first = 1'b0;
    reg term_last = 1'b0;
    reg [9*P*8-1:0] term_data = {(9*P*8){1'b0}};
    reg [9*P*8-1:0] weight_data = {(9*P*8){1'b0}};
    wire result_valid;
    reg result_ready = 1'b1;
    wire [P*8-1:0] result_data;

    cnn_spatial_mac #(.P(P)) dut (
        .clk(clk), .rst_n(rst_n),
        .op_valid(op_valid), .op_ready(op_ready), .op_reduce(op_reduce),
        .bias_data(bias_data), .apply_relu(apply_relu),
        .residual_data(residual_data),
        .term_valid(term_valid), .term_ready(term_ready),
        .term_first(term_first), .term_last(term_last),
        .term_data(term_data), .weight_data(weight_data),
        .result_valid(result_valid), .result_ready(result_ready), .result_data(result_data)
    );

    integer tap;
    integer lane;
    reg [P*8-1:0] expected_broadcast;
    reg [7:0] expected_reduce;
    initial begin
        repeat (2) @(negedge clk);
        rst_n = 1'b1;
        @(negedge clk);

        // MODE0: shared 1..9 window, independent output lanes, and ReLU clamp.
        op_reduce = 1'b0;
        for (tap = 0; tap < 9; tap = tap + 1) begin
            term_data[(tap*P)*8 +: 8] = tap + 1;
            for (lane = 0; lane < P; lane = lane + 1)
                weight_data[(tap*P+lane)*8 +: 8] = 8'd1;
        end
        for (lane = 0; lane < P; lane = lane + 1) begin
            case (lane)
                0: begin
                    bias_data[lane*32 +: 32] = -32'sd64;
                    residual_data[lane*8 +: 8] = -8'sd1;
                end
                1: begin
                    bias_data[lane*32 +: 32] = 32'sd64;
                    residual_data[lane*8 +: 8] = 8'sd2;
                end
                2: begin
                    bias_data[lane*32 +: 32] = 32'sd20000;
                    residual_data[lane*8 +: 8] = 8'sd0;
                end
                default: begin
                    bias_data[lane*32 +: 32] = 32'sd0;
                    residual_data[lane*8 +: 8] = 8'sd0;
                end
            endcase
        end
        apply_relu = 1'b1;
        expected_broadcast = {(P*8){1'b0}};
        expected_broadcast[7:0] = 8'd0;
        if (P > 1) expected_broadcast[15:8] = 8'd3;
        if (P > 2) expected_broadcast[23:16] = 8'd127;

        op_valid = 1'b1;
        term_valid = 1'b1;
        term_first = 1'b1;
        term_last = 1'b1;
        @(negedge clk);
        op_valid = 1'b0;
        term_first = 1'b0;
        term_last = 1'b0;
        if (!result_valid || result_data !== expected_broadcast) begin
            $display("FAIL broadcast P=%0d valid=%b result=%h expected=%h", P, result_valid, result_data, expected_broadcast);
            $fatal(1);
        end

        // MODE1: immediately reuse the same engine for two P-channel groups.
        @(negedge clk);
        op_reduce = 1'b1;
        bias_data[31:0] = -32'sd64;
        residual_data[7:0] = 8'sd3;
        apply_relu = 1'b0;
        for (tap = 0; tap < 9; tap = tap + 1)
            for (lane = 0; lane < P; lane = lane + 1) begin
                term_data[(tap*P+lane)*8 +: 8] = 8'd1;
                weight_data[(tap*P+lane)*8 +: 8] = 8'd1;
            end
        op_valid = 1'b1;
        term_valid = 1'b1;
        term_first = 1'b1;
        term_last = 1'b0;
        @(negedge clk);
        op_valid = 1'b0;
        term_first = 1'b0;
        for (tap = 0; tap < 9; tap = tap + 1)
            for (lane = 0; lane < P; lane = lane + 1)
                term_data[(tap*P+lane)*8 +: 8] = 8'd2;
        term_last = 1'b1;
        @(negedge clk);
        term_valid = 1'b0;
        term_last = 1'b0;
        expected_reduce = ((27 * P) / 128) + 3;
        if (!result_valid || result_data[7:0] !== expected_reduce) begin
            $display("FAIL reduce P=%0d valid=%b result=%h expected=%h", P, result_valid, result_data, expected_reduce);
            $fatal(1);
        end

        // Hold the result under backpressure, then consume it while launching
        // the next op and its first term on the same clock edge.
        result_ready = 1'b0;
        repeat (2) @(negedge clk);
        if (!result_valid || result_data[7:0] !== expected_reduce || op_ready) begin
            $display("FAIL result stall P=%0d valid=%b ready=%b op_ready=%b result=%h", P, result_valid, result_ready, op_ready, result_data);
            $fatal(1);
        end

        // Exercise signed multiplication and a negative residual without ReLU.
        bias_data[31:0] = 32'sd0;
        residual_data[7:0] = -8'sd4;
        term_data = {(9*P*8){1'b0}};
        weight_data = {(9*P*8){1'b0}};
        term_data[7:0] = -8'sd3;
        weight_data[7:0] = 8'sd7;
        result_ready = 1'b1;
        op_valid = 1'b1;
        term_first = 1'b1;
        term_last = 1'b1;
        term_valid = 1'b1;
        @(negedge clk);
        op_valid = 1'b0;
        term_valid = 1'b0;
        term_first = 1'b0;
        term_last = 1'b0;
        if (!result_valid || result_data[7:0] !== -8'sd4) begin
            $display("FAIL signed product/residual P=%0d valid=%b result=%h", P, result_valid, result_data);
            $fatal(1);
        end

        // Full positive and negative product bounds exercise the narrow
        // balanced tap tree and the P-lane reduction tree.
        bias_data[31:0] = 32'sd0;
        residual_data[7:0] = 8'sd0;
        for (tap = 0; tap < 9; tap = tap + 1)
            for (lane = 0; lane < P; lane = lane + 1) begin
                term_data[(tap*P+lane)*8 +: 8] = -8'sd128;
                weight_data[(tap*P+lane)*8 +: 8] = -8'sd128;
            end
        apply_relu = 1'b0;
        op_valid = 1'b1;
        term_valid = 1'b0;
        term_first = 1'b1;
        term_last = 1'b1;
        @(negedge clk);
        op_valid = 1'b0;
        term_valid = 1'b1;
        @(negedge clk);
        term_valid = 1'b0;
        term_first = 1'b0;
        term_last = 1'b0;
        if (!result_valid || result_data[7:0] !== 8'sd127) begin
            $display("FAIL positive extreme P=%0d valid=%b result=%h", P, result_valid, result_data);
            $fatal(1);
        end

        @(negedge clk);
        for (tap = 0; tap < 9; tap = tap + 1)
            for (lane = 0; lane < P; lane = lane + 1) begin
                term_data[(tap*P+lane)*8 +: 8] = -8'sd128;
                weight_data[(tap*P+lane)*8 +: 8] = 8'sd127;
            end
        op_valid = 1'b1;
        term_valid = 1'b1;
        term_first = 1'b1;
        term_last = 1'b1;
        @(negedge clk);
        op_valid = 1'b0;
        term_valid = 1'b0;
        term_first = 1'b0;
        term_last = 1'b0;
        if (!result_valid || result_data[7:0] !== -8'sd128) begin
            $display("FAIL negative extreme P=%0d valid=%b result=%h", P, result_valid, result_data);
            $fatal(1);
        end

        $display("PASS runtime mode, stalls, signed arithmetic and extremes P=%0d", P);
        $finish;
    end
endmodule
