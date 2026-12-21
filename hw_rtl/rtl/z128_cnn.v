`timescale 1ns/1ps
// Fixed 128x128x1 V3 engine. DMA is internal: one contiguous input burst,
// then output rows written directly to the staging RAM. No external stalls
// reach the MAC. External backpressure is handled in z128_restore.
module z128_cnn(
 input wire clk,rst_n,start,mode,detail,
 input wire [2:0] noise_bin,
 input wire feed, input wire [7:0] pixel,
 output wire result_valid, output wire [13:0] result_index,
 output wire [7:0] result_pixel, output wire result_last
);
 reg signed [7:0] w01[0:71],w11[0:71],w02[0:575],w12[0:575],w03[0:71],w13[0:71];
 reg signed [31:0] b01[0:63],b11[0:63],b02[0:63],b12[0:63],b03[0:7],b13[0:7];
 reg signed [7:0] w21[0:71],w22[0:575],w23[0:71];
 reg signed [31:0] b21[0:63],b22[0:63],b23[0:7];
 initial begin
   $readmemh("weights/mode2_detail_b3.mem",b23);
   $readmemh("weights/mode2_detail_b2.mem",b22);
   $readmemh("weights/mode2_detail_b1.mem",b21);
   $readmemh("weights/mode2_detail_w3.mem",w23);
   $readmemh("weights/mode2_detail_w2.mem",w22);
   $readmemh("weights/mode2_detail_w1.mem",w21);
   $readmemh("weights/mode0_denoise_w1.mem",w01);
   $readmemh("weights/mode0_denoise_w2.mem",w02);
   $readmemh("weights/mode0_denoise_w3.mem",w03);
   $readmemh("weights/mode0_denoise_b1.mem",b01);
   $readmemh("weights/mode0_denoise_b2.mem",b02);
   $readmemh("weights/mode0_denoise_b3.mem",b03);
   $readmemh("weights/mode1_deblur_w1.mem",w11);
   $readmemh("weights/mode1_deblur_w2.mem",w12);
   $readmemh("weights/mode1_deblur_w3.mem",w13);
   $readmemh("weights/mode1_deblur_b1.mem",b11);
   $readmemh("weights/mode1_deblur_b2.mem",b12);
   $readmemh("weights/mode1_deblur_b3.mem",b13);
 end
 localparam IDLE=0, LOAD=1, SCHEDULE=2, SCAN=3, DRAIN=4;
 reg [2:0] state;
 reg [13:0] input_pos;
 reg [7:0] wave;
 reg [1:0] phase;
 (* max_fanout=40 *) reg [1:0] layer_sel;
 reg [6:0] y;
 reg [7:0] col;
 reg [2:0] sub;
 wire done;
 wire [9:0] out_tag;
 wire [6:0] write_x=out_tag[9:3];
 wire [2:0] write_ch=out_tag[2:0];
 wire [63:0] values;
 wire end_row=done && (&write_x) && (layer_sel!=2 || (&write_ch));
 assign result_valid=done && layer_sel==3;
 assign result_index={y,write_x};
 assign result_pixel=values[7:0]^8'h80;
 assign result_last=&result_index;
 wire last_sub=(layer_sel!=2) || (&sub) || col==0;
 // At wave r, execute L1(r), L2(r-1), L3(r-2). Wait for the last
 // write before advancing, so circular row groups cannot be overwritten.
 always @(posedge clk) begin
   if(!rst_n) begin
     state<=IDLE; wave<=0; phase<=1; layer_sel<=0; input_pos<=0;
     y<=0; col<=0; sub<=0;
   end else case(state)
     IDLE: if(start) begin input_pos<=0; state<=LOAD; end
     LOAD: if(feed) begin
       input_pos<=input_pos+1'b1;
       if(&input_pos) begin state<=SCHEDULE; wave<=0; phase<=1; end
     end
     SCHEDULE: begin
       col<=0; sub<=0; layer_sel<=phase;
       if(phase==3) begin wave<=wave+1'b1; phase<=1; end
       else phase<=phase+1'b1;
       case(phase)
        1: if(wave<128) begin y<=wave[6:0]; state<=SCAN; end
        2: if(wave>=1 && wave<=128) begin y<=7'(wave-8'd1); state<=SCAN; end
        3: if(wave>=2) begin y<=7'(wave-8'd2); state<=SCAN; end
        default: state<=IDLE;
       endcase
     end
     SCAN: if(last_sub) begin
       sub<=0;
       if(col==128) state<=DRAIN;
       else col<=col+1'b1;
     end else sub<=sub+1'b1;
     DRAIN: if(end_row) state<=(layer_sel==3 && (&y)) ? IDLE : SCHEDULE;
     default: state<=IDLE;
   endcase
 end

 // Four residue banks allow a 128x128 byte frame to occupy 4 x 4096 B.
 // Hidden banks hold four rows per layer, wide enough for all eight channels.
 wire [1:0] center=y[1:0],above=center-2'd1,below=center+2'd1;
 wire [7:0] iq[0:3];
 wire [63:0] hq[0:3];
 reg [55:0] collect;
 always @(posedge clk) if(done && layer_sel==2 && write_ch!=7)
   collect[write_ch*8 +: 8]<=values[7:0];
 genvar k,l,t,ch;
 generate for(k=0;k<4;k=k+1) begin: bank
   (* ram_style="block" *) reg [7:0] img[0:4095];
   (* ram_style="block" *) reg [63:0] h1[0:127],h2[0:127];
   reg [7:0] in_q;
   reg [63:0] h1_q,h2_q;
   wire [4:0] base=y[6:2];
   wire [4:0] block_row=(k==3 && center==0) ? base-1'b1 :
                        (k==0 && center==3) ? base+1'b1 : base;
   always @(posedge clk) begin
     if(feed && input_pos[8:7]==k[1:0]) img[{input_pos[13:9],input_pos[6:0]}]<=pixel^8'h80;
     if(state==SCAN && sub==0 && layer_sel!=2) in_q<=img[{block_row,col[6:0]}];
     if(done && center==k[1:0] && layer_sel==1) h1[write_x]<=values;
     if(done && center==k[1:0] && layer_sel==2 && write_ch==7) h2[write_x]<={values[7:0],collect};
     if(state==SCAN && sub==0 && layer_sel==2) h1_q<=h1[col[6:0]];
     if(state==SCAN && sub==0 && layer_sel==3) h2_q<=h2[col[6:0]];
   end
   assign iq[k]=in_q;
   assign hq[k]=(layer_sel==2) ? h1_q : h2_q;
 end endgenerate

 // Synchronous read, row alignment, then horizontal shift. At column 0
 // initialize both left pads. Column 128 supplies the right zero pad.
 reg rd,aligned,issue;
 reg [7:0] rc,ac;
 reg [2:0] rs;
 (* max_fanout=32 *) reg [2:0] asub;
 reg [9:0] issue_tag;
 reg [63:0] top_q,mid_q,bot_q;
 reg [7:0] original;
 reg [63:0] win[0:8];
 reg [7:0] prev_orig,skip;
 wire [63:0] top_in=layer_sel==1 ? {8{iq[above]}} : hq[above];
 wire [63:0] mid_in=layer_sel==1 ? {8{iq[center]}} : hq[center];
 wire [63:0] bot_in=layer_sel==1 ? {8{iq[below]}} : hq[below];
 always @(posedge clk) begin
   if(!rst_n) begin rd<=0; aligned<=0; issue<=0; end
   else begin rd<=state==SCAN; aligned<=rd; issue<=aligned && ac!=0; end
 end
 always @(posedge clk) begin
   rc<=col; rs<=sub; ac<=rc; asub<=rs;
   top_q<= (rc[7] || y==0) ? 0 : top_in;
   mid_q<= rc[7] ? 0 : mid_in;
   bot_q<= (rc[7] || y==127) ? 0 : bot_in;
   original<=iq[center];
   if(aligned && asub==0) begin
      win[0]<=ac==0 ? 0 : win[1]; win[1]<=ac==0 ? 0 : win[2]; win[2]<=top_q;
      win[3]<=ac==0 ? 0 : win[4]; win[4]<=ac==0 ? 0 : win[5]; win[5]<=mid_q;
      win[6]<=ac==0 ? 0 : win[7]; win[7]<=ac==0 ? 0 : win[8]; win[8]<=bot_q;
      prev_orig<=original; skip<=prev_orig;
   end
   issue_tag<={ac[6:0]-1'b1,asub};
 end

 // Predecode the fixed V3 ROMs one cycle before the DSP input registers.
 (* keep="true" *) reg [575:0] weights;
 reg [255:0] bias;
 wire [575:0] operands;
 generate for(l=0;l<8;l=l+1) begin: lanes
   for(t=0;t<9;t=t+1) begin: taps
     localparam E=l*9+t;
     wire [255:0] lut;
     for(ch=0;ch<8;ch=ch+1) begin: rom
       assign lut[ch*8 +: 8]=w02[ch*72+E];
       assign lut[(8+ch)*8 +: 8]=w12[ch*72+E];
       assign lut[(16+ch)*8 +: 8]=w22[ch*72+E];
       assign lut[(24+ch)*8 +: 8]=w22[ch*72+E];
     end
     assign operands[E*8 +: 8]=win[t][l*8 +: 8];
     always @(posedge clk)
       weights[E*8 +: 8]<=layer_sel==1 ? (detail ? w21[E] : mode ? w11[E] : w01[E]) :
                          layer_sel==2 ? lut[{detail,mode,asub}*8 +: 8] :
                          (detail ? w23[E] : mode ? w13[E] : w03[E]);
   end
   wire [5:0] addr1={noise_bin,l[2:0]};
   wire [5:0] addr2={noise_bin,asub};
   always @(posedge clk)
     bias[l*32 +: 32]<=layer_sel==1 ? (detail ? b21[addr1] : mode ? b11[addr1] : b01[addr1]) :
                       l!=0 ? 32'd0 :
                       layer_sel==2 ? (detail ? b22[addr2] : mode ? b12[addr2] : b02[addr2]) :
                       (detail ? b23[noise_bin] : mode ? b13[noise_bin] : b03[noise_bin]);
 end endgenerate
 cnn_spatial_mac mac(.clk(clk),.rst_n(rst_n),.valid(issue),.reduce(layer_sel!=1),
   .linear(layer_sel==3),.tag(issue_tag),.pixels(operands),.weights(weights),
   .bias(bias),.skip(skip),.done(done),.out_tag(out_tag),.result(values));
endmodule
