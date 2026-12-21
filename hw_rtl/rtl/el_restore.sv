`timescale 1ns/1ps
// EL 128x128 frame endpoint. Input and output share 16 KiB of staging RAM.
// Statistics are accumulated during the external load, on accepted pixels only.
module el_restore(
 input wire clk, rst_n,
 input wire cmd_valid, input wire [1:0] cmd_profile, output wire cmd_ready,
 input wire s_valid, input wire [7:0] s_data, input wire s_last, output wire s_ready,
 output wire m_valid, output wire [7:0] m_data, output wire m_last, input wire m_ready,
 output reg [2:0] noise_bin,
 output reg error
);
 localparam IDLE=0, LOAD=1, FLUSH=2, TAIL=3, PICK=5, LAUNCH=6,
            READ=7, FEED=8, RUN=9, FETCH=10, SEND=11;
 reg [3:0] state;
 reg [2:0] wait_count;
 // Latch acquisition metadata with the command, never read live pins mid-frame.
 reg [1:0] profile;
 wire mode=|profile;
 wire [2:0] bias_idx;
 assign bias_idx=profile==2'd2 ? 3'd0 : profile==2'd1 ? 3'd1 : 3'd2;
 reg [13:0] idx;
 reg [18:0] noise_sum;
 wire [13:0] cnn_index;
 wire [7:0] cnn_pixel;
 wire result_valid,result_last;
 assign cmd_ready=state==IDLE;
 assign s_ready=state==LOAD;
 assign m_valid=state==SEND;
 assign m_last=&idx;
 wire take=s_valid && s_ready;
 wire [13:0] read_addr=(state==FETCH) ? idx : idx;
 wire [13:0] write_addr=take ? idx : cnn_index;
 (* ram_style="block" *) reg [7:0] buf_mem [0:16383];
 reg [7:0] data_q;
 always @(posedge clk) begin
   if(take || (state==RUN && result_valid)) buf_mem[write_addr]<=take ? s_data : cnn_pixel;
   else if(state==READ || state==FEED || state==FETCH) data_q<=buf_mem[read_addr];
 end
 assign m_data=data_q;

 // No reset on SRL data: the first eligible 7x7 footprint is entirely in
 // the current frame, even following an abort. Coordinates (7+4j,7+4i)
 // at the bottom right correspond to the 961 centers (4+4j,4+4i).
 wire [7:0] line[0:6];
 reg [7:0] window[0:48];
 assign line[6]=s_data;
 genvar r,b;
 generate for(r=0;r<7;r=r+1) begin: rows
   if(r<6) begin: delay_line
     for(b=0;b<8;b=b+1) begin: bits
       (* shreg_extract="yes" *) reg [127:0] delay;
       always @(posedge clk) if(take) delay<={delay[126:0],line[r+1][b]};
       assign line[r][b]=delay[127];
     end
   end
   integer c;
   always @(posedge clk) if(take) begin
     window[7*r+6]<=line[r];
     for(c=0;c<6;c=c+1) window[7*r+c]<=window[7*r+c+1];
   end
 end endgenerate
 wire eligible=take && idx[13:7]>=7 && idx[6:0]>=7 && (&idx[8:7]) && (&idx[1:0]);
 reg [3:0] strobe;
 wire clear=cmd_ready && cmd_valid;
 always @(posedge clk)
   if(!rst_n) strobe<=0;
   else if(clear) strobe<=0;
   else strobe<={strobe[2:0],eligible};
 function automatic [11:0] mag(input signed [11:0] a);
   begin mag=a[11] ? -a : a; end
 endfunction
 reg [9:0] edges,center4;
 always @(posedge clk) begin
   edges<={2'b0,window[17]}+{2'b0,window[31]}+{2'b0,window[23]}+{2'b0,window[25]};
   center4<={window[24],2'b0};
 end
 reg [9:0] corners;
 reg signed [11:0] mixed;
 reg [11:0] hh;
 always @(posedge clk) begin
   corners<={2'b0,window[16]}+{2'b0,window[18]}+{2'b0,window[30]}+{2'b0,window[32]};
   mixed<=$signed({2'b0,corners})+$signed({2'b0,center4})-$signed({1'b0,edges,1'b0});
   hh<=mag(mixed);
 end
 always @(posedge clk) begin
   if(!rst_n) begin  noise_sum<=0; end
   else if(clear) begin  noise_sum<=0; end
   else if(strobe[3]) begin
     noise_sum<=noise_sum+(hh>381 ? 19'd381 : {10'b0,hh[8:0]});
   end
 end
 // Sum of 128 unsigned bytes fits in 15 bits. Work on accepted
 // FIR pixels only. The last row difference retires during FLUSH.
 reg [14:0] row_sum, previous, current, distance, peak;
 reg have_row, compare_rows, compare_peak, detail;
 always @(posedge clk) begin
   if(!rst_n || clear) begin
     row_sum<=0; previous<=0; current<=0; distance<=0; peak<=0;
     have_row<=0; compare_rows<=0; compare_peak<=0;
   end else begin
     compare_rows<=take && (&idx[6:0]) && have_row;
     compare_peak<=compare_rows;
     if(take) begin
       if(&idx[6:0]) begin
         row_sum<=0; previous<=current; current<=row_sum+{7'd0,s_data}; have_row<=1;
       end else row_sum<=row_sum+{7'd0,s_data};
     end
     if(compare_rows) distance<=current>=previous ? current-previous : previous-current;
     if(compare_peak && distance>peak) peak<=distance;
   end
 end
 wire [2:0] belt_bin;
 z128_noise_bin detail_bias(.mode(1'b1),.total(noise_sum),.bin_index(belt_bin));
 wire [2:0] bucket;
 z128_noise_bin selector(.mode(1'b0),.total(noise_sum),.bin_index(bucket));
 z128_cnn engine(.clk(clk),.rst_n(rst_n),.start(state==LAUNCH),.mode(mode),.detail(detail),.noise_bin(noise_bin),
   .feed(state==FEED || state==TAIL),.pixel(data_q),.result_valid(result_valid),
   .result_index(cnn_index),.result_pixel(cnn_pixel),.result_last(result_last));

 always @(posedge clk) begin
   if(!rst_n) begin
     state<=IDLE; detail<=0; idx<=0; profile<=0; error<=0; noise_bin<=0; wait_count<=0;
   end else case(state)
     IDLE: if(cmd_valid) begin state<=LOAD; idx<=0; profile<=cmd_profile; error<=0; end
     LOAD: if(take) begin
       if(s_last!=(&idx)) begin state<=IDLE; error<=1; end
       else if(&idx) begin idx<=0; state<=FLUSH; wait_count<=4; end
       else idx<=idx+1'b1;
     end
     FLUSH: if(wait_count==0) state<=PICK; else wait_count<=wait_count-1'b1;
     PICK: begin
       detail<=mode && peak<=15'd5938;
       noise_bin<=!mode ? bucket : (peak<=15'd5938 ? belt_bin : bias_idx);
       state<=LAUNCH;
     end
     LAUNCH: state<=READ;
     READ: begin state<=FEED; idx<=1; end
     FEED: begin idx<=idx+1'b1; if(&idx) state<=TAIL; end
     TAIL: state<=RUN;
     RUN: if(result_valid && result_last) begin state<=FETCH; idx<=0; end
     FETCH: state<=SEND;
     SEND: if(m_ready) begin idx<=idx+1'b1; state<=(&idx) ? IDLE : FETCH; end
     default: begin error<=1; state<=IDLE; end
   endcase
 end
endmodule
