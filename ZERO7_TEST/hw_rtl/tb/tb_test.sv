`timescale 1ns/1ps
module tb_test;
 reg clk=0;
 wire left,right;
 zero7_test #(.SIM_BYPASS_PLL(1)) board(.clk(clk),.led_left(left),.led_right(right));
 always #5 clk=~clk;
 integer cycles=0,count=0;
 integer inject;
 reg prev_mode=0;
 initial begin
   if(!$value$plusargs("BAD=%d",inject)) inject=0;
   if(inject==1) begin
      #1;board.out1[16383]=board.out1[16383]^8'h01;
   end
   if(inject==2) begin
      #1;board.out0[0]=board.out0[0]^8'h80;
   end
 end
 always @(negedge clk) begin
   cycles=cycles+1;
   if(board.compare_pending) begin
     if(board.mode!==(count>=16384)) $fatal(1,"wrong mode order");
     if(board.compare_last!==((count%16384)==16383)) $fatal(1,"wrong last");
     count=count+1;
   end
   if(board.state==5) begin
     if(inject==0 || board.passed || (inject==1 && count!=32768) || (inject==2 && count!=1))
       $fatal(1,"unexpected failure count=%d",count);
     repeat(10) @(negedge clk);
     if(board.state!=5 || board.passed) $fatal(1,"failure not latched");
     $display("PASS expected_fault=%0d checked=%0d",inject,count);
     $finish;
   end
   if(board.passed) begin
     if(inject!=0 || count!=32768 || board.state!=4) $fatal(1,"premature pass");
     $display("PASS full_cases=2 checked=%0d cycles=%0d",count,cycles);
     $finish;
   end
   if(cycles>700000) $fatal(1,"timeout");
 end
endmodule
