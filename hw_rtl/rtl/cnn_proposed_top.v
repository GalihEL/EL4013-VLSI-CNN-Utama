`timescale 1ns/1ps

// Three-row hidden-map storage variant. The compute and ready/valid contract
// are shared by both wrappers.
module cnn_proposed_top #(
    parameter IMG_W = 64,
    parameter IMG_H = 64,
    parameter P = 8,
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
    output wire frame_done,
    output wire frame_error
);
    cnn_shared_frame_core #(
        .IMG_W(IMG_W), .IMG_H(IMG_H), .P(P), .ROW_BUFFERED(1),
        .MODE0_W1_FILE(MODE0_W1_FILE), .MODE0_B1_FILE(MODE0_B1_FILE),
        .MODE0_W2_FILE(MODE0_W2_FILE), .MODE0_B2_FILE(MODE0_B2_FILE),
        .MODE0_W3_FILE(MODE0_W3_FILE), .MODE0_B3_FILE(MODE0_B3_FILE),
        .MODE1_W1_FILE(MODE1_W1_FILE), .MODE1_B1_FILE(MODE1_B1_FILE),
        .MODE1_W2_FILE(MODE1_W2_FILE), .MODE1_B2_FILE(MODE1_B2_FILE),
        .MODE1_W3_FILE(MODE1_W3_FILE), .MODE1_B3_FILE(MODE1_B3_FILE)
    ) u_core (
        .clk(clk), .rst_n(rst_n), .cmd_valid(cmd_valid), .cmd_ready(cmd_ready), .cmd_mode(cmd_mode),
        .s_valid(s_valid), .s_ready(s_ready), .s_data(s_data), .s_last(s_last),
        .m_valid(m_valid), .m_ready(m_ready), .m_data(m_data), .m_last(m_last), .m_index(m_index),
        .busy(busy), .frame_done(frame_done), .frame_error(frame_error)
    );
endmodule
