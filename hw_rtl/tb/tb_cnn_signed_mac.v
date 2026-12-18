`timescale 1ns / 1ps

module tb_cnn_signed_mac;
    localparam P = 4;

    reg clk = 1'b0;
    reg rst_n = 1'b0;
    reg op_valid = 1'b0;
    wire op_ready;
    reg [6:0] term_count = 7'd0;
    reg signed [31:0] bias = 32'sd0;
    reg apply_relu = 1'b0;
    reg signed [7:0] residual = 8'sd0;
    reg term_valid = 1'b0;
    wire term_ready;
    wire [6:0] term_base;
    reg [P*8-1:0] term_data = {P*8{1'b0}};
    reg [P*8-1:0] weight_data = {P*8{1'b0}};
    wire result_valid;
    reg result_ready = 1'b0;
    wire signed [7:0] result_data;

    integer checks = 0;
    integer timeout = 0;

    always #5 clk = ~clk;

    cnn_signed_mac #(.P(P)) dut (
        .clk(clk),
        .rst_n(rst_n),
        .op_valid(op_valid),
        .op_ready(op_ready),
        .term_count(term_count),
        .bias(bias),
        .apply_relu(apply_relu),
        .residual(residual),
        .term_valid(term_valid),
        .term_ready(term_ready),
        .term_base(term_base),
        .term_data(term_data),
        .weight_data(weight_data),
        .result_valid(result_valid),
        .result_ready(result_ready),
        .result_data(result_data)
    );

    task run_op;
        input [6:0] count;
        input signed [31:0] op_bias;
        input relu;
        input signed [7:0] op_residual;
        input [P*8-1:0] operands;
        input [P*8-1:0] weights;
        input signed [7:0] expected;
        integer beat;
        integer base;
        begin
            @(negedge clk);
            term_count = count;
            bias = op_bias;
            apply_relu = relu;
            residual = op_residual;
            op_valid = 1'b1;
            timeout = 0;
            while (op_ready !== 1'b1 && timeout < 20) begin
                @(negedge clk);
                timeout = timeout + 1;
            end
            if (timeout == 20) $fatal(1, "MAC operation request timed out");
            @(posedge clk);
            @(negedge clk);
            op_valid = 1'b0;

            base = 0;
            beat = 0;
            while (base < count && beat < 20) begin
                term_data = operands;
                weight_data = weights;
                term_valid = 1'b1;
                timeout = 0;
                while (term_ready !== 1'b1 && timeout < 20) begin
                    @(negedge clk);
                    timeout = timeout + 1;
                end
                if (timeout == 20) $fatal(1, "MAC term beat timed out at base %0d", base);
                if (term_base !== base[6:0])
                    $fatal(1, "MAC term base mismatch: got %0d expected %0d", term_base, base);
                @(posedge clk);
                base = base + P;
                beat = beat + 1;
                @(negedge clk);
            end
            term_valid = 1'b0;
            if (base < count) $fatal(1, "MAC accepted too few term beats");

            timeout = 0;
            while (result_valid !== 1'b1 && timeout < 20) begin
                @(negedge clk);
                timeout = timeout + 1;
            end
            if (timeout == 20) $fatal(1, "MAC result timed out");
            if (result_data !== expected)
                $fatal(1, "MAC result mismatch: got %0d expected %0d", result_data, expected);
            checks = checks + 1;
            result_ready = 1'b1;
            @(posedge clk);
            @(negedge clk);
            result_ready = 1'b0;
        end
    endtask

    task run_rounding_case;
        input signed [7:0] accumulator;
        input signed [7:0] expected;
        reg [P*8-1:0] one;
        reg [P*8-1:0] weight;
        begin
            one = {P*8{1'b0}};
            weight = {P*8{1'b0}};
            one[7:0] = 8'sd1;
            weight[7:0] = accumulator;
            run_op(7'd1, 32'sd0, 1'b0, 8'sd0, one, weight, expected);
        end
    endtask

    initial begin
        repeat (2) @(negedge clk);
        rst_n = 1'b1;

        // Literal (accumulator + 64) >>> 7 boundary values.
        run_rounding_case(-8'sd65, -8'sd1);
        run_rounding_case(-8'sd64,  8'sd0);
        run_rounding_case(-8'sd63,  8'sd0);
        run_rounding_case( 8'sd63,  8'sd0);
        run_rounding_case( 8'sd64,  8'sd1);
        run_rounding_case( 8'sd65,  8'sd1);

        // P=4 must continue into a second beat; bias + five products = 64.
        run_op(7'd5, 32'sd59, 1'b0, 8'sd0,
               {24'd0, 8'd1, 8'd1, 8'd1, 8'd1},
               {24'd0, 8'd1, 8'd1, 8'd1, 8'd1},
               8'sd1);

        // Residual is added to the shifted wide result before signed clamp.
        run_op(7'd1, -32'sd17920, 1'b0, 8'sd20,
               {P*8{1'b0}}, {P*8{1'b0}}, -8'sd120);

        // ReLU and signed-output clamp boundaries, including wide bias endpoints.
        run_op(7'd1,  32'sd40000, 1'b1, 8'sd0,
               {P*8{1'b0}}, {P*8{1'b0}}, 8'sd127);
        run_op(7'd1, -32'sd40000, 1'b1, 8'sd0,
               {P*8{1'b0}}, {P*8{1'b0}}, 8'sd0);
        run_op(7'd1,  32'sd40000, 1'b0, 8'sd0,
               {P*8{1'b0}}, {P*8{1'b0}}, 8'sd127);
        run_op(7'd1, -32'sd40000, 1'b0, 8'sd0,
               {P*8{1'b0}}, {P*8{1'b0}}, -8'sd128);
        run_op(7'd1,  32'sd16256, 1'b0, 8'sd20,
               {P*8{1'b0}}, {P*8{1'b0}}, 8'sd127);
        run_op(7'd1, -32'sd16384, 1'b0, -8'sd10,
               {P*8{1'b0}}, {P*8{1'b0}}, -8'sd128);
        run_op(7'd1,  32'sh7fffffff, 1'b0, 8'sd0,
               {P*8{1'b0}}, {P*8{1'b0}}, 8'sd127);
        run_op(7'd1, -32'sh80000000, 1'b0, 8'sd0,
               {P*8{1'b0}}, {P*8{1'b0}}, -8'sd128);

        if (checks != 16) $fatal(1, "Expected 16 directed MAC checks, got %0d", checks);
        $display("[PASS] cnn_signed_mac directed checks: %0d", checks);
        $finish;
    end

    initial begin
        #100000;
        $fatal(1, "MAC test timeout");
    end
endmodule
