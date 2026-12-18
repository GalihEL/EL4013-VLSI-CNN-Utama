`timescale 1ns/1ps

module tb_gate2_stream;
    parameter IMG_W = 64;
    parameter IMG_H = 64;
    parameter P = 8;
    parameter NCASES = 56;
    parameter STALL_FROM_CASE = 6;
    localparam PIXELS = IMG_W * IMG_H;
    localparam MAX_WORDS = NCASES * PIXELS;

    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst_n = 1'b0;
    reg cmd_valid = 1'b0;
    wire cmd_ready;
    reg cmd_mode = 1'b0;
    reg s_valid = 1'b0;
    wire s_ready;
    reg [7:0] s_data = 8'd0;
    reg s_last = 1'b0;
    wire m_valid;
    reg m_ready = 1'b1;
    wire [7:0] m_data;
    wire m_last;
    wire [((PIXELS <= 1) ? 1 : $clog2(PIXELS))-1:0] m_index;
    wire busy, frame_done, frame_error;

    reg [7:0] source_mem [0:MAX_WORDS-1];
    reg [7:0] mode_mem [0:NCASES-1];
    integer trace_fd;
    integer vcd_on;
    integer case_id = -1;
    integer cycle_count = 0;
    integer first_issue_written = 0;
    integer output_count = 0;
    integer inputs_seen = 0;
    integer timeout_count;
    integer pixel;
    integer idle_cycles;
    integer idx;
    integer case_count_arg;
    integer trace_enable;
    integer trace_lane;
    integer trace_output_channel;
    integer last_was_stalled = 0;
    reg [7:0] stalled_data;
    reg [((PIXELS <= 1) ? 1 : $clog2(PIXELS))-1:0] stalled_index;
    reg stalled_last;
    reg [1023:0] vectors_path;
    reg [1023:0] vectors_dir;
    reg [1023:0] trace_path;
    reg [1023:0] vcd_path;

`ifdef BASELINE
    localparam VARIANT_ID = 0;
    cnn_baseline_top #(.IMG_W(IMG_W), .IMG_H(IMG_H), .P(P)) dut (
`else
    localparam VARIANT_ID = 1;
    cnn_proposed_top #(.IMG_W(IMG_W), .IMG_H(IMG_H), .P(P)) dut (
`endif
        .clk(clk), .rst_n(rst_n), .cmd_valid(cmd_valid), .cmd_ready(cmd_ready),
        .cmd_mode(cmd_mode), .s_valid(s_valid), .s_ready(s_ready),
        .s_data(s_data), .s_last(s_last), .m_valid(m_valid), .m_ready(m_ready),
        .m_data(m_data), .m_last(m_last), .m_index(m_index), .busy(busy),
        .frame_done(frame_done), .frame_error(frame_error)
    );

    initial begin
        if (!$value$plusargs("VECTORS=%s", vectors_dir)) $fatal(1, "missing +VECTORS");
        if (!$value$plusargs("TRACE=%s", trace_path)) $fatal(1, "missing +TRACE");
        if (!$value$plusargs("VCD=%s", vcd_path)) vcd_path = "";
        if (!$value$plusargs("NCASES=%d", case_count_arg)) case_count_arg = NCASES;
        if (case_count_arg != NCASES) $fatal(1, "NCASES parameter mismatch");
        $sformat(vectors_path, "%0s/inputs.mem", vectors_dir);
        $readmemh(vectors_path, source_mem);
        $sformat(vectors_path, "%0s/modes.mem", vectors_dir);
        $readmemh(vectors_path, mode_mem);
        trace_fd = $fopen(trace_path, "w");
        if (trace_fd == 0) $fatal(1, "cannot open trace output");
        if (vcd_path != "") begin
            $dumpfile(vcd_path);
            $dumpvars(0, clk, rst_n, cmd_valid, cmd_ready, cmd_mode,
                      s_valid, s_ready, s_data, s_last, m_valid, m_ready,
                      m_data, m_last, m_index, busy, frame_done, frame_error);
        end
        repeat (4) @(negedge clk);
        rst_n = 1'b1;
        repeat (2) @(negedge clk);

        // Verify off-edge asynchronous assertion and edge-aligned assertion,
        // then restart immediately after each reset release.
        abort_partial_reset(1'b0);
        abort_partial_reset(1'b1);

        for (case_id = 0; case_id < NCASES; case_id = case_id + 1) begin
            output_count = 0;
            inputs_seen = 0;
            first_issue_written = 0;
            m_ready = 1'b1;
            cmd_mode = mode_mem[case_id][0];
            start_command(cmd_mode);
            for (pixel = 0; pixel < PIXELS; pixel = pixel + 1) begin
                // By default six controls run unstalled; selected probes can stall earlier.
                // Stalled cases use deterministic 1..5 cycle gaps.
                if (case_id >= STALL_FROM_CASE) begin
                    idle_cycles = ((pixel * 17 + case_id * 13) % 5) + 1;
                    repeat (idle_cycles) begin
                        @(negedge clk);
                        s_valid = 1'b0;
                        s_last = 1'b0;
                        m_ready = ((cycle_count + case_id) % 7 != 0);
                    end
                end
                @(negedge clk);
                s_valid = 1'b1;
                s_data = source_mem[case_id * PIXELS + pixel];
                s_last = (pixel == PIXELS - 1);
                @(posedge clk);
                while (!s_ready) @(posedge clk);
            end
            @(negedge clk);
            s_valid = 1'b0;
            s_last = 1'b0;
            timeout_count = 0;
            while (!frame_done && timeout_count < (PIXELS * 1024 + 100000)) begin
                @(negedge clk);
                if (case_id < STALL_FROM_CASE) m_ready = 1'b1;
                else m_ready = ((cycle_count + case_id) % 7 != 0);
                timeout_count = timeout_count + 1;
                if (frame_error) $fatal(1, "frame_error case=%0d", case_id);
            end
            if (!frame_done) $fatal(1, "timeout waiting for frame_done case=%0d", case_id);
            if (inputs_seen != PIXELS) $fatal(1, "input count case=%0d expected=%0d got=%0d", case_id, PIXELS, inputs_seen);
            if (output_count != PIXELS) $fatal(1, "output count case=%0d expected=%0d got=%0d", case_id, PIXELS, output_count);
            @(negedge clk);
            m_ready = 1'b1;
        end
        $fclose(trace_fd);
        $display("GATE2_DONE variant=%0d P=%0d size=%0dx%0d cases=%0d", VARIANT_ID, P, IMG_W, IMG_H, NCASES);
        $finish;
    end

    task start_command;
        input mode;
        begin
            @(negedge clk);
            cmd_mode = mode;
            cmd_valid = 1'b1;
            @(posedge clk);
            while (!cmd_ready) @(posedge clk);
            @(negedge clk);
            cmd_valid = 1'b0;
        end
    endtask

    task abort_partial_reset;
        input edge_aligned;
        begin
            case_id = -1;
            inputs_seen = 0;
            start_command(1'b0);
            for (pixel = 0; pixel < 19; pixel = pixel + 1) begin
                @(negedge clk);
                s_valid = 1'b1;
                s_data = source_mem[pixel];
                s_last = 1'b0;
                @(posedge clk);
                while (!s_ready) @(posedge clk);
            end
            if (edge_aligned) begin
                @(posedge clk);
                rst_n = 1'b0;
            end else begin
                @(posedge clk); #2 rst_n = 1'b0;
            end
            s_valid = 1'b0;
            s_last = 1'b0;
            cmd_valid = 1'b0;
            repeat (2) @(negedge clk);
            rst_n = 1'b1;
            @(negedge clk);
            if (!cmd_ready || m_valid || frame_done)
                $fatal(1, "reset did not discard partial frame (edge_aligned=%0d)", edge_aligned);
        end
    endtask

    always @(posedge clk) begin
        cycle_count = cycle_count + 1;
        if (case_id >= 0 && cmd_valid && cmd_ready)
            $fdisplay(trace_fd, "C,%0d,%0d,%0d", case_id, cycle_count, cmd_mode);
        if (case_id >= 0 && s_valid && s_ready) begin
            if (inputs_seen == 0) $fdisplay(trace_fd, "S,%0d,%0d,%0d", case_id, 0, cycle_count);
            if (s_last) $fdisplay(trace_fd, "S,%0d,%0d,%0d", case_id, PIXELS-1, cycle_count);
            inputs_seen = inputs_seen + 1;
        end
        if (last_was_stalled && (!m_valid || m_data !== stalled_data ||
            m_index !== stalled_index || m_last !== stalled_last))
            $fatal(1, "output changed during backpressure");
        last_was_stalled = m_valid && !m_ready;
        if (last_was_stalled) begin
            stalled_data = m_data;
            stalled_index = m_index;
            stalled_last = m_last;
        end
        if (m_valid && m_ready) begin
            if (case_id >= 0) $fdisplay(trace_fd, "O,%0d,%0d,%02x,%0d", case_id, m_index, m_data, cycle_count);
            if (m_index !== output_count[$bits(m_index)-1:0])
                $fatal(1, "output index mismatch case=%0d expected=%0d got=%0d", case_id, output_count, m_index);
            if (m_last !== (output_count == PIXELS - 1))
                $fatal(1, "m_last mismatch case=%0d index=%0d", case_id, output_count);
            output_count = output_count + 1;
        end
    end

    // Registered trace pulses become visible just after the active edge.
    always @(posedge clk) begin
        #1;
        if (case_id >= 0 && dut.u_core.trace_mac_issue && !first_issue_written) begin
            $fdisplay(trace_fd, "I,%0d,%0d", case_id, cycle_count);
            first_issue_written = 1;
        end
        if (case_id >= 0 && dut.u_core.trace_valid) begin
            for (trace_lane = 0; trace_lane < P; trace_lane = trace_lane + 1) begin
                if (dut.u_core.trace_lane_mask[trace_lane]) begin
                    if (dut.u_core.trace_layer == 1)
                        trace_output_channel = dut.u_core.trace_channel_base + trace_lane;
                    else
                        trace_output_channel = dut.u_core.trace_channel_base;
                    $fdisplay(trace_fd, "T,%0d,%0d,%0d,%0d,%0d,%02x,%0d", case_id,
                        dut.u_core.trace_layer, trace_output_channel, dut.u_core.trace_y,
                        dut.u_core.trace_x, dut.u_core.trace_packed_data[trace_lane*8 +: 8], cycle_count);
                end
            end
        end
    end
endmodule
