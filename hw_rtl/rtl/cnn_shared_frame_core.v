`timescale 1ns/1ps

// Common ready/valid frame controller shared by Baseline and Proposed. Both
// use the same synchronous input/output stores and 9xP spatial MAC; the
// ablation changes only hidden-map bank depth (full maps versus three rows).
module cnn_shared_frame_core #(
    parameter IMG_W = 64,
    parameter IMG_H = 64,
    parameter P = 8,
    parameter ROW_BUFFERED = 0,
    parameter MODE0_W1_FILE = "trained_64x64/mode0_denoise_w1.mem",
    parameter MODE0_B1_FILE = "trained_64x64/mode0_denoise_b1.mem",
    parameter MODE0_W2_FILE = "trained_64x64/mode0_denoise_w2.mem",
    parameter MODE0_B2_FILE = "trained_64x64/mode0_denoise_b2.mem",
    parameter MODE0_W3_FILE = "trained_64x64/mode0_denoise_w3.mem",
    parameter MODE0_B3_FILE = "trained_64x64/mode0_denoise_b3.mem",
    parameter MODE1_W1_FILE = "trained_64x64/mode1_deblur_w1.mem",
    parameter MODE1_B1_FILE = "trained_64x64/mode1_deblur_b1.mem",
    parameter MODE1_W2_FILE = "trained_64x64/mode1_deblur_w2.mem",
    parameter MODE1_B2_FILE = "trained_64x64/mode1_deblur_b2.mem",
    parameter MODE1_W3_FILE = "trained_64x64/mode1_deblur_w3.mem",
    parameter MODE1_B3_FILE = "trained_64x64/mode1_deblur_b3.mem"
)(
    input wire clk,
    input wire rst_n,
    input wire cmd_valid,
    output wire cmd_ready,
    input wire cmd_mode,
    input wire s_valid,
    output wire s_ready,
    input wire [7:0] s_data,
    input wire s_last,
    output wire m_valid,
    input wire m_ready,
    output wire [7:0] m_data,
    output wire m_last,
    output wire [((IMG_W*IMG_H<=1)?1:$clog2(IMG_W*IMG_H))-1:0] m_index,
    output wire busy,
    output reg frame_done,
    output reg frame_error
);
    localparam PIXELS = IMG_W * IMG_H;
    localparam FULL_DEPTH = IMG_W * ((IMG_H + 2) / 3);
    localparam FULL_ADDR_W = (FULL_DEPTH <= 1) ? 1 : $clog2(FULL_DEPTH);
    localparam HIDDEN_DEPTH = ROW_BUFFERED ? IMG_W : FULL_DEPTH;
    localparam HIDDEN_ADDR_W = (HIDDEN_DEPTH <= 1) ? 1 : $clog2(HIDDEN_DEPTH);
    localparam X_W = (IMG_W <= 1) ? 1 : $clog2(IMG_W);
    localparam Y_W = (IMG_H <= 1) ? 1 : $clog2(IMG_H);
    localparam INDEX_W = (PIXELS <= 1) ? 1 : $clog2(PIXELS);
    localparam GROUP_COUNT = (8 + P - 1) / P;

    localparam S_IDLE       = 4'd0;
    localparam S_INPUT      = 4'd1;
    localparam S_SCHEDULE   = 4'd2;
    localparam S_WINDOW     = 4'd3;
    localparam S_WAIT_WINDOW= 4'd4;
    localparam S_OP         = 4'd5;
    localparam S_TERM       = 4'd6;
    localparam S_RESULT     = 4'd7;
    localparam S_READ_OUT   = 4'd8;
    localparam S_OUTPUT     = 4'd9;

    reg [3:0] state;
    reg mode_latched;
    reg [31:0] input_count;
    reg [31:0] output_count;
    reg [15:0] pipe_row;
    reg [1:0] pipe_stage;
    reg [15:0] output_x;
    reg [15:0] output_y;
    reg [3:0] output_channel;
    reg [3:0] group_base;
    reg [1:0] layer_sel;
    reg [71:0] input_window_hold;
    reg [575:0] hidden_window_hold;
    reg signed [7:0] residual_hold;

    reg signed [7:0] mode0_w1 [0:71];
    reg signed [31:0] mode0_b1 [0:7];
    reg signed [7:0] mode0_w2 [0:575];
    reg signed [31:0] mode0_b2 [0:7];
    reg signed [7:0] mode0_w3 [0:71];
    reg signed [31:0] mode0_b3 [0:0];
    reg signed [7:0] mode1_w1 [0:71];
    reg signed [31:0] mode1_b1 [0:7];
    reg signed [7:0] mode1_w2 [0:575];
    reg signed [31:0] mode1_b2 [0:7];
    reg signed [7:0] mode1_w3 [0:71];
    reg signed [31:0] mode1_b3 [0:0];

    initial begin
        $readmemh(MODE0_W1_FILE, mode0_w1); $readmemh(MODE0_B1_FILE, mode0_b1);
        $readmemh(MODE0_W2_FILE, mode0_w2); $readmemh(MODE0_B2_FILE, mode0_b2);
        $readmemh(MODE0_W3_FILE, mode0_w3); $readmemh(MODE0_B3_FILE, mode0_b3);
        $readmemh(MODE1_W1_FILE, mode1_w1); $readmemh(MODE1_B1_FILE, mode1_b1);
        $readmemh(MODE1_W2_FILE, mode1_w2); $readmemh(MODE1_B2_FILE, mode1_b2);
        $readmemh(MODE1_W3_FILE, mode1_w3); $readmemh(MODE1_B3_FILE, mode1_b3);
    end

    wire input_read_start = (state == S_WINDOW) && ((layer_sel == 2'd1) || (layer_sel == 2'd3));
    wire input_reuse_previous = (state == S_WINDOW) && (output_x != 0) &&
        ((layer_sel == 2'd1) || (layer_sel == 2'd3));
    wire hidden_reuse_previous = (state == S_WINDOW) && (output_x != 0) &&
        ((layer_sel == 2'd2) || (layer_sel == 2'd3));
    wire hidden_read_start = (state == S_WINDOW) && ((layer_sel == 2'd2) || (layer_sel == 2'd3));
    wire input_win_busy, input_win_done, input_win_valid;
    wire [71:0] input_win_data;
    wire [2:0] input_rd_en;
    wire [3*FULL_ADDR_W-1:0] input_rd_addr;
    wire [23:0] input_rd_data;
    reg [2:0] input_wr_en;
    reg [3*FULL_ADDR_W-1:0] input_wr_addr;
    reg [23:0] input_wr_data;
    reg [2:0] input_wr_mask;

    cnn_row_bank3 #(.DATA_W(8), .MASK_W(1), .ADDR_W(FULL_ADDR_W), .DEPTH(FULL_DEPTH)) u_input_store (
        .clk(clk), .rd_en(input_rd_en), .rd_addr(input_rd_addr), .rd_data(input_rd_data),
        .wr_en(input_wr_en), .wr_addr(input_wr_addr), .wr_data(input_wr_data), .wr_mask(input_wr_mask)
    );
    cnn_row_window3x3 #(.DATA_W(8), .IMG_W(IMG_W), .IMG_H(IMG_H), .RING_MODE(0), .BANK_DEPTH(FULL_DEPTH)) u_input_window (
        .clk(clk), .rst_n(rst_n), .start(input_read_start), .reuse_previous(input_reuse_previous), .center_x(output_x[X_W-1:0]), .center_y(output_y[Y_W-1:0]),
        .busy(input_win_busy), .done(input_win_done), .rd_en(input_rd_en), .rd_addr(input_rd_addr), .rd_data(input_rd_data),
        .window_valid(input_win_valid), .window_data(input_win_data)
    );

    wire [2:0] hidden_rd_en;
    wire [3*HIDDEN_ADDR_W-1:0] hidden_rd_addr;
    wire [191:0] hidden_rd_data1, hidden_rd_data2;
    wire [191:0] hidden_rd_mux = (layer_sel == 2'd2) ? hidden_rd_data1 : hidden_rd_data2;
    reg [2:0] hidden_wr_en1, hidden_wr_en2;
    reg [3*HIDDEN_ADDR_W-1:0] hidden_wr_addr1, hidden_wr_addr2;
    reg [191:0] hidden_wr_data1, hidden_wr_data2;
    reg [23:0] hidden_wr_mask1, hidden_wr_mask2;
    wire hidden_win_busy, hidden_win_done, hidden_win_valid;
    wire [575:0] hidden_win_data;

    cnn_row_bank3 #(.DATA_W(64), .MASK_W(8), .ADDR_W(HIDDEN_ADDR_W), .DEPTH(HIDDEN_DEPTH)) u_hidden1_store (
        .clk(clk), .rd_en((layer_sel==2'd2) ? hidden_rd_en : 3'b000), .rd_addr(hidden_rd_addr), .rd_data(hidden_rd_data1),
        .wr_en(hidden_wr_en1[2:0]), .wr_addr(hidden_wr_addr1), .wr_data(hidden_wr_data1), .wr_mask(hidden_wr_mask1)
    );
    cnn_row_bank3 #(.DATA_W(64), .MASK_W(8), .ADDR_W(HIDDEN_ADDR_W), .DEPTH(HIDDEN_DEPTH)) u_hidden2_store (
        .clk(clk), .rd_en((layer_sel==2'd3) ? hidden_rd_en : 3'b000), .rd_addr(hidden_rd_addr), .rd_data(hidden_rd_data2),
        .wr_en(hidden_wr_en2[2:0]), .wr_addr(hidden_wr_addr2), .wr_data(hidden_wr_data2), .wr_mask(hidden_wr_mask2)
    );
    cnn_row_window3x3 #(.DATA_W(64), .IMG_W(IMG_W), .IMG_H(IMG_H), .RING_MODE(ROW_BUFFERED), .BANK_DEPTH(HIDDEN_DEPTH)) u_hidden_window (
        .clk(clk), .rst_n(rst_n), .start(hidden_read_start), .reuse_previous(hidden_reuse_previous), .center_x(output_x[X_W-1:0]), .center_y(output_y[Y_W-1:0]),
        .busy(hidden_win_busy), .done(hidden_win_done), .rd_en(hidden_rd_en), .rd_addr(hidden_rd_addr), .rd_data(hidden_rd_mux),
        .window_valid(hidden_win_valid), .window_data(hidden_win_data)
    );
    reg [2:0] output_rd_en;
    reg [3*FULL_ADDR_W-1:0] output_rd_addr;
    wire [23:0] output_rd_data;
    reg [2:0] output_wr_en;
    reg [3*FULL_ADDR_W-1:0] output_wr_addr;
    reg [23:0] output_wr_data;
    reg [2:0] output_wr_mask;
    cnn_row_bank3 #(.DATA_W(8), .MASK_W(1), .ADDR_W(FULL_ADDR_W), .DEPTH(FULL_DEPTH)) u_output_store (
        .clk(clk), .rd_en(output_rd_en), .rd_addr(output_rd_addr), .rd_data(output_rd_data),
        .wr_en(output_wr_en), .wr_addr(output_wr_addr), .wr_data(output_wr_data), .wr_mask(output_wr_mask)
    );

    wire spatial_op_ready, spatial_term_ready, spatial_result_valid;
    wire [P*8-1:0] spatial_result_data;
    reg spatial_op_valid, spatial_op_reduce;
    reg [P*32-1:0] spatial_bias_data;
    reg spatial_apply_relu;
    reg [P*8-1:0] spatial_residual_data;
    reg spatial_term_valid, spatial_term_first, spatial_term_last;
    reg [9*P*8-1:0] spatial_term_data, spatial_weight_data;
    wire spatial_result_ready = (state == S_RESULT);
    cnn_spatial_mac #(.P(P)) u_spatial_mac (
        .clk(clk), .rst_n(rst_n), .op_valid(spatial_op_valid), .op_ready(spatial_op_ready), .op_reduce(spatial_op_reduce),
        .bias_data(spatial_bias_data), .apply_relu(spatial_apply_relu), .residual_data(spatial_residual_data),
        .term_valid(spatial_term_valid), .term_ready(spatial_term_ready), .term_first(spatial_term_first), .term_last(spatial_term_last),
        .term_data(spatial_term_data), .weight_data(spatial_weight_data), .result_valid(spatial_result_valid),
        .result_ready(spatial_result_ready), .result_data(spatial_result_data)
    );

    reg [63:0] hidden_write_word;
    reg [7:0] hidden_write_mask;
    integer lane_index, tap_index, selected_channel, weight_index;
    reg [3:0] engine_group_base, engine_channel;
    reg launch_next_op;
    integer input_row, input_col, selected_bank, selected_addr;
    integer out_row, out_col, out_bank, out_addr;
    integer pipe_next;

    always @* begin
        input_wr_en = 0; input_wr_addr = 0; input_wr_data = 0; input_wr_mask = 0;
        if (state == S_INPUT && s_valid && s_ready) begin
            input_row = input_count / IMG_W;
            input_col = input_count % IMG_W;
            selected_bank = input_row % 3;
            selected_addr = (input_row / 3) * IMG_W + input_col;
            input_wr_en[selected_bank] = 1'b1;
            input_wr_addr[selected_bank*FULL_ADDR_W +: FULL_ADDR_W] = selected_addr[FULL_ADDR_W-1:0];
            input_wr_data[selected_bank*8 +: 8] = s_data - 8'd128;
            input_wr_mask[selected_bank] = 1'b1;
        end

        hidden_wr_en1 = 0; hidden_wr_en2 = 0;
        hidden_wr_addr1 = 0; hidden_wr_addr2 = 0;
        hidden_wr_data1 = 0; hidden_wr_data2 = 0;
        hidden_wr_mask1 = 0; hidden_wr_mask2 = 0;
        hidden_write_word = 0; hidden_write_mask = 0;
        if (state == S_RESULT && spatial_result_valid && spatial_result_ready && layer_sel == 2'd1) begin
            for (lane_index = 0; lane_index < P; lane_index = lane_index + 1) begin
                selected_channel = engine_group_base + lane_index;
                if (selected_channel < 8) begin
                    hidden_write_word[selected_channel*8 +: 8] = spatial_result_data[lane_index*8 +: 8];
                    hidden_write_mask[selected_channel] = 1'b1;
                end
            end
            selected_bank = output_y % 3;
            selected_addr = ROW_BUFFERED ? output_x : (output_y / 3) * IMG_W + output_x;
            hidden_wr_en1[selected_bank] = 1'b1;
            hidden_wr_addr1[selected_bank*HIDDEN_ADDR_W +: HIDDEN_ADDR_W] = selected_addr[HIDDEN_ADDR_W-1:0];
            hidden_wr_data1[selected_bank*64 +: 64] = hidden_write_word;
            hidden_wr_mask1[selected_bank*8 +: 8] = hidden_write_mask;
        end else if (state == S_RESULT && spatial_result_valid && spatial_result_ready && layer_sel == 2'd2) begin
            selected_bank = output_y % 3;
            selected_addr = ROW_BUFFERED ? output_x : (output_y / 3) * IMG_W + output_x;
            hidden_wr_en2[selected_bank] = 1'b1;
            hidden_wr_addr2[selected_bank*HIDDEN_ADDR_W +: HIDDEN_ADDR_W] = selected_addr[HIDDEN_ADDR_W-1:0];
            hidden_wr_data2[selected_bank*64 +: 64] = {56'd0, spatial_result_data[7:0]} << (output_channel*8);
            hidden_wr_mask2[selected_bank*8 +: 8] = (8'b1 << output_channel);
        end

        output_wr_en = 0; output_wr_addr = 0; output_wr_data = 0; output_wr_mask = 0;
        if (state == S_RESULT && spatial_result_valid && spatial_result_ready && layer_sel == 2'd3) begin
            out_bank = output_y % 3;
            out_addr = (output_y / 3) * IMG_W + output_x;
            output_wr_en[out_bank] = 1'b1;
            output_wr_addr[out_bank*FULL_ADDR_W +: FULL_ADDR_W] = out_addr[FULL_ADDR_W-1:0];
            output_wr_data[out_bank*8 +: 8] = spatial_result_data[7:0];
            output_wr_mask[out_bank] = 1'b1;
        end

        output_rd_en = 0; output_rd_addr = 0;
        if (state == S_READ_OUT) begin
            out_row = output_count / IMG_W;
            out_col = output_count % IMG_W;
            out_bank = out_row % 3;
            out_addr = (out_row / 3) * IMG_W + out_col;
            output_rd_en[out_bank] = 1'b1;
            output_rd_addr[out_bank*FULL_ADDR_W +: FULL_ADDR_W] = out_addr[FULL_ADDR_W-1:0];
        end

        launch_next_op = 1'b0;
        engine_group_base = group_base;
        engine_channel = output_channel;
        if (state == S_RESULT && spatial_result_valid && spatial_result_ready) begin
            if (layer_sel == 2'd1 && (group_base + P < 8)) begin
                launch_next_op = 1'b1;
                engine_group_base = group_base + P;
            end else if (layer_sel == 2'd2 && output_channel < 7) begin
                launch_next_op = 1'b1;
                engine_group_base = 0;
                engine_channel = output_channel + 1'b1;
            end
        end
        spatial_op_valid = (state == S_OP) || launch_next_op;
        spatial_op_reduce = (layer_sel != 2'd1);
        spatial_apply_relu = (layer_sel != 2'd3);
        spatial_bias_data = 0;
        spatial_residual_data = 0;
        for (lane_index=0; lane_index<P; lane_index=lane_index+1) begin
            selected_channel = engine_group_base + lane_index;
            if (layer_sel == 2'd1 && selected_channel < 8) begin
                if (mode_latched)
                    spatial_bias_data[lane_index*32 +: 32] = mode1_b1[selected_channel];
                else
                    spatial_bias_data[lane_index*32 +: 32] = mode0_b1[selected_channel];
            end
        end
        if (layer_sel == 2'd2) begin
            if (mode_latched) spatial_bias_data[31:0] = mode1_b2[engine_channel];
            else spatial_bias_data[31:0] = mode0_b2[engine_channel];
        end else if (layer_sel == 2'd3) begin
            if (mode_latched) spatial_bias_data[31:0] = mode1_b3[0];
            else spatial_bias_data[31:0] = mode0_b3[0];
            spatial_residual_data[7:0] = residual_hold;
        end
        spatial_term_valid = (state == S_TERM) || (state == S_OP) || launch_next_op;
        spatial_term_first = (state == S_OP) || launch_next_op || (group_base == 0);
        spatial_term_last = (layer_sel == 2'd1) || (engine_group_base + P >= 8);
        spatial_term_data = 0; spatial_weight_data = 0;
        for (tap_index=0; tap_index<9; tap_index=tap_index+1) begin
            for (lane_index=0; lane_index<P; lane_index=lane_index+1) begin
                selected_channel = engine_group_base + lane_index;
                if (layer_sel == 2'd1) begin
                    spatial_term_data[(tap_index*P+lane_index)*8 +: 8] = input_window_hold[tap_index*8 +: 8];
                    weight_index = selected_channel*9 + tap_index;
                    if (selected_channel < 8) begin
                        if (mode_latched) spatial_weight_data[(tap_index*P+lane_index)*8 +: 8] = mode1_w1[weight_index];
                        else spatial_weight_data[(tap_index*P+lane_index)*8 +: 8] = mode0_w1[weight_index];
                    end
                end else begin
                    if (selected_channel < 8)
                        spatial_term_data[(tap_index*P+lane_index)*8 +: 8] = hidden_window_hold[(tap_index*64 + selected_channel*8) +: 8];
                    if (layer_sel == 2'd2)
                        weight_index = engine_channel*72 + selected_channel*9 + tap_index;
                    else
                        weight_index = selected_channel*9 + tap_index;
                    if (selected_channel < 8) begin
                        if (mode_latched) begin
                            if (layer_sel == 2'd2) spatial_weight_data[(tap_index*P+lane_index)*8 +: 8] = mode1_w2[weight_index];
                            else spatial_weight_data[(tap_index*P+lane_index)*8 +: 8] = mode1_w3[weight_index];
                        end else begin
                            if (layer_sel == 2'd2) spatial_weight_data[(tap_index*P+lane_index)*8 +: 8] = mode0_w2[weight_index];
                            else spatial_weight_data[(tap_index*P+lane_index)*8 +: 8] = mode0_w3[weight_index];
                        end
                    end
                end
            end
        end
    end

    reg trace_valid, trace_mac_issue;
    reg [1:0] trace_layer;
    reg [15:0] trace_y, trace_x;
    reg [3:0] trace_channel, trace_channel_base;
    reg [P-1:0] trace_lane_mask;
    reg [P*8-1:0] trace_packed_data;
    reg signed [7:0] trace_data;

    assign cmd_ready = (state == S_IDLE);
    assign s_ready = (state == S_INPUT);
    assign m_valid = (state == S_OUTPUT);
    assign m_last = m_valid && (output_count == PIXELS-1);
    assign m_index = output_count[INDEX_W-1:0];
    assign busy = (state != S_IDLE);
    reg [7:0] selected_output_byte;
    always @* begin
        case ((output_count / IMG_W) % 3)
            0: selected_output_byte = output_rd_data[7:0];
            1: selected_output_byte = output_rd_data[15:8];
            default: selected_output_byte = output_rd_data[23:16];
        endcase
    end
    assign m_data = selected_output_byte + 8'd128;

    integer lane_seq;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= S_IDLE; mode_latched <= 0; input_count <= 0; output_count <= 0;
            pipe_row <= 0; pipe_stage <= 1; output_x <= 0; output_y <= 0;
            output_channel <= 0; group_base <= 0; layer_sel <= 0;
            input_window_hold <= 0; hidden_window_hold <= 0; residual_hold <= 0;
            frame_done <= 0; frame_error <= 0;
            trace_valid <= 0; trace_mac_issue <= 0; trace_layer <= 0; trace_y <= 0; trace_x <= 0;
            trace_channel <= 0; trace_channel_base <= 0; trace_lane_mask <= 0; trace_packed_data <= 0; trace_data <= 0;
        end else begin
            frame_done <= 0; trace_valid <= 0; trace_mac_issue <= 0;
            case (state)
                S_IDLE: if (cmd_valid && cmd_ready) begin
                    mode_latched <= cmd_mode; input_count <= 0; output_count <= 0;
                    pipe_row <= 0; pipe_stage <= 1; frame_error <= 0; state <= S_INPUT;
                end
                S_INPUT: if (s_valid && s_ready) begin
                    if (s_last != (input_count == PIXELS-1)) begin
                        frame_error <= 1; input_count <= 0; state <= S_IDLE;
                    end else if (input_count == PIXELS-1) begin
                        input_count <= 0; pipe_row <= 0; pipe_stage <= 1; state <= S_SCHEDULE;
                    end else input_count <= input_count + 1'b1;
                end
                S_SCHEDULE: begin
                    if (pipe_stage == 1 && pipe_row < IMG_H) begin
                        layer_sel <= 1; output_y <= pipe_row; output_x <= 0;
                        output_channel <= 0; group_base <= 0; state <= S_WINDOW;
                    end else if (pipe_stage == 2 && pipe_row >= 1 && pipe_row <= IMG_H) begin
                        layer_sel <= 2; output_y <= pipe_row-1; output_x <= 0;
                        output_channel <= 0; group_base <= 0; state <= S_WINDOW;
                    end else if (pipe_stage == 3 && pipe_row >= 2 && pipe_row <= IMG_H+1) begin
                        layer_sel <= 3; output_y <= pipe_row-2; output_x <= 0;
                        output_channel <= 0; group_base <= 0; state <= S_WINDOW;
                    end else if (pipe_stage < 3) pipe_stage <= pipe_stage + 1'b1;
                    else if (pipe_row < IMG_H+1) begin pipe_row <= pipe_row+1'b1; pipe_stage <= 1; end
                    else begin output_count <= 0; state <= S_READ_OUT; end
                end
                S_WINDOW: state <= S_WAIT_WINDOW;
                S_WAIT_WINDOW: begin
                    if (((layer_sel==1 || layer_sel==3) && input_win_done) &&
                        ((layer_sel==2 || layer_sel==3) && hidden_win_done)) begin
                        if (layer_sel==1) input_window_hold <= input_win_data;
                        else hidden_window_hold <= hidden_win_data;
                        if (layer_sel==3) residual_hold <= input_win_data[4*8 +: 8];
                        if (layer_sel==1 || layer_sel==3) input_window_hold <= input_win_data;
                        group_base <= 0; state <= S_OP;
                    end else if (layer_sel==1 && input_win_done) begin
                        input_window_hold <= input_win_data; group_base <= 0; state <= S_OP;
                    end else if (layer_sel==2 && hidden_win_done) begin
                        hidden_window_hold <= hidden_win_data; group_base <= 0; state <= S_OP;
                    end
                end
                S_OP: if (spatial_op_valid && spatial_op_ready && spatial_term_ready) begin
                    trace_mac_issue <= 1'b1;
                    if (spatial_term_last) state <= S_RESULT;
                    else begin group_base <= group_base + P; state <= S_TERM; end
                end
                S_TERM: if (spatial_term_valid && spatial_term_ready) begin
                    if (spatial_term_first) trace_mac_issue <= 1'b1;
                    if (spatial_term_last) state <= S_RESULT;
                    else group_base <= group_base + P;
                end
                S_RESULT: if (spatial_result_valid) begin
                    trace_valid <= 1; trace_layer <= layer_sel; trace_y <= output_y; trace_x <= output_x;
                    trace_packed_data <= spatial_result_data; trace_data <= spatial_result_data[7:0];
                    if (layer_sel == 1) begin
                        trace_channel_base <= group_base; trace_lane_mask <= {P{1'b1}};
                        trace_channel <= group_base;
                        if (group_base + P < 8) begin
                            if (launch_next_op && spatial_op_ready && spatial_term_ready) begin
                                group_base <= group_base + P;
                                state <= spatial_term_last ? S_RESULT : S_TERM;
                                trace_mac_issue <= 1'b1;
                            end else begin group_base <= group_base + P; state <= S_OP; end
                        end else if (output_x + 1 < IMG_W) begin output_x <= output_x + 1'b1; group_base <= 0; state <= S_WINDOW; end
                        else begin pipe_stage <= 2; group_base <= 0; state <= S_SCHEDULE; end
                    end else if (layer_sel == 2) begin
                        trace_channel <= output_channel; trace_channel_base <= output_channel; trace_lane_mask <= {{(P-1){1'b0}},1'b1};
                        if (output_channel < 7) begin
                            if (launch_next_op && spatial_op_ready && spatial_term_ready) begin
                                output_channel <= output_channel + 1'b1;
                                group_base <= spatial_term_last ? 0 : P;
                                state <= spatial_term_last ? S_RESULT : S_TERM;
                                trace_mac_issue <= 1'b1;
                            end else begin output_channel <= output_channel + 1'b1; group_base <= 0; state <= S_OP; end
                        end else if (output_x + 1 < IMG_W) begin output_x <= output_x + 1'b1; output_channel <= 0; group_base <= 0; state <= S_WINDOW; end
                        else begin pipe_stage <= 3; output_channel <= 0; group_base <= 0; state <= S_SCHEDULE; end
                    end else begin
                        trace_channel <= 0; trace_channel_base <= 0; trace_lane_mask <= {{(P-1){1'b0}},1'b1};
                        if (output_x + 1 < IMG_W) begin output_x <= output_x + 1'b1; group_base <= 0; state <= S_WINDOW; end
                        else begin pipe_stage <= 1; pipe_row <= pipe_row + 1'b1; group_base <= 0; state <= S_SCHEDULE; end
                    end
                end
                S_READ_OUT: state <= S_OUTPUT;
                S_OUTPUT: if (m_valid && m_ready) begin
                    if (m_last) begin state <= S_IDLE; frame_done <= 1; end
                    else begin output_count <= output_count + 1'b1; state <= S_READ_OUT; end
                end
                default: state <= S_IDLE;
            endcase
        end
    end
endmodule

