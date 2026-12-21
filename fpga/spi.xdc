# Pin assignments verified against ZERO7 FPGA Connection Table (J6 and X1).
set_property -dict {PACKAGE_PIN B13 IOSTANDARD LVCMOS33} [get_ports clk]
create_clock -name CLK20M -period 50.000 [get_ports clk]

set_property -dict {PACKAGE_PIN R4 IOSTANDARD LVCMOS33} [get_ports btn]
set_property -dict {PACKAGE_PIN A8 IOSTANDARD LVCMOS33} [get_ports rp_gpio11]
set_property -dict {PACKAGE_PIN A6 IOSTANDARD LVCMOS33} [get_ports rp_gpio10]
set_property -dict {PACKAGE_PIN A7 IOSTANDARD LVCMOS33} [get_ports rp_gpio9]
set_property -dict {PACKAGE_PIN D9 IOSTANDARD LVCMOS33} [get_ports rp_gpio8]
set_property -dict {PACKAGE_PIN A5 IOSTANDARD LVCMOS33} [get_ports rp_gpio22]
set_property -dict {PACKAGE_PIN R3 IOSTANDARD LVCMOS33} [get_ports led_left]
set_property -dict {PACKAGE_PIN R2 IOSTANDARD LVCMOS33} [get_ports led_right]

# SPI inputs pass through the wrapper's asynchronous-input synchronizers.
# Vivado derives the internal core clock from the PLL and the CLK20M source.
set_false_path -from [get_ports {btn rp_gpio8 rp_gpio10 rp_gpio11}]
set_false_path -to [get_ports {rp_gpio9 rp_gpio22 led_left led_right}]

# ZERO7 connection table, H5 CFGBVS tied to VCC3V3, bank 0 at 3.3 V.
set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]

set_property DRIVE 4 [get_ports {rp_gpio9 rp_gpio22}]
set_property SLEW SLOW [get_ports {rp_gpio9 rp_gpio22}]
set_property PULLTYPE PULLUP [get_ports rp_gpio8]
set_property PULLTYPE PULLDOWN [get_ports rp_gpio11]
