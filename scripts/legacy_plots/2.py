// mac_3x3.v – 9x Signed Mult + 32-bit Adder Tree
wire signed [15:0] m0 = p0 * w0; // ... s.d. m8 = p8 * w8
assign acc_out = bias + m0 + m1 + m2 + m3
                      + m4 + m5 + m6 + m7 + m8;

// relu_sat.v – Re-quantization (>>> 7) & Clamping
wire signed [31:0] scaled = acc_in >>> SHIFT;
always @(*) begin
    if (apply_relu) begin
        if (scaled < 0)         data_out = 8'sd0;
        else if (scaled > 127)  data_out = 8'sd127;
        else                    data_out = scaled[7:0];
    end else begin
        if (scaled < -128)      data_out = -8'sd128;
        else if (scaled > 127)  data_out = 8'sd127;
        else                    data_out = scaled[7:0];
    end
end