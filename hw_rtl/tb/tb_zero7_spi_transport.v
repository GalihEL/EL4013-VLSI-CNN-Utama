`timescale 1ns / 1ps

module tb_zero7_spi_transport;
    localparam W = 4;
    localparam H = 4;
    localparam N = W*H;
    reg clk = 1'b0;
    always #25 clk = ~clk; // board input clock, 20 MHz
    reg btn = 1'b0;
    reg rp_gpio11 = 1'b0;
    reg rp_gpio10 = 1'b0;
    wire rp_gpio9;
    reg rp_gpio8 = 1'b1;
    wire rp_gpio22;
    wire led_left;
    wire led_right;
    reg [7:0] input_bytes [0:N-1];
    reg [7:0] expected [0:3*N-1];
    reg [1023:0] input_path;
    reg [1023:0] expected_path;
    reg [7:0] discard;
    reg [7:0] received;
    integer frame, i, out_index, mismatch_count;
    integer mode;

    zero7_cnn_top #(
        .IMG_W(W), .IMG_H(H), .P(8), .SIM_BYPASS_PLL(1)
    ) dut (
        .clk(clk), .btn(btn),
        .rp_gpio11(rp_gpio11), .rp_gpio10(rp_gpio10), .rp_gpio9(rp_gpio9),
        .rp_gpio8(rp_gpio8), .rp_gpio22(rp_gpio22),
        .led_left(led_left), .led_right(led_right)
    );

    task spi_byte;
        input [7:0] tx;
        output [7:0] rx;
        integer bit_no;
        begin
            rx = 8'd0;
            for (bit_no = 7; bit_no >= 0; bit_no = bit_no - 1) begin
                rp_gpio10 = tx[bit_no];
                #500;
                rp_gpio11 = 1'b1;
                #250;
                rx[bit_no] = rp_gpio9;
                #250;
                rp_gpio11 = 1'b0;
            end
        end
    endtask

    initial begin
        #100000000 $fatal(1, "SPI board-shell timeout frame=%0d busy=%b ready=%b error=%b", frame, led_left, rp_gpio22, led_right);
    end

    initial begin
        if (!$value$plusargs("INPUT=%s", input_path)) $fatal(1, "missing +INPUT");
        if (!$value$plusargs("EXPECTED=%s", expected_path)) $fatal(1, "missing +EXPECTED");
        $readmemh(input_path, input_bytes);
        $readmemh(expected_path, expected);
        repeat (4) @(negedge clk);
        btn = 1'b1; // release the active-low reset assumption
        repeat (4) @(negedge clk);

        out_index = 0;
        mismatch_count = 0;
        for (frame = 0; frame < 3; frame = frame + 1) begin
            mode = (frame == 1);
            rp_gpio8 = 1'b0;
            #200;
            spi_byte(8'hA0 | mode, discard);
            $display("WRITE_HEADER frame=%0d mode=%0d busy=%b", frame, mode, led_left);
            for (i = 0; i < N; i = i + 1) spi_byte(input_bytes[i], discard);
            #500;
            rp_gpio8 = 1'b1;

            wait (rp_gpio22 === 1'b1);
            rp_gpio8 = 1'b0;
            #200;
            spi_byte(8'hC0, discard);
            for (i = 0; i < N; i = i + 1) begin
                spi_byte(8'h00, received);
                if (received !== expected[out_index]) begin
                    $display("MISMATCH frame=%0d index=%0d expected=%02x actual=%02x",
                             frame, i, expected[out_index], received);
                    mismatch_count = mismatch_count + 1;
                end
                out_index = out_index + 1;
            end
            #500;
            rp_gpio8 = 1'b1;
            #5000; // distinct CS_n-high interval between batched transactions
            if (led_right) $fatal(1, "unexpected wrapper/core error after frame %0d", frame);
            $display("SPI_FRAME_PASS frame=%0d mode=%0d bytes=%0d time_ns=%0t", frame, mode, N, $time);
        end

        // One malformed command verifies wrapper error indication without
        // perturbing the preceding three successful frame transactions.
        rp_gpio8 = 1'b0;
        #200;
        spi_byte(8'h00, discard);
        #500;
        rp_gpio8 = 1'b1;
        repeat (8) @(negedge clk);
        if (!led_right) $fatal(1, "malformed header did not assert error LED");
        if (mismatch_count != 0 || out_index != 3*N)
            $fatal(1, "scoreboard failures=%0d outputs=%0d", mismatch_count, out_index);
        $display("ZERO7_SPI_PASS frames=3 outputs=%0d modes=0,1,0 malformed_header=detected", out_index);
        $finish;
    end
endmodule
