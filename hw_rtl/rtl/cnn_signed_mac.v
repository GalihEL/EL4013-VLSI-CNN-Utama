`timescale 1ns / 1ps

// Streaming signed MAC shared by the convolution layers. P is the number of
// products accepted per term beat (the supported configurations are 1, 4, 8).
module cnn_signed_mac #(
    parameter P = 8
)(
    input  wire                  clk,
    input  wire                  rst_n,
    input  wire                  op_valid,
    output wire                  op_ready,
    input  wire [6:0]            term_count,
    input  wire signed [31:0]    bias,
    input  wire                  apply_relu,
    input  wire signed [7:0]     residual,
    input  wire                  term_valid,
    output wire                  term_ready,
    output wire [6:0]            term_base,
    input  wire [P*8-1:0]        term_data,
    input  wire [P*8-1:0]        weight_data,
    output reg                   result_valid,
    input  wire                  result_ready,
    output reg signed [7:0]      result_data
);
    reg active;
    reg [6:0] active_term_count;
    reg [6:0] terms_seen;
    reg signed [31:0] accumulator;
    reg signed [7:0] residual_latched;
    reg relu_latched;

    wire signed [15:0] products [0:P-1];
    wire signed [31:0] accumulator_next;
    wire signed [31:0] group_terms [0:P];
    wire signed [32:0] rounded_value;
    wire signed [32:0] scaled_value;
    wire signed [32:0] residual_value;
    wire signed [32:0] final_wide_value;
    wire last_beat;
    wire signed [31:0] group_sum;
    genvar product_index;

    generate
        for (product_index = 0; product_index < P; product_index = product_index + 1) begin : g_products
            assign products[product_index] =
                $signed(term_data[product_index*8 +: 8]) *
                $signed(weight_data[product_index*8 +: 8]);

            assign group_terms[product_index + 1] =
                ((terms_seen + product_index) < active_term_count) ?
                (group_terms[product_index] +
                 {{16{products[product_index][15]}}, products[product_index]}) :
                group_terms[product_index];
        end
    endgenerate
    assign group_terms[0] = 32'sd0;
    assign group_sum = group_terms[P];

    assign op_ready = !active && !result_valid;
    assign term_ready = active && !result_valid;
    assign term_base = terms_seen;
    assign accumulator_next = accumulator + group_sum;
    assign last_beat = (terms_seen + P) >= active_term_count;

    // Widen the rounding addition and residual so an INT32 endpoint cannot
    // wrap before the arithmetic shift or the final signed saturation.
    assign rounded_value = {accumulator_next[31], accumulator_next} + 33'sd64;
    assign scaled_value = rounded_value >>> 7;
    assign residual_value = {{25{residual_latched[7]}}, residual_latched};
    assign final_wide_value = scaled_value + residual_value;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            active            <= 1'b0;
            active_term_count <= 7'd0;
            terms_seen        <= 7'd0;
            accumulator       <= 32'sd0;
            residual_latched  <= 8'sd0;
            relu_latched      <= 1'b0;
            result_valid      <= 1'b0;
            result_data       <= 8'sd0;
        end else begin
            if (result_valid && result_ready)
                result_valid <= 1'b0;

            if (op_valid && op_ready) begin
                active            <= 1'b1;
                active_term_count <= term_count;
                terms_seen        <= 7'd0;
                accumulator       <= bias;
                residual_latched  <= residual;
                relu_latched      <= apply_relu;
            end else if (term_valid && term_ready) begin
                accumulator <= accumulator_next;
                if (last_beat) begin
                    active       <= 1'b0;
                    result_valid <= 1'b1;
                    if (relu_latched) begin
                        if (final_wide_value < 33'sd0)
                            result_data <= 8'sd0;
                        else if (final_wide_value > 33'sd127)
                            result_data <= 8'sd127;
                        else
                            result_data <= final_wide_value[7:0];
                    end else begin
                        if (final_wide_value < -33'sd128)
                            result_data <= -8'sd128;
                        else if (final_wide_value > 33'sd127)
                            result_data <= 8'sd127;
                        else
                            result_data <= final_wide_value[7:0];
                    end
                end else begin
                    terms_seen <= terms_seen + P;
                end
            end
        end
    end
endmodule
