# Called in Vivado batch. Only 'program' loads volatile configuration.
set action [lindex $argv 0]
if {$action ni {detect program spi}} {error "Use detect, program or spi"}
if {$action ne "detect"} {
    set bit [file normalize [lindex $argv 1]]
    set expected [expr {$action eq "program" ? "zero7_test_100MHz.bit" : "spi_125MHz.bit"}]
    if {![file isfile $bit] || [file tail $bit] ne $expected} {error "Missing bitstream"}
}
open_hw_manager
connect_hw_server -url localhost:3121
set targets [get_hw_targets -quiet]
puts "TEST_CABLES [llength $targets]"
if {[llength $targets]!=1} {
    puts "STOP: need one local programming cable. Check USB, cable type, drivers, and target power."
    close_hw_manager
    exit 2
}
set target [lindex $targets 0]
current_hw_target $target
set_property PARAM.FREQUENCY 3000000 $target
open_hw_target
set devices [get_hw_devices -quiet]
puts "TEST_CHAIN [llength $devices]"
if {[llength $devices]!=1} {
    puts "STOP: expected one device. Check the chain in Hardware Manager."
    close_hw_target
    close_hw_manager
    exit 3
}
set device [lindex $devices 0]
set part [get_property PART $device]
puts "TEST_PART $part"
if {![string equal -nocase $part xc7s25]} {
    puts "STOP: expected xc7s25 on ZERO7."
    close_hw_target
    close_hw_manager
    exit 4
}
puts "TEST_DEVICE_FOUND xc7s25"
if {$action ne "detect"} {
    current_hw_device $device
    set_property PROGRAM.FILE $bit $device
    program_hw_devices $device
    refresh_hw_device -update_hw_probes false $device
    puts "TEST_PROGRAMMED [file tail $bit] (SRAM only)"
    if {$action eq "program"} {puts "Observe D5 and D6 for at least 10 seconds"}
}
close_hw_target
close_hw_manager
