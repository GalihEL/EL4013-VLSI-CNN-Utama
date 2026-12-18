## This file is a general .xdc for the Zero7
## To use it in a project:
## - uncomment the lines corresponding to used pins
## - rename the used ports (in each line, after get_ports) according to the top level signal names in the project

# ports used: 

##Clock (20MHz, 3.3V)
set_property -dict { PACKAGE_PIN B13    IOSTANDARD LVCMOS33 } [get_ports { clk }];
create_clock -add -name sys_clk_pin -period 50.00 -waveform {0 25} [get_ports { clk }];


##Buttons
set_property -dict { PACKAGE_PIN R4     IOSTANDARD LVCMOS33 } [get_ports { btn }];      #IO_L23P_T3_34


##LEDs
# 飯塚ZERO7: On-board LEDs
set_property -dict { PACKAGE_PIN N1     IOSTANDARD LVCMOS33 } [get_ports { led_rgb }];  #IO_L22N_T3_34
set_property -dict { PACKAGE_PIN R3     IOSTANDARD LVCMOS33 } [get_ports { led_left }]; #IO_L23N_T3_34
set_property -dict { PACKAGE_PIN R2     IOSTANDARD LVCMOS33 } [get_ports { led_right}]; #IO_L24P_T3_34


#ZERO7 to GPIO
set_property -dict { PACKAGE_PIN B1     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio2 }]; #IO_L4N_T0_34 #GPIO 3pin
set_property -dict { PACKAGE_PIN B2     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio3 }]; #IO_L2P_T0_34 #GPIO 5pin
set_property -dict { PACKAGE_PIN A2     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio4 }]; #IO_L2N_T0_34 #GPIO 7pin
set_property -dict { PACKAGE_PIN A3     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio17}]; #IO_L2N_T0_34 #GPIO 11pin
set_property -dict { PACKAGE_PIN A4     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio27}]; #IO_L2N_T0_34 #GPIO 13pin
set_property -dict { PACKAGE_PIN A5     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio22}]; #IO_L2N_T0_34 #GPIO 15pin
set_property -dict { PACKAGE_PIN A6     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio10}]; #IO_L2N_T0_34 #GPIO 19pin
set_property -dict { PACKAGE_PIN A7     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio9 }]; #IO_L2N_T0_34 #GPIO 21pin
set_property -dict { PACKAGE_PIN A8     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio11}]; #IO_L2N_T0_34 #GPIO 23pin
set_property -dict { PACKAGE_PIN A9     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio5 }]; #IO_L2N_T0_34 #GPIO 29pin
set_property -dict { PACKAGE_PIN A19    IOSTANDARD LVCMOS33 } [get_ports { rp_gpio6 }]; #IO_L2N_T0_34 #GPIO 31pin
set_property -dict { PACKAGE_PIN B10    IOSTANDARD LVCMOS33 } [get_ports { rp_gpio13}]; #IO_L2N_T0_34 #GPIO 33pin

set_property -dict { PACKAGE_PIN B6     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio14}]; #IO_L2N_T0_34 #GPIO 8pin
set_property -dict { PACKAGE_PIN C7     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio15}]; #IO_L2N_T0_34 #GPIO 10pin
set_property -dict { PACKAGE_PIN D7     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio12}]; #IO_L2N_T0_34 #GPIO 12pin
set_property -dict { PACKAGE_PIN C8     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio23}]; #IO_L2N_T0_34 #GPIO 16pin
set_property -dict { PACKAGE_PIN D8     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio24}]; #IO_L2N_T0_34 #GPIO 18pin
set_property -dict { PACKAGE_PIN C9     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio25}]; #IO_L2N_T0_34 #GPIO 22pin
set_property -dict { PACKAGE_PIN D9     IOSTANDARD LVCMOS33 } [get_ports { rp_gpio8 }]; #IO_L2N_T0_34 #GPIO 24pin
set_property -dict { PACKAGE_PIN C10    IOSTANDARD LVCMOS33 } [get_ports { rp_gpio7 }]; #IO_L2N_T0_34 #GPIO 26pin
set_property -dict { PACKAGE_PIN D10    IOSTANDARD LVCMOS33 } [get_ports { rp_gpio12}]; #IO_L2N_T0_34 #GPIO 32pin

# ZERO7 Left PMOD J1
set_property -dict { PACKAGE_PIN D15    IOSTANDARD LVCMOS33 } [get_ports { pmod1_1  }]; #IO_L2N_T0_34 #GPIO 8pin
set_property -dict { PACKAGE_PIN E15    IOSTANDARD LVCMOS33 } [get_ports { pmod1_2  }]; #IO_L2N_T0_34 #GPIO 10pin
set_property -dict { PACKAGE_PIN F15    IOSTANDARD LVCMOS33 } [get_ports { pmod1_3  }]; #IO_L2N_T0_34 #GPIO 12pin
set_property -dict { PACKAGE_PIN G15    IOSTANDARD LVCMOS33 } [get_ports { pmod1_4  }]; #IO_L2N_T0_34 #GPIO 16pin
set_property -dict { PACKAGE_PIN E13    IOSTANDARD LVCMOS33 } [get_ports { pmod1_5  }]; #IO_L2N_T0_34 #GPIO 18pin
set_property -dict { PACKAGE_PIN E14    IOSTANDARD LVCMOS33 } [get_ports { pmod1_6  }]; #IO_L2N_T0_34 #GPIO 22pin
set_property -dict { PACKAGE_PIN F14    IOSTANDARD LVCMOS33 } [get_ports { pmod1_7  }]; #IO_L2N_T0_34 #GPIO 24pin
set_property -dict { PACKAGE_PIN G14    IOSTANDARD LVCMOS33 } [get_ports { pmod1_8  }]; #IO_L2N_T0_34 #GPIO 26pin

# ZERO7 Left PMOD J2
set_property -dict { PACKAGE_PIN G13    IOSTANDARD LVCMOS33 } [get_ports { pmod2_1  }]; #IO_L2N_T0_34 #GPIO 8pin
set_property -dict { PACKAGE_PIN G11    IOSTANDARD LVCMOS33 } [get_ports { pmod2_2  }]; #IO_L2N_T0_34 #GPIO 10pin
set_property -dict { PACKAGE_PIN E11    IOSTANDARD LVCMOS33 } [get_ports { pmod2_3  }]; #IO_L2N_T0_34 #GPIO 12pin
set_property -dict { PACKAGE_PIN D12    IOSTANDARD LVCMOS33 } [get_ports { pmod2_4  }]; #IO_L2N_T0_34 #GPIO 16pin
set_property -dict { PACKAGE_PIN G12    IOSTANDARD LVCMOS33 } [get_ports { pmod2_5  }]; #IO_L2N_T0_34 #GPIO 18pin
set_property -dict { PACKAGE_PIN F11    IOSTANDARD LVCMOS33 } [get_ports { pmod2_6  }]; #IO_L2N_T0_34 #GPIO 22pin
set_property -dict { PACKAGE_PIN E12    IOSTANDARD LVCMOS33 } [get_ports { pmod2_7  }]; #IO_L2N_T0_34 #GPIO 24pin
set_property -dict { PACKAGE_PIN D13    IOSTANDARD LVCMOS33 } [get_ports { pmod2_8  }]; #IO_L2N_T0_34 #GPIO 26pin
