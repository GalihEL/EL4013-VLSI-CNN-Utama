// One 128x128 frame per command. Profile 0=identity, 1=K7, 2=K5, 3=K9.
// A shifted window issues the centre + three pairs, then four outer pairs.
// Stop the whole pipeline on output backpressure. Clock remains ungated.
module el_fir(
 input wire clk,rst_n,start,input wire [1:0] profile,
 input wire s_valid,input wire [7:0] s_data,input wire s_last,output wire s_ready,
 output wire m_valid,output wire [7:0] m_data,output wire m_last,input wire m_ready,
 output reg error);
 reg active,second;
 reg [1:0] preset;
 reg [7:0] x;
 reg [6:0] y;
 reg [7:0] win[0:14];
 reg [6:0] valid_pipe,tail_pipe;
 wire advance=!m_valid || m_ready;
 wire pad=x>=128;
 assign s_ready=active && !pad && !second && advance;
 wire shift=active && !second && (pad || s_valid);
 wire first=shift && x>=7;
 wire final_pixel=x==134 && y==127;
 integer i;
 always @(posedge clk) begin
   if(!rst_n || start) begin
     active<=rst_n && start; second<=0; x<=0; y<=0; error<=0;
     preset<=profile; valid_pipe<=0; tail_pipe<=0;
   end else if(advance) begin
     valid_pipe<={valid_pipe[5:0],second};
     tail_pipe<={tail_pipe[5:0],second && final_pixel};
     if(shift) begin
       if(!pad && s_last!=(x==127 && y==127)) begin error<=1;active<=0;end
       for(i=14;i>0;i=i-1) win[i]<=x==0 ? s_data : win[i-1];
       win[0]<=pad ? win[0] : s_data;
       if(first) second<=1;
       else x<=x+1'b1;
     end else if(second) begin
       second<=0;
       if(x==134) begin
         x<=0; y<=y+1'b1;
         if(y==127) active<=0;
       end else x<=x+1'b1;
     end
   end
 end
 // Issue both halves using the same stable window. first shifts on edge N,
 // half 0 is sampled on N+1, half 1 on N+2 (before any new shift).
 reg phase;
 wire signed [9:0] q[0:7];
 assign q[0]=preset==0 ? 10'sd256 : preset==1 ? 10'sd64 : preset==2 ? 10'sd70 : 10'sd56;
 assign q[1]=preset==0 ? 0 : preset==1 ? 55 : preset==2 ? 58 : 50;
 assign q[2]=preset==0 ? 0 : preset==1 ? 40 : preset==2 ? 37 : 41;
 assign q[3]=preset==0 ? 0 : preset==1 ? 22 : preset==2 ? 13 : 27;
 assign q[4]=preset==0 ? 0 : preset==1 ? 4 : preset==2 ? -2 : 13;
 assign q[5]=preset==0 ? 0 : preset==1 ? -6 : preset==2 ? -6 : -2;
 assign q[6]=preset==0 ? 0 : preset==1 ? -10 : preset==2 ? -5 : -12;
 assign q[7]=preset==0 ? 0 : preset==1 ? -9 : preset==2 ? -2 : -17;
 wire [8:0] pair_sum[0:7];
 assign pair_sum[0]={1'b0,win[7]};
 wire signed [19:0] prod[0:3];
 genvar g;
 generate
 for(g=1;g<8;g=g+1) begin: pairs
   assign pair_sum[g]={1'b0,win[7-g]}+{1'b0,win[7+g]};
 end
 for(g=0;g<4;g=g+1) begin: lanes
   reg signed [9:0] a,b;
   (* use_dsp="yes" *) reg signed [19:0] p;
   always @(posedge clk) if(advance) begin
     a<=$signed({1'b0,phase ? pair_sum[g+4] : pair_sum[g]});
     b<=phase ? q[g+4] : q[g];
     p<=a*b;
   end
   assign prod[g]=p;
 end
 endgenerate
 // Stop Vivado extending the four multiplier DSPs with two adder-only DSPs.
 (* use_dsp="no" *) reg signed [20:0] sum01,sum23,half,prev,total;
 reg [7:0] pixel;
 always @(posedge clk) begin
   if(!rst_n || start) phase<=0;
   else if(advance) phase<=second;
   if(advance) begin
     sum01<=prod[0]+prod[1];sum23<=prod[2]+prod[3];
     half<=sum01+sum23;
     prev<=half;
     total<=prev+half+21'sd128;
     pixel<=total<0 ? 8'd0 : total>=65536 ? 8'd255 : total[15:8];
   end
 end
 assign m_valid=valid_pipe[6];
 assign m_last=tail_pipe[6];
 assign m_data=pixel;
endmodule
