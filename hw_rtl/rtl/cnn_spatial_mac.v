`timescale 1ns / 1ps

// Nine-tap spatial MAC with P parallel lanes.
//
// `op_reduce=0`: one input 3x3 window is broadcast to P independent output
//                 lanes. Each lane has its own weights and accumulator.
// `op_reduce=1`: P input-channel windows and their weights are reduced into
//                 one output lane. The low lane carries scalar bias/residual.
//
// `term_data` and `weight_data` are tap-major, then lane-major:
//   byte_index = tap*P + lane, tap=0..8, lane=0..P-1.
// In broadcast mode, only term_data[tap*P] is used for each tap (one shared
// window). In reduce mode, all P input windows are used. Unused lanes on a
// partial final group must be zero padded by the producer.
//
// A request latches control/bias/residual. Every accepted term beat contributes
// one channel (broadcast mode) or one P-channel group (reduce mode). `term_first` replaces
// the running sum with bias + this beat; `term_last` emits the requantized
// result. The arithmetic matches the project's signed INT8 / INT32 contract:
// round-half-up (acc+64) >>> 7, residual after requantization, then saturation.
module cnn_spatial_mac #(
    parameter P = 8
)(
    input  wire                    clk,
    input  wire                    rst_n,
    input  wire                    op_valid,
    output wire                    op_ready,
    input  wire                    op_reduce,
    input  wire [P*32-1:0]         bias_data,
    input  wire                    apply_relu,
    input  wire [P*8-1:0]          residual_data,
    input  wire                    term_valid,
    output wire                    term_ready,
    input  wire                    term_first,
    input  wire                    term_last,
    input  wire [9*P*8-1:0]        term_data,
    input  wire [9*P*8-1:0]        weight_data,
    output reg                     result_valid,
    input  wire                    result_ready,
    output reg  [P*8-1:0]          result_data
);
    reg active;
    reg reduce_latched;
    reg relu_latched;
    reg [P*32-1:0] bias_latched;
    reg [P*8-1:0] residual_latched;
    reg [P*32-1:0] accumulator;

    localparam REDUCE_W = 19 + $clog2(P);

    wire op_fire;
    wire term_fire;
    wire reduce_select;
    wire [P*32-1:0] bias_select;
    wire [P*8-1:0] residual_select;
    wire relu_select;
    wire signed [15:0] products [0:9*P-1];
    wire signed [18:0] tap_sum [0:P-1];
    wire signed [31:0] lane_sum [0:P-1];
    wire signed [REDUCE_W-1:0] reduced_lanes;
    wire signed [31:0] accumulator_next [0:P-1];
    wire signed [32:0] rounded [0:P-1];
    wire signed [32:0] scaled [0:P-1];
    wire signed [32:0] residual_wide [0:P-1];
    wire signed [32:0] final_value [0:P-1];

    genvar lane;
    genvar tap;
    generate
        for (lane = 0; lane < P; lane = lane + 1) begin : g_lane
            for (tap = 0; tap < 9; tap = tap + 1) begin : g_tap
                localparam TERM_INDEX = tap*P + lane;
                wire signed [7:0] input_byte;
                assign input_byte = !reduce_select ?
                    $signed(term_data[(tap*P)*8 +: 8]) :
                    $signed(term_data[TERM_INDEX*8 +: 8]);
                assign products[TERM_INDEX] = input_byte *
                    $signed(weight_data[TERM_INDEX*8 +: 8]);
            end

            wire signed [16:0] pair01 =
                {{1{products[lane][15]}}, products[lane]} +
                {{1{products[P+lane][15]}}, products[P+lane]};
            wire signed [16:0] pair23 =
                {{1{products[(2*P)+lane][15]}}, products[(2*P)+lane]} +
                {{1{products[(3*P)+lane][15]}}, products[(3*P)+lane]};
            wire signed [16:0] pair45 =
                {{1{products[(4*P)+lane][15]}}, products[(4*P)+lane]} +
                {{1{products[(5*P)+lane][15]}}, products[(5*P)+lane]};
            wire signed [16:0] pair67 =
                {{1{products[(6*P)+lane][15]}}, products[(6*P)+lane]} +
                {{1{products[(7*P)+lane][15]}}, products[(7*P)+lane]};
            wire signed [17:0] quad03 =
                {{1{pair01[16]}}, pair01} + {{1{pair23[16]}}, pair23};
            wire signed [17:0] quad47 =
                {{1{pair45[16]}}, pair45} + {{1{pair67[16]}}, pair67};
            wire signed [18:0] sum08 =
                {{1{quad03[17]}}, quad03} + {{1{quad47[17]}}, quad47};
            assign tap_sum[lane] = sum08 +
                {{3{products[(8*P)+lane][15]}}, products[(8*P)+lane]};
        end

        if (P == 1) begin : g_reduce_p1
            assign reduced_lanes = tap_sum[0];
        end else if (P == 4) begin : g_reduce_p4
            wire signed [19:0] pair01 =
                {{1{tap_sum[0][18]}}, tap_sum[0]} + {{1{tap_sum[1][18]}}, tap_sum[1]};
            wire signed [19:0] pair23 =
                {{1{tap_sum[2][18]}}, tap_sum[2]} + {{1{tap_sum[3][18]}}, tap_sum[3]};
            assign reduced_lanes =
                {{1{pair01[19]}}, pair01} + {{1{pair23[19]}}, pair23};
        end else if (P == 8) begin : g_reduce_p8
            wire signed [19:0] pair01 =
                {{1{tap_sum[0][18]}}, tap_sum[0]} + {{1{tap_sum[1][18]}}, tap_sum[1]};
            wire signed [19:0] pair23 =
                {{1{tap_sum[2][18]}}, tap_sum[2]} + {{1{tap_sum[3][18]}}, tap_sum[3]};
            wire signed [19:0] pair45 =
                {{1{tap_sum[4][18]}}, tap_sum[4]} + {{1{tap_sum[5][18]}}, tap_sum[5]};
            wire signed [19:0] pair67 =
                {{1{tap_sum[6][18]}}, tap_sum[6]} + {{1{tap_sum[7][18]}}, tap_sum[7]};
            wire signed [20:0] quad03 =
                {{1{pair01[19]}}, pair01} + {{1{pair23[19]}}, pair23};
            wire signed [20:0] quad47 =
                {{1{pair45[19]}}, pair45} + {{1{pair67[19]}}, pair67};
            assign reduced_lanes =
                {{1{quad03[20]}}, quad03} + {{1{quad47[20]}}, quad47};
        end else begin : g_reduce_unsupported
            assign reduced_lanes = {REDUCE_W{1'b0}};
        end

        for (lane = 0; lane < P; lane = lane + 1) begin : g_acc
            localparam IS_SCALAR_LANE = (lane == 0);
            assign lane_sum[lane] = reduce_select ?
                (IS_SCALAR_LANE ? {{(32-REDUCE_W){reduced_lanes[REDUCE_W-1]}}, reduced_lanes} : 32'sd0) :
                {{13{tap_sum[lane][18]}}, tap_sum[lane]};
            assign accumulator_next[lane] =
                (term_first ? $signed(bias_select[lane*32 +: 32]) :
                              $signed(accumulator[lane*32 +: 32])) + lane_sum[lane];
            assign rounded[lane] =
                {accumulator_next[lane][31], accumulator_next[lane]} + 33'sd64;
            assign scaled[lane] = rounded[lane] >>> 7;
            assign residual_wide[lane] =
                {{25{residual_select[lane*8+7]}}, residual_select[lane*8 +: 8]};
            assign final_value[lane] = scaled[lane] + residual_wide[lane];
        end
    endgenerate

    assign op_ready = !active && (!result_valid || result_ready);
    assign op_fire = op_valid && op_ready;
    assign term_ready = active || (op_fire && term_first);
    assign term_fire = term_valid && term_ready;
    assign reduce_select = op_fire ? op_reduce : reduce_latched;
    assign bias_select = op_fire ? bias_data : bias_latched;
    assign residual_select = op_fire ? residual_data : residual_latched;
    assign relu_select = op_fire ? apply_relu : relu_latched;

    integer result_lane;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            active           <= 1'b0;
            reduce_latched   <= 1'b0;
            relu_latched     <= 1'b0;
            bias_latched     <= {(P*32){1'b0}};
            residual_latched <= {(P*8){1'b0}};
            accumulator      <= {(P*32){1'b0}};
            result_valid     <= 1'b0;
            result_data      <= {(P*8){1'b0}};
        end else begin
            if (result_valid && result_ready)
                result_valid <= 1'b0;

            if (op_fire) begin
                active           <= 1'b1;
                reduce_latched   <= op_reduce;
                relu_latched     <= apply_relu;
                bias_latched     <= bias_data;
                residual_latched <= residual_data;
                accumulator      <= {(P*32){1'b0}};
            end

            if (term_fire) begin
                active <= !term_last;
                for (result_lane = 0; result_lane < P; result_lane = result_lane + 1) begin
                    if (!reduce_select || (result_lane == 0))
                        accumulator[result_lane*32 +: 32] <= accumulator_next[result_lane];
                end

                if (term_last) begin
                    result_valid <= 1'b1;
                    for (result_lane = 0; result_lane < P; result_lane = result_lane + 1) begin
                        if (!reduce_select || (result_lane == 0)) begin
                            if (relu_select) begin
                                if (final_value[result_lane] < 33'sd0)
                                    result_data[result_lane*8 +: 8] <= 8'sd0;
                                else if (final_value[result_lane] > 33'sd127)
                                    result_data[result_lane*8 +: 8] <= 8'sd127;
                                else
                                    result_data[result_lane*8 +: 8] <= final_value[result_lane][7:0];
                            end else begin
                                if (final_value[result_lane] < -33'sd128)
                                    result_data[result_lane*8 +: 8] <= -8'sd128;
                                else if (final_value[result_lane] > 33'sd127)
                                    result_data[result_lane*8 +: 8] <= 8'sd127;
                                else
                                    result_data[result_lane*8 +: 8] <= final_value[result_lane][7:0];
                            end
                        end
                    end
                end
            end
        end
    end
endmodule
