`timescale 1ns/1ps
// Boundaries are inclusive at the higher bin. No runtime division.
// 961 locations times 3 to normalize for the stencil's noise gain.
module z128_noise_bin(
 input wire mode,
 input wire [18:0] total,
 output wire [2:0] bin_index
);
 localparam integer UNIT=961*3;
 wire [31:0] sum32={13'd0,total};
 wire [2:0] denoise = sum32<5*UNIT ? 0 : sum32<11*UNIT ? 1 : sum32<17*UNIT ? 2 :
                      sum32<24*UNIT ? 3 : sum32<34*UNIT ? 4 : sum32<48*UNIT ? 5 :
                      sum32<62*UNIT ? 6 : 7;
 wire [2:0] joint = sum32<3*UNIT ? 0 : sum32<6*UNIT ? 1 : sum32<10*UNIT ? 2 :
                    sum32<15*UNIT ? 3 : sum32<21*UNIT ? 4 : sum32<28*UNIT ? 5 :
                    sum32<35*UNIT ? 6 : 7;
 assign bin_index=mode ? joint : denoise;
endmodule
