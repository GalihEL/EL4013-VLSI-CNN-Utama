`timescale 1ns/1ps
// Fixed-rate P8 dot product. The internal sink is always available during a row.
// Layers 1 and 3 issue every column, layer 2 issues one output feature per clock.
// Operand + product registers can be absorbed into DSP48E1. All stages advance
// together. Only the valid shift register needs reset.
module cnn_spatial_mac(
 input wire clk,rst_n,valid,reduce,linear,
 input wire [9:0] tag,
 input wire [575:0] pixels,weights,
 input wire [255:0] bias,
 input wire [7:0] skip,
 output wire done,output wire [9:0] out_tag,
 output wire [63:0] result
);
 reg [7:0] v;
 reg [9:0] tags [0:7];
 reg [7:0] residual [0:6];
 reg [255:0] bias_pipe [0:5];
 integer i;
 always @(posedge clk)
   if (!rst_n) v<=0; else v<={v[6:0],valid};
 always @(posedge clk) begin
   tags[0]<=tag; residual[0]<=skip; bias_pipe[0]<=bias;
   for(i=1;i<8;i=i+1) tags[i]<=tags[i-1];
   for(i=1;i<7;i=i+1) residual[i]<=residual[i-1];
   for(i=1;i<6;i=i+1) bias_pipe[i]<=bias_pipe[i-1];
 end
 assign done=v[7];
 assign out_tag=tags[7];
 // Layer and row remain constant from the first read through the last write.
 reg signed [18:0] total [0:7];
 reg signed [20:0] group_sum [0:1];
 reg signed [21:0] reduced;
 always @(posedge clk) begin
   group_sum[0]<=21'(total[0])+21'(total[1])+21'(total[2])+21'(total[3]);
   group_sum[1]<=21'(total[4])+21'(total[5])+21'(total[6])+21'(total[7]);
   reduced<=22'(group_sum[0])+22'(group_sum[1]);
 end
 genvar k,t,g;
 generate for(k=0;k<8;k=k+1) begin: lane
   wire signed [15:0] prod [0:8];
   reg signed [17:0] row_sum [0:2];
   for(t=0;t<9;t=t+1) begin: mult
     localparam B=(k*9+t)*8;
     reg signed [7:0] a,b;
     (* use_dsp="yes" *) reg signed [15:0] p;
     always @(posedge clk) begin
       a<=pixels[B +: 8]; b<=weights[B +: 8]; p<=a*b;
     end
     assign prod[t]=p;
   end
   for(g=0;g<3;g=g+1) begin: add3
     always @(posedge clk)
       row_sum[g]<=18'(prod[g*3])+18'(prod[g*3+1])+18'(prod[g*3+2]);
   end
   reg signed [18:0] t4,t5;
   reg signed [31:0] accum;
   wire signed [31:0] lane_value=(k==0 && reduce) ? 32'(reduced) : 32'(t5);
   wire signed [31:0] offset=$signed(bias_pipe[5][k*32 +: 32]);
   wire signed [31:0] scaled=accum >>> 7;
   wire signed [31:0] final_val=scaled+((k==0 && linear) ? 32'($signed(residual[6])) : 32'sd0);
   reg [7:0] z;
   always @(posedge clk) begin
     total[k]<=19'(row_sum[0])+19'(row_sum[1])+19'(row_sum[2]);
     t4<=total[k]; t5<=t4;
     accum<=lane_value+offset+32'sd64;
     if(!linear && final_val<0) z<=0;
     else if(final_val>127) z<=8'd127;
     else if(final_val< -128) z<=8'd128;
     else z<=final_val[7:0];
   end
   assign result[k*8 +: 8]=z;
 end endgenerate
endmodule
