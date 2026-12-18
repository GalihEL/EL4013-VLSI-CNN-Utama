// weight_rom_dual.v – Runtime Switching 1-Clock
always @(posedge clk) begin
    if (mode_sel == 1'b0) begin // Mode 0: Denoising
        weight_out <= rom_w_mode0[w_addr];
        bias_out   <= rom_b_mode0[b_addr];
    end else begin              // Mode 1: Deblurring
        weight_out <= rom_w_mode1[w_addr];
        bias_out   <= rom_b_mode1[b_addr];
    end
end

// feature_map_bram.v – Force BRAM Inference
(* ram_style = "block" *) reg signed [7:0] mem [0:DEPTH-1];
always @(posedge clk) begin
    if (wr_en) mem[wr_addr] <= wr_data;
    rd_data <= mem[rd_addr];
end