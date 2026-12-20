`timescale 1ns/1ps
module tb_spi;
 reg clk=0,rst_n=0,sck=0,mosi=0,cs=1;
 wire miso,ready,busy,fault;
 integer core_ps;
 initial begin
   if(!$value$plusargs("CORE_HALF_PS=%d",core_ps)) core_ps=10000;
   forever #(core_ps*1ps) clk=~clk;
 end
 zero7_128_top #(.SIM_BYPASS_PLL(1)) dut(.clk(clk),.btn(rst_n),.rp_gpio11(sck),
   .rp_gpio10(mosi),.rp_gpio8(cs),.rp_gpio9(miso),.rp_gpio22(ready),.led_left(busy),.led_right(fault));
 integer half,first,count,c,i,j,waited;
 reg [7:0] src[0:16383],gold[0:16383],meta[0:23],got,marker,hi,lo;
 reg [15:0] crc[0:47];
 task automatic xfer(input [7:0] b,output reg [7:0] rx);
   integer k;
   begin
     for(k=7;k>=0;k=k-1) begin
       mosi=b[k]; #(half); sck=1; rx[k]=miso; #(half); sck=0;
     end
   end
 endtask
 task automatic select_spi;
   begin cs=0; #181; end
 endtask
 task automatic release_spi;
   begin #173; cs=1; #181; end
 endtask
 initial begin
   if(!$value$plusargs("HALF=%d",half)) half=500;
   if(!$value$plusargs("START=%d",first)) first=1;
   if(!$value$plusargs("COUNT=%d",count)) count=1;
   $readmemh("vectors/meta.mem",meta);
   $readmemh("vectors/crc.mem",crc);
   #213; rst_n=1; #421;
   select_spi(); xfer(8'ha0,got); xfer(8'h44,got); release_spi();
   if(!fault) $fatal(1,"short packet undetected");
   select_spi(); xfer(8'hd0,got); xfer(0,marker); repeat(4) xfer(0,got); release_spi();
   if(marker!==8'he1) $fatal(1,"fault not reported");
   select_spi(); xfer(8'hf0,got); release_spi();
   if(fault || busy) $fatal(1,"abort failed");
   for(c=first;c<first+count;c=c+1) begin
     $readmemh($sformatf("vectors/in%0d.mem",c),src);
     $readmemh($sformatf("vectors/out%0d.mem",c),gold);
     for(j=0;j<8;j=j+1) begin
       select_spi(); xfer(j==0 ? (8'ha0|{7'b0,meta[c][5]}) : 8'hb0,got);
       for(i=0;i<2048;i=i+1) xfer(src[j*2048+i],got);
       release_spi();
       if(fault) $fatal(1,"write fault chunk %d",j);
     end
     waited=0;
     while(!ready && waited<500000) begin @(negedge clk); waited=waited+1; end
     if(!ready || fault) $fatal(1,"timeout");
     for(j=0;j<8;j=j+1) begin
       select_spi(); xfer(8'hc0,got);
       for(i=0;i<2048;i=i+1) begin
         xfer(0,got);
         if(got!==gold[j*2048+i]) $fatal(1,"SPI mismatch at %d got=%h want=%h",j*2048+i,got,gold[j*2048+i]);
       end
       release_spi();
       if(fault) $fatal(1,"read fault");
     end
     if(busy || ready) $fatal(1,"not idle");
     select_spi(); xfer(8'hd0,got); xfer(0,marker);
     if(marker!=={7'b1010010,meta[c][5]}) $fatal(1,"completion marker %h",marker);
     xfer(0,hi); xfer(0,lo); if({hi,lo}!==crc[2*c]) $fatal(1,"input CRC");
     xfer(0,hi); xfer(0,lo); if({hi,lo}!==crc[2*c+1]) $fatal(1,"output CRC");
     release_spi();
     if(fault) $fatal(1,"status fault");
     select_spi(); xfer(8'hf0,got); release_spi();
     select_spi(); xfer(8'hd0,got); xfer(0,marker); repeat(4) xfer(0,got); release_spi();
     if(marker!==0) $fatal(1,"stale completion marker");
     $display("PASS case=%0d spi_half_ns=%0d core_half_ps=%0d wait_cycles=%0d exact=16384 chunks=8+8 abort=ok status_crc=ok",c,half,core_ps,waited);
   end
   $finish;
 end
endmodule
