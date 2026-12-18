`timescale 1ns / 1ps

module tb_cnn_frame_adapter;
    localparam W = 4;
    localparam H = 3;
    localparam N = W*H;
    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst_n = 1'b0;
    reg host_cmd_valid = 1'b0;
    wire host_cmd_ready;
    reg host_cmd_mode = 1'b0;
    reg host_s_valid = 1'b0;
    wire host_s_ready;
    reg [7:0] host_s_data = 0;
    reg host_s_last = 0;
    wire host_m_valid;
    reg host_m_ready = 0;
    wire [7:0] host_m_data;
    wire host_m_last;
    wire [$clog2(N)-1:0] host_m_index;
    wire frame_done, frame_error;
    wire core_cmd_valid, core_cmd_mode, core_s_valid, core_s_last;
    wire [7:0] core_s_data;
    reg core_cmd_ready = 0;
    reg core_s_ready = 0;
    reg core_m_valid = 0;
    wire core_m_ready;
    reg [7:0] core_m_data = 0;
    reg core_m_last = 0;
    reg [$clog2(N)-1:0] core_m_index = 0;

    cnn_frame_adapter #(.IMG_W(W), .IMG_H(H)) dut (
        .clk(clk), .rst_n(rst_n),
        .host_cmd_valid(host_cmd_valid), .host_cmd_ready(host_cmd_ready), .host_cmd_mode(host_cmd_mode),
        .host_s_valid(host_s_valid), .host_s_ready(host_s_ready), .host_s_data(host_s_data), .host_s_last(host_s_last),
        .host_m_valid(host_m_valid), .host_m_ready(host_m_ready), .host_m_data(host_m_data), .host_m_last(host_m_last), .host_m_index(host_m_index),
        .frame_done(frame_done), .frame_error(frame_error),
        .core_cmd_valid(core_cmd_valid), .core_cmd_ready(core_cmd_ready), .core_cmd_mode(core_cmd_mode),
        .core_s_valid(core_s_valid), .core_s_ready(core_s_ready), .core_s_data(core_s_data), .core_s_last(core_s_last),
        .core_m_valid(core_m_valid), .core_m_ready(core_m_ready), .core_m_data(core_m_data), .core_m_last(core_m_last), .core_m_index(core_m_index)
    );

    reg [7:0] frame_mem [0:N-1];
    reg [7:0] input_files [0:3*N-1];
    integer i, input_i, frame, idx, idle, out_total, done_total;
    integer mode;
    reg [1023:0] input_path;

    // Small simulation endpoint: deliberately inserts input and output
    // backpressure while preserving a valid payload until it is accepted.
    integer c_state = 0;
    integer c_in = 0;
    integer c_out = 0;
    integer stall_phase = 0;
    integer latency_count = 0;

    always @(negedge clk) begin
        core_cmd_ready = (c_state == 0);
        core_s_ready = (c_state == 1) && ((stall_phase % 4) != 1);
        stall_phase = stall_phase + 1;
        core_m_valid = (c_state == 2) && (latency_count == 0);
        if (c_state == 2 && latency_count > 0) latency_count = latency_count - 1;
        if (c_state == 2 && core_m_valid) begin
            core_m_data = frame_mem[c_out] ^ (mode ? 8'hA5 : 8'h00);
            core_m_index = c_out;
            core_m_last = (c_out == N-1);
        end
    end

    always @(posedge clk) begin
        if (!rst_n) begin
            c_state = 0;
            c_in = 0;
            c_out = 0;
        end else begin
            if (core_cmd_valid && core_cmd_ready) begin
                mode = core_cmd_mode;
                c_state = 1;
                c_in = 0;
                c_out = 0;
            end
            if (core_s_valid && core_s_ready) begin
                frame_mem[c_in] = core_s_data;
                c_in = c_in + 1;
                if (c_in == N) begin
                    c_state = 2;
                    latency_count = 3;
                end
            end
            if (core_m_valid && core_m_ready) begin
                c_out = c_out + 1;
                if (c_out == N) c_state = 0;
            end
        end
    end

    always @(posedge clk) begin
        if (rst_n && host_s_valid && host_s_ready) begin
            $display("IN_ACCEPT %0d", idx);
            if (host_s_last !== (idx == N-1)) $fatal(1, "host input last mismatch idx=%0d last=%0d", idx, host_s_last);
            idx = idx + 1;
        end
        if (rst_n && host_m_valid && host_m_ready) begin
            $display("OUT %0d %0d %02x %0d", mode, host_m_index, host_m_data, host_m_last);
            out_total = out_total + 1;
        end
        if (rst_n && frame_done) begin
            done_total = done_total + 1;
            $display("FRAME_DONE %0d", done_total);
        end
        if (rst_n && frame_error) $fatal(1, "adapter frame_error");
    end

    initial begin
        #100000 $fatal(1, "simulation timeout");
    end

    initial begin
        out_total = 0;
        done_total = 0;
        idx = 0;
        mode = 0;
        if (!$value$plusargs("INPUT=%s", input_path)) $fatal(1, "missing +INPUT");
        $readmemh(input_path, input_files);
        $display("TB_INPUT_LOADED %0d", 3*N);

        repeat (3) @(negedge clk);
        rst_n = 1'b1;
        $display("TB_RESET_RELEASED");
        for (frame = 0; frame < 3; frame = frame + 1) begin
            mode = (frame == 1);
            host_cmd_mode = mode;
            @(negedge clk);
            #1;
            while (!host_cmd_ready) begin @(negedge clk); #1; end
            host_cmd_valid = 1'b1;
            @(posedge clk);
            @(negedge clk); host_cmd_valid = 1'b0;
            idx = 0;
            for (input_i = 0; input_i < N; input_i = input_i + 1) begin
                idle = (input_i*7 + frame*3) % 4;
                repeat (idle) @(negedge clk);
                #1;
                while (!host_s_ready) begin @(negedge clk); #1; end
                host_s_data = input_files[frame*N+input_i];
                host_s_last = (input_i == N-1);
                host_s_valid = 1'b1;
                @(posedge clk);
                @(negedge clk); host_s_valid = 1'b0;
            end
            // Repeated ready gaps exercise output hold behavior.
            i = 0;
            while (done_total <= frame) begin
                @(negedge clk);
                host_m_ready = ((i % 5) != 1) && ((i % 7) != 3);
                i = i + 1;
                if (i > 4*N) $fatal(1, "timeout waiting frame completion");
            end
            host_m_ready = 1'b0;
            $display("HOST_FRAME %0d INPUTS %0d OUTPUTS %0d", frame, N, N);
        end
        if (out_total != 3*N || done_total != 3) $fatal(1, "counts out=%0d done=%0d", out_total, done_total);
        $display("TRANSPORT_PASS frames=3 pixels_per_frame=%0d output_beats=%0d", N, out_total);
        $finish;
    end
endmodule
