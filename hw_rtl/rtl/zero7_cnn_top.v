`timescale 1ns / 1ps

// ZERO7 SPI0 wrapper. Transactions are byte batched while CS_n stays low:
//   0xA0 | mode, then exactly IMG_W*IMG_H input bytes
//   0xC0, then exactly IMG_W*IMG_H dummy bytes while output is read on MISO.
// Inputs are synchronized into the PLL core domain; no GPIO-per-pixel calls.
module zero7_cnn_top #(
    parameter IMG_W = 64,
    parameter IMG_H = 64,
    parameter P = 8,
    parameter SIM_BYPASS_PLL = 0
)(
    input wire clk,             // ZERO7 X1 CLK20M, package pin B13
    input wire btn,             // R4 pushbutton; assumed active-low reset
    input wire rp_gpio11,       // J6 Pi GPIO11 / SPI0 SCLK
    input wire rp_gpio10,       // J6 Pi GPIO10 / SPI0 MOSI
    output wire rp_gpio9,       // J6 Pi GPIO9 / SPI0 MISO
    input wire rp_gpio8,        // J6 Pi GPIO8 / SPI0 CE0, active-low CS
    output wire rp_gpio22,      // J6 Pi GPIO22: high while result beat ready
    output wire led_left,       // R3 status: busy
    output wire led_right       // R2 status: protocol/core error
);
    localparam PIXELS = IMG_W * IMG_H;
    localparam CNT_W = (PIXELS <= 1) ? 1 : $clog2(PIXELS + 1);
    localparam INDEX_W = (PIXELS <= 1) ? 1 : $clog2(PIXELS);

    wire reset_n = btn;
    wire core_clk;
    wire core_reset_n;
    wire pll_locked;
    zero7_clocking #(.SIM_BYPASS_PLL(SIM_BYPASS_PLL)) u_clocking (
        .clk20(clk), .reset_n(reset_n), .core_clk(core_clk),
        .core_reset_n(core_reset_n), .pll_locked(pll_locked)
    );

    // Two-flop synchronizers for the asynchronous SPI pins. The SPI master
    // must leave the default 1 MHz divider in place; core clock is 50 MHz.
    reg cs_meta, cs_sync;
    reg cs_prev;
    reg sclk_meta, sclk_sync, sclk_prev;
    reg mosi_meta, mosi_sync;
    always @(posedge core_clk or negedge core_reset_n) begin
        if (!core_reset_n) begin
            cs_meta <= 1'b1; cs_sync <= 1'b1;
            cs_prev <= 1'b1;
            sclk_meta <= 1'b0; sclk_sync <= 1'b0; sclk_prev <= 1'b0;
            mosi_meta <= 1'b0; mosi_sync <= 1'b0;
        end else begin
            cs_meta <= rp_gpio8; cs_sync <= cs_meta;
            cs_prev <= cs_sync;
            sclk_meta <= rp_gpio11; sclk_sync <= sclk_meta;
            sclk_prev <= sclk_sync;
            mosi_meta <= rp_gpio10; mosi_sync <= mosi_meta;
        end
    end
    wire spi_rise = sclk_sync && !sclk_prev;
    wire spi_fall = !sclk_sync && sclk_prev;
    wire cs_fall = cs_prev && !cs_sync;
    wire cs_rise = !cs_prev && cs_sync;

    reg [7:0] rx_shift;
    reg [2:0] rx_bit_count;
    reg opcode_seen;
    reg write_mode;
    reg read_mode;
    reg [CNT_W-1:0] input_byte_count;
    reg host_cmd_valid;
    reg host_cmd_mode;
    reg host_s_valid;
    reg [7:0] host_s_data;
    reg host_s_last;
    reg error_sticky;

    wire host_cmd_ready;
    wire host_s_ready;
    wire host_m_valid;
    wire host_m_ready;
    wire [7:0] host_m_data;
    wire host_m_last;
    wire [INDEX_W-1:0] host_m_index;
    wire frame_done;
    wire frame_error;
    wire core_busy;

    reg [7:0] tx_shift;
    reg tx_active;
    reg tx_consume_pending;
    reg [2:0] tx_bit_count;
    assign rp_gpio9 = read_mode && tx_active ? tx_shift[7] : 1'b0;
    assign rp_gpio22 = host_m_valid;
    assign led_left = core_busy;
    assign led_right = error_sticky | frame_error;

    wire core_cmd_valid, core_cmd_ready, core_cmd_mode;
    wire core_s_valid, core_s_ready, core_s_last;
    wire [7:0] core_s_data;
    wire core_m_valid, core_m_ready, core_m_last;
    wire [7:0] core_m_data;
    wire [INDEX_W-1:0] core_m_index;
    wire core_frame_done;
    wire core_frame_error;

    cnn_frame_adapter #(.IMG_W(IMG_W), .IMG_H(IMG_H), .INDEX_W(INDEX_W)) u_transport (
        .clk(core_clk), .rst_n(core_reset_n),
        .host_cmd_valid(host_cmd_valid), .host_cmd_ready(host_cmd_ready), .host_cmd_mode(host_cmd_mode),
        .host_s_valid(host_s_valid), .host_s_ready(host_s_ready), .host_s_data(host_s_data), .host_s_last(host_s_last),
        .host_m_valid(host_m_valid), .host_m_ready(host_m_ready), .host_m_data(host_m_data), .host_m_last(host_m_last), .host_m_index(host_m_index),
        .frame_done(frame_done), .frame_error(frame_error),
        .core_cmd_valid(core_cmd_valid), .core_cmd_ready(core_cmd_ready), .core_cmd_mode(core_cmd_mode),
        .core_s_valid(core_s_valid), .core_s_ready(core_s_ready), .core_s_data(core_s_data), .core_s_last(core_s_last),
        .core_m_valid(core_m_valid), .core_m_ready(core_m_ready), .core_m_data(core_m_data), .core_m_last(core_m_last), .core_m_index(core_m_index)
    );

    cnn_proposed_top #(.IMG_W(IMG_W), .IMG_H(IMG_H), .P(P)) u_cnn (
        .clk(core_clk), .rst_n(core_reset_n),
        .cmd_valid(core_cmd_valid), .cmd_ready(core_cmd_ready), .cmd_mode(core_cmd_mode),
        .s_valid(core_s_valid), .s_ready(core_s_ready), .s_data(core_s_data), .s_last(core_s_last),
        .m_valid(core_m_valid), .m_ready(core_m_ready), .m_data(core_m_data), .m_last(core_m_last), .m_index(core_m_index),
        .busy(core_busy), .frame_done(core_frame_done), .frame_error(core_frame_error)
    );

    // The command is one byte per SPI transaction; valid remains held until
    // accepted. Input byte cadence is many core clocks, so each synchronized
    // completion can be consumed before the next byte arrives.
    assign host_m_ready = read_mode && tx_active && spi_rise && (rx_bit_count == 3'd7);
    always @(posedge core_clk or negedge core_reset_n) begin
        if (!core_reset_n) begin
            rx_shift <= 8'd0;
            rx_bit_count <= 3'd0;
            opcode_seen <= 1'b0;
            write_mode <= 1'b0;
            read_mode <= 1'b0;
            input_byte_count <= {CNT_W{1'b0}};
            host_cmd_valid <= 1'b0;
            host_cmd_mode <= 1'b0;
            host_s_valid <= 1'b0;
            host_s_data <= 8'd0;
            host_s_last <= 1'b0;
            error_sticky <= 1'b0;
            tx_shift <= 8'd0;
            tx_active <= 1'b0;
            tx_consume_pending <= 1'b0;
            tx_bit_count <= 3'd0;
        end else begin
            host_cmd_valid <= 1'b0;
            if (host_s_valid && host_s_ready) host_s_valid <= 1'b0;

            if (cs_fall) begin
                rx_bit_count <= 3'd0;
                rx_shift <= 8'd0;
                opcode_seen <= 1'b0;
                write_mode <= 1'b0;
                read_mode <= 1'b0;
                tx_active <= 1'b0;
                tx_consume_pending <= 1'b0;
                tx_bit_count <= 3'd0;
            end else if (cs_rise) begin
                if (write_mode) error_sticky <= 1'b1;
            end else if (!cs_sync && spi_rise) begin
                rx_shift <= {rx_shift[6:0], mosi_sync};
                if (rx_bit_count == 3'd7) begin
                    rx_bit_count <= 3'd0;
                    if (!opcode_seen) begin
                        opcode_seen <= 1'b1;
                        if (rx_shift[6:3] == 4'hA) begin
                            if (host_cmd_ready) begin
                                host_cmd_valid <= 1'b1;
                                host_cmd_mode <= mosi_sync;
                                input_byte_count <= {CNT_W{1'b0}};
                                write_mode <= 1'b1;
                            end else begin
                                error_sticky <= 1'b1;
                            end
                        end else if ({rx_shift[6:0], mosi_sync} == 8'hC0) begin
                            read_mode <= 1'b1;
                        end else begin
                            error_sticky <= 1'b1;
                        end
                    end else if (write_mode) begin
                        if (host_s_valid && !host_s_ready) begin
                            error_sticky <= 1'b1;
                        end else begin
                            host_s_valid <= 1'b1;
                            host_s_data <= {rx_shift[6:0], mosi_sync};
                            host_s_last <= (input_byte_count == PIXELS-1);
                            if (input_byte_count == PIXELS-1) begin
                                input_byte_count <= {CNT_W{1'b0}};
                                write_mode <= 1'b0;
                            end else begin
                                input_byte_count <= input_byte_count + 1'b1;
                            end
                        end
                    end else if (!read_mode) begin
                        error_sticky <= 1'b1;
                    end
                end else begin
                    rx_bit_count <= rx_bit_count + 1'b1;
                end
            end

            if (read_mode && !tx_active && host_m_valid) begin
                tx_shift <= host_m_data;
                tx_active <= 1'b1;
                tx_bit_count <= 3'd0;
            end
            // The trailing fall after the 0xC0 opcode has bit_count==0 and
            // must not consume the first output MSB. Subsequent falls shift
            // the bit sampled on the preceding rising edge.
            if (read_mode && spi_fall && tx_active) begin
                if (tx_consume_pending) begin
                    tx_active <= 1'b0;
                    tx_consume_pending <= 1'b0;
                end else if (rx_bit_count != 3'd0) begin
                    tx_shift <= {tx_shift[6:0], 1'b0};
                end
            end
            if (host_m_ready) begin
                tx_consume_pending <= 1'b1;
                tx_bit_count <= tx_bit_count + 1'b1;
            end
            if (core_frame_error) error_sticky <= 1'b1;
            if (frame_done) error_sticky <= 1'b0;
        end
    end
endmodule
