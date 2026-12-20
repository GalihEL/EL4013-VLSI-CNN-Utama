`timescale 1ns / 1ps

// ZERO7 20 MHz input -> target 100 MHz core clock. With DIVCLK=1,
// CLKFBOUT_MULT=50 and CLKOUT0_DIVIDE=10, PLL VCO=1000 MHz.
module zero7_clocking #(
    parameter SIM_BYPASS_PLL = 0
)(
    input wire clk20,
    input wire reset_n,
    output wire core_clk,
    output wire core_reset_n,
    output wire pll_locked
);
    generate
        if (SIM_BYPASS_PLL != 0) begin : g_sim_clock
            assign core_clk = clk20;
            assign pll_locked = reset_n;
        end else begin : g_pll_clock
            wire clkfb_unbuffered;
            wire clkfb;
            wire pll_clk;

            PLLE2_BASE #(
                .BANDWIDTH("OPTIMIZED"),
                .CLKFBOUT_MULT(50),
                .CLKFBOUT_PHASE(0.0),
                .CLKIN1_PERIOD(50.0),
                .CLKOUT0_DIVIDE(10),
                .CLKOUT0_DUTY_CYCLE(0.5),
                .CLKOUT0_PHASE(0.0),
                .DIVCLK_DIVIDE(1),
                .REF_JITTER1(0.010),
                .STARTUP_WAIT("FALSE")
            ) u_pll (
                .CLKIN1(clk20),
                .CLKFBIN(clkfb),
                .RST(~reset_n),
                .PWRDWN(1'b0),
                .CLKFBOUT(clkfb_unbuffered),
                .CLKOUT0(pll_clk),
                .CLKOUT1(), .CLKOUT2(), .CLKOUT3(), .CLKOUT4(), .CLKOUT5(),
                .LOCKED(pll_locked)
            );

            BUFG u_feedback_buf (.I(clkfb_unbuffered), .O(clkfb));
            BUFG u_core_buf (.I(pll_clk), .O(core_clk));
        end
    endgenerate

    wire reset_sync_n = reset_n & pll_locked;
    (* ASYNC_REG="TRUE" *) reg [1:0] reset_pipe=0;
    always @(posedge core_clk or negedge reset_sync_n) begin
        if (!reset_sync_n) reset_pipe <= 2'b00;
        else reset_pipe <= {reset_pipe[0], 1'b1};
    end
    assign core_reset_n = reset_pipe[1];
endmodule
