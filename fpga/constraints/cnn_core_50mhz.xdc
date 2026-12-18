# OOC comparison at the same verified target for both cores.
create_clock -period 20.000 -name core_clk [get_ports clk]
set data_inputs [remove_from_collection [all_inputs] [get_ports {clk rst_n}]]
set_input_delay -clock core_clk -min 0.500 $data_inputs
set_input_delay -clock core_clk -max 2.000 $data_inputs
set_output_delay -clock core_clk -min 0.000 [all_outputs]
set_output_delay -clock core_clk -max 2.000 [all_outputs]
set_false_path -from [get_ports rst_n]
