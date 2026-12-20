`timescale 1ns/1ps
module tb_restore;
 reg clk=0, rst_n=0;
 always #10 clk=~clk;
 reg valid=0,mode=0,vin=0,last=0,ready=0;
 reg [7:0] pixel=0;
 wire accept,rin,vout,lout,error;
 wire [7:0] data_out;
 wire [2:0] level;
 wire [1:0] dir;
 z128_restore dut(.clk(clk),.rst_n(rst_n),.cmd_valid(valid),.cmd_mode(mode),.cmd_ready(accept),
     .s_valid(vin),.s_ready(rin),.s_data(pixel),.s_last(last),.m_valid(vout),.m_data(data_out),
     .m_last(lout),.m_ready(ready),.noise_bin(level),.direction(dir),.error(error));
 reg [7:0] src[0:16383],gold[0:16383],meta[0:23];
 integer cycles=0,first=0,count=2,c,i,start_t,stop_t,core_start,core_end,mac_start,mac_end;
 always @(posedge clk) begin
    cycles<=cycles+1;
    if(dut.state==6) core_start<=cycles;
    if(dut.state==9 && dut.result_valid && dut.result_last) core_end<=cycles;
    if(dut.engine.issue && dut.engine.layer_sel==1 && dut.engine.issue_tag==0 && dut.engine.y==0)
       mac_start<=cycles;
    if(dut.result_valid && dut.result_last)
       mac_end<=cycles;
    if(cycles>12000000) $fatal(1,"timeout %d",dut.state);
 end
 initial begin
   if(!$value$plusargs("START=%d",first)) first=0;
   if(!$value$plusargs("COUNT=%d",count)) count=2;
   if(first<0 || count<1 || first+count>24) $fatal(1,"invalid vector selection");
   $readmemh("vectors/meta.mem",meta);
   repeat(5) @(negedge clk); rst_n=1;
   // A truncated frame must be rejected. Recover without resetting the core.
   @(negedge clk); valid=1; @(negedge clk); valid=0; vin=1; last=1;
   @(negedge clk); vin=0; last=0;
   if(!error || !accept) $fatal(1,"bad last not detected");
   for(c=first;c<first+count;c=c+1) begin
      $readmemh($sformatf("vectors/in%0d.mem",c),src);
      $readmemh($sformatf("vectors/out%0d.mem",c),gold);
      @(negedge clk); if(!accept) $fatal(1,"command blocked");
      valid=1; mode=meta[c][5];
      @(negedge clk); valid=0; mode=~mode;
      for(i=0;i<16384;i=i+1) begin
         if(i%137==0) begin vin=0; @(negedge clk); end
         if(!rin) $fatal(1,"unexpected input stall");
         vin=1; pixel=src[i]; last=(i==16383);
         @(negedge clk);
      end
      start_t=cycles;
      vin=0; last=0;
      while(!vout) begin
         @(negedge clk);
         if(error) $fatal(1,"core error");
      end
      stop_t=cycles;
      if({level,dir}!==meta[c][4:0]) $fatal(1,"estimator got %d %d expected %x",level,dir,meta[c]);
      for(i=0;i<16384;i=i+1) begin
         while(!vout) @(negedge clk);
         if(i%79==0) begin
            repeat(3) begin
              @(negedge clk);
              if(!vout || data_out!==gold[i]) $fatal(1,"stall violation %d",i);
            end
         end
         if(data_out!==gold[i] || lout!==(i==16383))
           $fatal(1,"case=%d index=%d got=%h want=%h last=%d",c,i,data_out,gold[i],lout);
         ready=1; @(negedge clk); ready=0;
      end
      if(error || !accept) $fatal(1,"bad frame completion");
      $display("PASS case=%0d mode=%0d bin=%0d dir=%0d exact=16384 input_last_to_first_valid=%0d core_cmd_to_last=%0d mac_span=%0d",
                c,meta[c][5],level,dir,stop_t-start_t,core_end-core_start+1,mac_end-mac_start+1);
   end
   $finish;
 end
endmodule
