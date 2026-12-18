`timescale 1ns / 1ps

module cnn_top #(
    parameter IMG_W  = 8,   // Ubah ke 64 saat synthesis/implementasi penuh
    parameter IMG_H  = 8,
    parameter ADDR_W = 12,
    parameter SHIFT  = 7
)(
    input  wire              clk,
    input  wire              rst_n,
    input  wire              start,
    input  wire              mode_sel,     // 0: Denoising, 1: Deblurring
    input  wire [2:0]        filter_sel,   // Pilih filter 0..7
    input  wire              apply_relu,   // 1: Conv1/Conv2, 0: Conv3

    // Antarmuka Streaming Input Piksel
    input  wire              pix_valid_in,
    input  wire signed [7:0] pix_in,

    // Antarmuka Baca Hasil dari Feature-Map BRAM
    input  wire [ADDR_W-1:0] out_rd_addr,
    output wire signed [7:0] out_rd_data,

    // Status
    output reg               busy,
    output reg               done,
    output wire              pix_ready
);

    // State FSM
    localparam S_IDLE   = 2'd0;
    localparam S_LOAD_W = 2'd1;
    localparam S_RUN    = 2'd2;
    localparam S_DONE   = 2'd3;

    reg [1:0] state;
    assign pix_ready = (state == S_RUN);

    reg       mode_latched;
    reg [2:0] filter_latched;
    reg [3:0] load_cnt;

    // Register 9 bobot & 1 bias aktif
    reg signed [7:0]  w_reg [0:8];
    reg signed [31:0] b_reg;

    // Sinyal Dual-Mode Weight ROM
    wire [6:0]        w_addr = (filter_latched * 7'd9) + load_cnt[3:0];
    wire [2:0]        b_addr = filter_latched;
    wire signed [7:0] rom_w_out;
    wire signed [31:0] rom_b_out;

    weight_rom_dual u_wrom (
        .clk(clk),
        .mode_sel(mode_latched),
        .w_addr(w_addr),
        .b_addr(b_addr),
        .weight_out(rom_w_out),
        .bias_out(rom_b_out)
    );

    // Sinyal Line Buffer 3x3
    wire signed [7:0] w00, w01, w02, w10, w11, w12, w20, w21, w22;
    wire              win_valid;

    line_buffer_3x3 #(.IMG_W(IMG_W), .IMG_H(IMG_H)) u_lb (
        .clk(clk),
        .rst_n(rst_n && (state != S_IDLE)),
        .valid_in((state == S_RUN) && pix_valid_in),
        .pixel_in(pix_in),
        .w00(w00), .w01(w01), .w02(w02),
        .w10(w10), .w11(w11), .w12(w12),
        .w20(w20), .w21(w21), .w22(w22),
        .window_valid(win_valid)
    );

    // Sinyal Shared Conv PE (MAC 3x3 + ReLU & Saturasi)
    wire signed [7:0] pe_out;
    wire              pe_valid;

    conv_pe #(.SHIFT(SHIFT)) u_pe (
        .clk(clk),
        .rst_n(rst_n),
        .valid_in(win_valid),
        .apply_relu(apply_relu),
        .p0(w00), .p1(w01), .p2(w02),
        .p3(w10), .p4(w11), .p5(w12),
        .p6(w20), .p7(w21), .p8(w22),
        .w0(w_reg[0]), .w1(w_reg[1]), .w2(w_reg[2]),
        .w3(w_reg[3]), .w4(w_reg[4]), .w5(w_reg[5]),
        .w6(w_reg[6]), .w7(w_reg[7]), .w8(w_reg[8]),
        .bias(b_reg),
        .pe_out(pe_out),
        .valid_out(pe_valid)
    );

    // Sinyal Feature-Map BRAM
    reg [ADDR_W-1:0] wr_addr;
    localparam TOTAL_VALID_OUT = (IMG_W - 2) * (IMG_H - 2);

    feature_map_bram #(.DEPTH(1 << ADDR_W), .ADDR_W(ADDR_W)) u_fmbuf (
        .clk(clk),
        .wr_en(pe_valid),
        .wr_addr(wr_addr),
        .wr_data(pe_out),
        .rd_addr(out_rd_addr),
        .rd_data(out_rd_data)
    );

    // Top-Level FSM Controller
    integer i;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state          <= S_IDLE;
            busy           <= 1'b0;
            done           <= 1'b0;
            mode_latched   <= 1'b0;
            filter_latched <= 3'd0;
            load_cnt       <= 4'd0;
            wr_addr        <= {ADDR_W{1'b0}};
            b_reg          <= 32'sd0;
            for (i = 0; i < 9; i = i + 1) w_reg[i] <= 8'sd0;
        end else begin
            done <= 1'b0;
            case (state)
                S_IDLE: begin
                    busy    <= 1'b0;
                    wr_addr <= {ADDR_W{1'b0}};
                    if (start) begin
                        mode_latched   <= mode_sel;
                        filter_latched <= filter_sel;
                        load_cnt       <= 4'd0;
                        busy           <= 1'b1;
                        state          <= S_LOAD_W;
                    end
                end

                S_LOAD_W: begin
                    // ROM punya latensi 1 clock: simpan hasil bacaan siklus sebelumnya
                    if (load_cnt > 4'd0) begin
                        w_reg[load_cnt - 4'd1] <= rom_w_out;
                        if (load_cnt == 4'd1) b_reg <= rom_b_out;
                    end
                    if (load_cnt == 4'd9) begin
                        state <= S_RUN;
                    end else begin
                        load_cnt <= load_cnt + 4'd1;
                    end
                end

                S_RUN: begin
                    if (pe_valid) begin
                        if (wr_addr == TOTAL_VALID_OUT - 1) begin
                            state <= S_DONE;
                        end else begin
                            wr_addr <= wr_addr + 1'b1;
                        end
                    end
                end

                S_DONE: begin
                    busy  <= 1'b0;
                    done  <= 1'b1;
                    state <= S_IDLE;
                end
            endcase
        end
    end

endmodule