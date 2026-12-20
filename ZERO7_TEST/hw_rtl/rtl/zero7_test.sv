`timescale 1ns/1ps
// Self-contained FULL diagnostic. No Raspberry Pi GPIO is driven.
// Power-on reset is automatically released by the clock module after PLL lock.
module zero7_test #(parameter SIM_BYPASS_PLL=0)(
 input wire clk,
 output wire led_left,led_right
);
 wire sys,rst_n,locked;
 zero7_clocking #(.SIM_BYPASS_PLL(SIM_BYPASS_PLL)) clocks(
   .clk20(clk),.reset_n(1'b1),.core_clk(sys),.core_reset_n(rst_n),.pll_locked(locked));
 reg [3:0] boot=0;
 always @(posedge sys) boot<=rst_n ? {boot[2:0],1'b1} : 4'b0;
 wire run_n=boot[3];
 localparam START=0,PREFETCH=1,WRITE=2,CHECK=3,PAUSE=4,FAILED=5;
 reg [2:0] state;
 reg mode;
 reg [13:0] pos;
 reg [20:0] timeout_count;
 reg [26:0] ticks;
 reg passed;
 wire cmd_ready,in_ready,out_valid,out_last,err;
 wire [7:0] restored;
 wire [2:0] level;
 wire [1:0] direction;
 (* rom_style="block" *) reg [7:0] in0 [0:16383],in1 [0:16383],out0 [0:16383],out1 [0:16383];
 initial begin
   $readmemh("vectors/in0.mem",in0);
   $readmemh("vectors/in1.mem",in1);
   $readmemh("vectors/out0.mem",out0);
   $readmemh("vectors/out1.mem",out1);
 end
 reg [7:0] x0,x1,y0,y1;
 // Cycle before each transfer primes the synchronous block ROMs.
 always @(posedge sys) begin
   if(state==PREFETCH) begin x0<=in0[pos]; x1<=in1[pos]; end
   if(state==CHECK) begin y0<=out0[pos]; y1<=out1[pos]; end
 end
 reg compare_pending,compare_last;
 reg [7:0] captured;
 wire [7:0] expected=mode ? y1 : y0;
 wire mismatch=compare_pending && (captured!=expected);
 wire bad_meta=mode ? (level!=2 || direction!=3) : (level!=6 || direction!=0);
 z128_restore dut(
   .clk(sys),.rst_n(run_n),.cmd_valid(state==START),.cmd_mode(mode),.cmd_ready(cmd_ready),
   .s_valid(state==WRITE),.s_last(&pos),.s_data(mode ? x1 : x0),.s_ready(in_ready),
   .m_ready(state==CHECK),.m_valid(out_valid),.m_data(restored),.m_last(out_last),
   .noise_bin(level),.direction(direction),.error(err));
 always @(posedge sys) begin
   if(!run_n) begin
     ticks<=0; passed<=0; state<=START; pos<=0; mode<=0; timeout_count<=0;
     compare_pending<=0; compare_last<=0; captured<=0;
   end else begin
     ticks<=ticks+1'b1;
     compare_pending<=state==CHECK && out_valid;
     compare_last<=out_last;
     captured<=restored;
     timeout_count<=timeout_count+1'b1;
     if(state==FAILED || mismatch || err || ((&timeout_count) && state!=PAUSE)) begin
       state<=FAILED; passed<=0;
     end else case(state)
       START: if(cmd_ready) begin state<=PREFETCH; timeout_count<=0; pos<=0; end
       PREFETCH: state<=WRITE;
       WRITE: if(in_ready) begin
         pos<=pos+1'b1;
         state<=(&pos) ? CHECK : PREFETCH;
       end
       CHECK: begin
         if(out_valid) begin
           if(out_last!=(&pos) || bad_meta) state<=FAILED;
           pos<=pos+1'b1;
         end
         if(compare_pending && compare_last) begin
           timeout_count<=0;
           if(mode) begin state<=PAUSE; passed<=1; mode<=0; end
           else begin state<=START; mode<=1; end
         end
       end
       PAUSE: begin
         timeout_count<=0;
         if(&ticks[23:0]) state<=START;
       end
       default: state<=FAILED;
     endcase
   end
 end
 // Count blinking LEDs, independent of physical LED polarity:
 // D5 alone slowly = both frames passed; D6 alone quickly = sticky failure.
 assign led_left=passed && state!=FAILED && ticks[25];
 assign led_right=state==FAILED && ticks[23];
endmodule
