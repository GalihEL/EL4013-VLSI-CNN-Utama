// Simulation-only observability. No debug ports are added to the board.
module probe(
 input wire clk, rst_n, cmd_valid, cmd_mode, s_valid, s_last, m_ready,
 input wire [7:0] s_data,
 output wire cmd_ready, s_ready, m_valid, m_last, error,
 output wire [7:0] m_data,
 output wire [2:0] noise_bin,
 output wire [1:0] direction,
 output wire [18:0] sum,
 output wire issue,finish,
 output wire [20:0] cost0,cost1,cost2,cost3
);
 z128_restore dut(.clk(clk),.rst_n(rst_n),.cmd_valid(cmd_valid),.cmd_mode(cmd_mode),.cmd_ready(cmd_ready),
   .s_valid(s_valid),.s_last(s_last),.s_ready(s_ready),.s_data(s_data),
   .m_ready(m_ready),.m_valid(m_valid),.m_data(m_data),.m_last(m_last),
   .noise_bin(noise_bin),.direction(direction),.error(error));
 assign issue=dut.engine.issue;
 assign finish=dut.engine.done;
 assign sum=dut.noise_sum;
 assign cost0=dut.score0;
 assign cost1=dut.score1;
 assign cost2=dut.score2;
 assign cost3=dut.score3;
endmodule
