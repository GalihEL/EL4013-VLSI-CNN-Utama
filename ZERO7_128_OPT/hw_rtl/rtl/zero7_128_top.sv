`timescale 1ns/1ps
// SPI mode 0, MSB first. Each CS-low packet consists of an opcode and
// 2048 bytes. A0/A1 first write, B0 next write, C0 read. F0 abort (opcode only).
// D0 + 5 dummy bytes returns completion marker, input and output CRCs (MSB first).
module zero7_128_top #(parameter SIM_BYPASS_PLL=0)(
 input wire clk, btn, rp_gpio11, rp_gpio10, rp_gpio8,
 output wire rp_gpio9, rp_gpio22, led_left, led_right
);
 wire sys, rst_n, locked;
 zero7_clocking #(.SIM_BYPASS_PLL(SIM_BYPASS_PLL)) clocks(
    .clk20(clk),.reset_n(btn),.core_clk(sys),.core_reset_n(rst_n),.pll_locked(locked));
 (* ASYNC_REG="TRUE" *) reg [1:0] cs_sync, sck_sync, mosi_sync;
 reg cs_old,sck_old;
 always @(posedge sys) begin
    if(!rst_n) begin
      cs_sync<=3; sck_sync<=0; mosi_sync<=0; cs_old<=1; sck_old<=0;
    end else begin
      cs_sync<={cs_sync[0],rp_gpio8}; sck_sync<={sck_sync[0],rp_gpio11};
      mosi_sync<={mosi_sync[0],rp_gpio10}; cs_old<=cs_sync[1]; sck_old<=sck_sync[1];
    end
 end
 wire active=!cs_sync[1];
 wire rise=active && !sck_old && sck_sync[1];
 wire fall=active && sck_old && !sck_sync[1];
 reg [2:0] bits;
 reg [7:0] rx,tx;
 reg [11:0] bytes;
 reg [13:0] incoming;
 reg header,writing,reading,fault,cmd,mode,valid,last;
 reg status_read,complete;
 reg [15:0] in_crc,out_crc;
 reg [7:0] pixel;
 reg [2:0] abort_pipe;
 wire available,ready,out_valid,out_last,core_error;
 wire [7:0] out_pixel;
 wire [7:0] received={rx[6:0],mosi_sync[1]};
 wire consume=reading && rise && bits==7 && bytes<2048 && out_valid;
 wire core_rst_n=rst_n && !abort_pipe[2];
 assign rp_gpio9=active && (reading || status_read) ? tx[7] : 1'b0;
 assign rp_gpio22=out_valid;
 assign led_left=!available;
 assign led_right=fault || core_error;
 // CRC-16/CCITT-FALSE for transmission errors. Excludes SPI command bytes.
 function automatic [15:0] next_crc(input [15:0] value, input data_bit);
   begin
     next_crc={value[14:0],1'b0} ^ ((value[15]^data_bit) ? 16'h1021 : 16'h0000);
   end
 endfunction
 wire [7:0] status_byte = (fault || core_error) ? 8'he1 :
    (complete && available) ? {7'b1010010,mode} : 8'h00;
 z128_restore restore(.clk(sys),.rst_n(core_rst_n),.cmd_valid(cmd),.cmd_mode(mode),.cmd_ready(available),
   .s_valid(valid),.s_data(pixel),.s_ready(ready),.s_last(last),.m_valid(out_valid),
   .m_data(out_pixel),.m_ready(consume),.m_last(out_last),.error(core_error),.noise_bin(),.direction());

 always @(posedge sys) begin
    if(!rst_n) begin
       bits<=0; rx<=0; tx<=0; bytes<=0; header<=0; writing<=0; reading<=0;
       fault<=0; cmd<=0; mode<=0; valid<=0; last<=0; pixel<=0; incoming<=0; abort_pipe<=0;
       status_read<=0; complete<=0; in_crc<=16'hffff; out_crc<=16'hffff;
    end else begin
       cmd<=0; valid<=0; abort_pipe<={abort_pipe[1:0],1'b0};
       if(!active) begin
          if(!cs_old && ((bits!=0) || ((writing || reading) && bytes!=2048) ||
                         (status_read && bytes!=5))) fault<=1;
          bits<=0; bytes<=0; header<=0; writing<=0; reading<=0; status_read<=0;
       end else if(rise) begin
          if(writing) in_crc<=next_crc(in_crc,mosi_sync[1]);
          if(reading) out_crc<=next_crc(out_crc,tx[7]);
          if(consume && out_last) complete<=1;
          rx<=received;
          bits<=bits+1'b1;
          if(bits==7) begin
             if(!header) begin
                header<=1;
                case(received)
                  8'hf0: begin fault<=0; incoming<=0; abort_pipe<=3'b111; complete<=0; end
                  8'ha0,8'ha1: if(available && !fault && abort_pipe==0) begin
                     mode<=received[0]; cmd<=1; writing<=1; incoming<=0;
                     complete<=0; in_crc<=16'hffff; out_crc<=16'hffff;
                  end else fault<=1;
                  8'hb0: if(ready && !fault) writing<=1; else fault<=1;
                  8'hc0: if(out_valid && !fault) reading<=1; else fault<=1;
                  8'hd0: status_read<=1;
                  default: fault<=1;
                endcase
             end else if(status_read) begin
                if(bytes>=5) fault<=1;
                else bytes<=bytes+1'b1;
             end else if(bytes>=2048) fault<=1;
             else begin
                bytes<=bytes+1'b1;
                if(writing && ready) begin
                   pixel<=received; valid<=1; last<=&incoming; incoming<=incoming+1'b1;
                end else if(!reading || !out_valid) fault<=1;
             end
          end
       end else if(fall && status_read) begin
          if(bits!=0) tx<={tx[6:0],1'b0};
          else case(bytes)
             0: tx<=status_byte;
             1: tx<=in_crc[15:8];
             2: tx<=in_crc[7:0];
             3: tx<=out_crc[15:8];
             4: tx<=out_crc[7:0];
             default: tx<=0;
          endcase
       end else if(fall && reading) begin
          if(bits==0) begin
             tx<=out_pixel;
             if(bytes<2048 && !out_valid) fault<=1;
          end else tx<={tx[6:0],1'b0};
       end
    end
 end
endmodule
