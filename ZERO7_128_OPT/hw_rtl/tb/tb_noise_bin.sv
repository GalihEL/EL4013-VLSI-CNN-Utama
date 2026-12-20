// Independent selector test. Cover exact thresholds and both adjacent sums.
module tb_noise_bin;
  reg mode;
  reg [18:0] total;
  wire [2:0] bin_index;
  integer boundary[0:13];
  integer m,n,k,checks;
  z128_noise_bin dut(.mode(mode),.total(total),.bin_index(bin_index));
  initial begin
    boundary[0]=5; boundary[1]=11; boundary[2]=17; boundary[3]=24;
    boundary[4]=34; boundary[5]=48; boundary[6]=62;
    boundary[7]=3; boundary[8]=6; boundary[9]=10; boundary[10]=15;
    boundary[11]=21; boundary[12]=28; boundary[13]=35;
    checks=0;
    for(m=0;m<2;m=m+1) begin
      mode=m[0];
      for(n=0;n<7;n=n+1) begin
        for(k=-1;k<=1;k=k+1) begin
          total=19'(boundary[7*m+n]*2883+k);
          #1;
          if(bin_index!==3'(n+(k<0?0:1))) $fatal(1,"mode=%0d sum=%0d got=%0d",m,total,bin_index);
          checks=checks+1;
        end
      end
      total=0; #1; if(bin_index!==0) $fatal(1,"minimum");
      total=366141; #1; if(bin_index!==7) $fatal(1,"maximum");
      checks=checks+2;
    end
    $display("PASS checks=%0d bins=16 above_equal_below=42 endpoints=4",checks);
    $finish;
  end
endmodule
