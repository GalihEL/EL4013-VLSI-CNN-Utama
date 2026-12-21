// SPI-only option for calibrated sites. One shared FIR. The conventional
// path stores its output in a 16 KiB RAM and never launches the CNN.
module el_spi_path(
 input wire clk,rst_n,cmd_valid,input wire [1:0] profile,input wire fir_only,
 output wire cmd_ready, input wire s_valid,input wire [7:0] s_data,input wire s_last,
 output wire s_ready,output wire m_valid,output wire [7:0] m_data,
 output wire m_last,input wire m_ready,output wire error);
 wire fv,fl,fr,fe,ce,cr,cv,cl,cnn_ready;
 wire [7:0] fd,cd;
 localparam IDLE=0,LOAD=1,FETCH=2,SEND=3;
 reg [1:0] state;
 wire direct=state!=IDLE;
 assign cmd_ready=!direct && cnn_ready;
 wire start=cmd_valid && cmd_ready;
 assign fr=direct ? state==LOAD : cr;
 el_fir fir(.clk(clk),.rst_n(rst_n),.start(start),.profile(profile),
   .s_valid(s_valid),.s_data(s_data),.s_last(s_last),.s_ready(s_ready),
   .m_valid(fv),.m_data(fd),.m_last(fl),.m_ready(fr),.error(fe));
 el_restore restore(.clk(clk),.rst_n(rst_n),.cmd_valid(start && !fir_only),
   .cmd_profile(profile),.cmd_ready(cnn_ready),.s_valid(fv && !direct),
   .s_data(fd),.s_last(fl),.s_ready(cr),.m_valid(cv),.m_data(cd),.m_last(cl),
   .m_ready(m_ready && !direct),.noise_bin(),.error(ce));
 (* ram_style="block" *) reg [7:0] pixels[0:16383];
 reg [13:0] idx;
 reg [7:0] data_q;
 always @(posedge clk) begin
   if(state==LOAD && fv) pixels[idx]<=fd;
   else if(state==FETCH) data_q<=pixels[idx];
 end
 always @(posedge clk) begin
   if(!rst_n) begin state<=IDLE;idx<=0;end
   else case(state)
     IDLE: if(start && fir_only)begin state<=LOAD;idx<=0;end
     LOAD: if(fv)begin idx<=idx+1'b1;if(fl)state<=FETCH;end
     FETCH: state<=SEND;
     SEND: if(m_ready)begin idx<=idx+1'b1;state<=(&idx) ? IDLE : FETCH;end
     default: state<=IDLE;
   endcase
 end
 assign m_data=direct ? data_q : cd;
 assign m_last=direct ? (&idx) : cl;
 assign m_valid=direct ? state==SEND : cv;
 assign error=fe || ce;
endmodule
