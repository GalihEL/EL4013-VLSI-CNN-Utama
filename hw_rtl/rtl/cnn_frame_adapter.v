`timescale 1ns / 1ps

// Frame-level ready/valid transport seam around a CNN core. The host supplies
// one mode command, exactly IMG_W*IMG_H row-major bytes, then accepts the same
// number of result bytes. `last` is checked at both boundaries. This module
// adds no frame storage and never changes a stalled payload.
module cnn_frame_adapter #(
    parameter IMG_W = 64,
    parameter IMG_H = 64,
    parameter INDEX_W = (IMG_W*IMG_H <= 1) ? 1 : $clog2(IMG_W*IMG_H)
)(
    input wire clk,
    input wire rst_n,

    input wire host_cmd_valid,
    output wire host_cmd_ready,
    input wire host_cmd_mode,

    input wire host_s_valid,
    output wire host_s_ready,
    input wire [7:0] host_s_data,
    input wire host_s_last,

    output wire host_m_valid,
    input wire host_m_ready,
    output wire [7:0] host_m_data,
    output wire host_m_last,
    output wire [INDEX_W-1:0] host_m_index,

    output reg frame_done,
    output reg frame_error,

    output wire core_cmd_valid,
    input wire core_cmd_ready,
    output wire core_cmd_mode,
    output wire core_s_valid,
    input wire core_s_ready,
    output wire [7:0] core_s_data,
    output wire core_s_last,
    input wire core_m_valid,
    output wire core_m_ready,
    input wire [7:0] core_m_data,
    input wire core_m_last,
    input wire [INDEX_W-1:0] core_m_index
);
    localparam PIXELS = IMG_W * IMG_H;
    localparam CNT_W = (PIXELS <= 1) ? 1 : $clog2(PIXELS + 1);
    localparam ST_IDLE = 3'd0;
    localparam ST_COMMAND = 3'd1;
    localparam ST_INPUT = 3'd2;
    localparam ST_OUTPUT = 3'd3;
    localparam ST_ERROR = 3'd4;

    reg [2:0] state;
    reg mode_latched;
    reg [CNT_W-1:0] input_count;
    reg [CNT_W-1:0] output_count;

    assign host_cmd_ready = (state == ST_IDLE) && core_cmd_ready;
    assign core_cmd_valid = (state == ST_COMMAND);
    assign core_cmd_mode = mode_latched;
    assign host_s_ready = (state == ST_INPUT) && core_s_ready;
    assign core_s_valid = host_s_valid && (state == ST_INPUT);
    assign core_s_data = host_s_data;
    assign core_s_last = host_s_last;

    assign host_m_valid = (state == ST_OUTPUT) && core_m_valid;
    assign core_m_ready = (state == ST_OUTPUT) && host_m_ready;
    assign host_m_data = core_m_data;
    assign host_m_last = core_m_last;
    assign host_m_index = core_m_index;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= ST_IDLE;
            mode_latched <= 1'b0;
            input_count <= {CNT_W{1'b0}};
            output_count <= {CNT_W{1'b0}};
            frame_done <= 1'b0;
            frame_error <= 1'b0;
        end else begin
            frame_done <= 1'b0;
            if (host_cmd_valid && host_cmd_ready) begin
                mode_latched <= host_cmd_mode;
                frame_error <= 1'b0;
                state <= ST_COMMAND;
            end

            if ((state == ST_COMMAND) && core_cmd_ready) begin
                input_count <= {CNT_W{1'b0}};
                output_count <= {CNT_W{1'b0}};
                state <= ST_INPUT;
            end

            if ((state == ST_INPUT) && host_s_valid && host_s_ready) begin
                if (host_s_last != (input_count == PIXELS-1)) begin
                    frame_error <= 1'b1;
                    state <= ST_ERROR;
                end else if (input_count == PIXELS-1) begin
                    input_count <= {CNT_W{1'b0}};
                    state <= ST_OUTPUT;
                end else begin
                    input_count <= input_count + 1'b1;
                end
            end

            if ((state == ST_OUTPUT) && core_m_valid && host_m_ready) begin
                if ((core_m_last != (output_count == PIXELS-1)) ||
                    (core_m_index != output_count[INDEX_W-1:0])) begin
                    frame_error <= 1'b1;
                    state <= ST_ERROR;
                end else if (output_count == PIXELS-1) begin
                    output_count <= {CNT_W{1'b0}};
                    frame_done <= 1'b1;
                    state <= ST_IDLE;
                end else begin
                    output_count <= output_count + 1'b1;
                end
            end
        end
    end
endmodule
