`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company:     DSP Lab
// Engineer:    Yuki Imamura
// 
// Create Date: 2026/05/27 18:03:01
// Design Name: 
// Module Name: pi_button_receiver
// Project Name: 
// Target Devices: 
// Tool Versions: 
// Description: 
// 
// Dependencies: 
// 
// Revision:
// Revision 0.01 - File Created
// Additional Comments:
// 
//////////////////////////////////////////////////////////////////////////////////

module pi_button_receiver (
    input  wire clk,         // ZERO7 System Clock (20MHz)
    input  wire rp_gpio27,   // Signal from Raspberry Pi (GPIO 27)
    output wire rp_gpio2,    // ZERO7 LED
    output wire rp_gpio22,
    output wire rp_gpio3,
    output wire rp_gpio4     // To fix Raspberry Pi button conflict
);

    reg pi_signal;
    // ----------------------------------------------------
    // 2-Stage Synchronizer for Asynchronous Input
    // ----------------------------------------------------
    reg sync1;
    reg sync2;

    always @(posedge clk) begin
        pi_signal <= rp_gpio27;
        
        sync1 <= pi_signal;
        sync2 <= sync1;     
    end

    // ----------------------------------------------------
    // Output Logic
    // ----------------------------------------------------
    assign rp_gpio2 = sync2;
    assign rp_gpio22 = sync2;
    assign rp_gpio4 = 1'b1; // for button
    assign rp_gpio3 = 1'b0; //
    
    // ----------------------------------------------------
    // ILA Instantiation
    // ----------------------------------------------------
    ila_0 u_ila (
      .clk(clk),
      .probe0(rp_gpio27),
      .probe1(sync1),
      .probe2(rp_gpio4),
      .probe3(rp_gpio2) 
    );
endmodule
