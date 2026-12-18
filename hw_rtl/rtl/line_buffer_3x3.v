`timescale 1ns / 1ps

module line_buffer_3x3 #(
    parameter IMG_W = 8, // Ubah ke 64 saat integrasi gambar 64x64
    parameter IMG_H = 8
)(
    input  wire              clk,
    input  wire              rst_n,
    input  wire              valid_in,
    input  wire signed [7:0] pixel_in,

    // Output jendela 3x3 (signed INT8)
    output wire signed [7:0] w00, w01, w02, // Baris atas  (r-2)
    output wire signed [7:0] w10, w11, w12, // Baris tengah(r-1)
    output wire signed [7:0] w20, w21, w22, // Baris bawah (r)
    output reg               window_valid
);

    // 2 Line Buffer (FIFO sepanjang lebar gambar IMG_W)
    reg signed [7:0] line0 [0:IMG_W-1];
    reg signed [7:0] line1 [0:IMG_W-1];

    // Shift register 3x3 untuk jendela aktif
    reg signed [7:0] sr0 [0:2]; // Baris bawah
    reg signed [7:0] sr1 [0:2]; // Baris tengah
    reg signed [7:0] sr2 [0:2]; // Baris atas

    // Pelacak koordinat piksel masuk
    reg [15:0] col_cnt;
    reg [15:0] row_cnt;
    integer k;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            col_cnt      <= 16'd0;
            row_cnt      <= 16'd0;
            window_valid <= 1'b0;
            for (k = 0; k < IMG_W; k = k + 1) begin
                line0[k] <= 8'sd0;
                line1[k] <= 8'sd0;
            end
            for (k = 0; k < 3; k = k + 1) begin
                sr0[k] <= 8'sd0;
                sr1[k] <= 8'sd0;
                sr2[k] <= 8'sd0;
            end
        end else if (valid_in) begin
            // 1. Geser isi Line Buffer (FIFO baris)
            for (k = IMG_W-1; k > 0; k = k - 1) begin
                line0[k] <= line0[k-1];
                line1[k] <= line1[k-1];
            end
            line0[0] <= pixel_in;
            line1[0] <= line0[IMG_W-1];

            // 2. Geser Shift Register 3x3
            sr0[2] <= sr0[1]; sr0[1] <= sr0[0]; sr0[0] <= pixel_in;
            sr1[2] <= sr1[1]; sr1[1] <= sr1[0]; sr1[0] <= line0[IMG_W-1];
            sr2[2] <= sr2[1]; sr2[1] <= sr2[0]; sr2[0] <= line1[IMG_W-1];

            // 3. Cek validitas jendela 3x3 (valid jika row >= 2 dan col >= 2)
            if (row_cnt >= 16'd2 && col_cnt >= 16'd2)
                window_valid <= 1'b1;
            else
                window_valid <= 1'b0;

            // 4. Update counter kolom dan baris
            if (col_cnt == IMG_W - 1) begin
                col_cnt <= 16'd0;
                if (row_cnt == IMG_H - 1)
                    row_cnt <= 16'd0;
                else
                    row_cnt <= row_cnt + 16'd1;
            end else begin
                col_cnt <= col_cnt + 16'd1;
            end
        end else begin
            window_valid <= 1'b0;
        end
    end

    // Pemetaan output jendela 3x3
    assign w00 = sr2[2]; assign w01 = sr2[1]; assign w02 = sr2[0];
    assign w10 = sr1[2]; assign w11 = sr1[1]; assign w12 = sr1[0];
    assign w20 = sr0[2]; assign w21 = sr0[1]; assign w22 = sr0[0];

endmodule