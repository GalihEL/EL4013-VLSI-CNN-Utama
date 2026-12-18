`timescale 1ns / 1ps

module tb_mac_3x3_relu;
    reg clk = 0;
    reg rst_n = 0;
    reg valid_in = 0;
    reg apply_relu = 1;

    reg signed [7:0]  p0, p1, p2, p3, p4, p5, p6, p7, p8;
    reg signed [7:0]  w0, w1, w2, w3, w4, w5, w6, w7, w8;
    reg signed [31:0] bias;

    wire signed [7:0] out_data;
    wire              valid_out;

    // Memori vektor uji dari golden_model.py (10 kasus x 9 elemen)
    reg [7:0]  mem_p [0:89];
    reg [7:0]  mem_w [0:89];
    reg [31:0] mem_b [0:9];
    reg [7:0]  mem_exp [0:9];

    mac_3x3_relu uut (
        .clk(clk), .rst_n(rst_n), .valid_in(valid_in), .apply_relu(apply_relu),
        .p0(p0), .p1(p1), .p2(p2), .p3(p3), .p4(p4), .p5(p5), .p6(p6), .p7(p7), .p8(p8),
        .w0(w0), .w1(w1), .w2(w2), .w3(w3), .w4(w4), .w5(w5), .w6(w6), .w7(w7), .w8(w8),
        .bias(bias), .out_data(out_data), .valid_out(valid_out)
    );

    always #5 clk = ~clk; // 100 MHz

    integer i, pass_cnt = 0;
    reg signed [7:0] expected;

    initial begin
        $dumpfile("tb_mac_3x3_relu.vcd");
        $dumpvars(0, tb_mac_3x3_relu);

        $readmemh("test_vectors/unit_mac_pixels.hex",   mem_p);
        $readmemh("test_vectors/unit_mac_weights.hex",  mem_w);
        $readmemh("test_vectors/unit_mac_bias.hex",     mem_b);
        $readmemh("test_vectors/unit_mac_expected.hex", mem_exp);

        #15 rst_n = 1;

        for (i = 0; i < 10; i = i + 1) begin
            @(negedge clk);
            valid_in = 1;
            p0 = mem_p[i*9 + 0]; p1 = mem_p[i*9 + 1]; p2 = mem_p[i*9 + 2];
            p3 = mem_p[i*9 + 3]; p4 = mem_p[i*9 + 4]; p5 = mem_p[i*9 + 5];
            p6 = mem_p[i*9 + 6]; p7 = mem_p[i*9 + 7]; p8 = mem_p[i*9 + 8];

            w0 = mem_w[i*9 + 0]; w1 = mem_w[i*9 + 1]; w2 = mem_w[i*9 + 2];
            w3 = mem_w[i*9 + 3]; w4 = mem_w[i*9 + 4]; w5 = mem_w[i*9 + 5];
            w6 = mem_w[i*9 + 6]; w7 = mem_w[i*9 + 7]; w8 = mem_w[i*9 + 8];
            bias = mem_b[i];

            @(posedge clk);
            #1; // Tunggu register update
            expected = mem_exp[i];
            if (out_data === expected) begin
                $display("[PASS] Kasus %0d | RTL = %0d | Golden = %0d", i, out_data, expected);
                pass_cnt = pass_cnt + 1;
            end else begin
                $display("[FAIL] Kasus %0d | RTL = %0d | Golden = %0d", i, out_data, expected);
            end
        end

        @(negedge clk); valid_in = 0;
        #20;
        $display("=== TOTAL MAC+ReLU: %0d/10 PASS ===", pass_cnt);
        $finish;
    end
endmodule