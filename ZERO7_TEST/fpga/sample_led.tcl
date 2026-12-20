# Single XC7S25, no flash, no EXTEST. SAMPLE after startup only.
# AMD UG470 tables 1-1 and JTAG instructions, xc7s25_csga225.bsd.
set mhz [lindex $argv 0]
if {$mhz ni {100 125 150}} {error "Invalid frequency"}
set bit [lindex $argv 1]
if {$bit ne "" && (![file isfile $bit] || [file tail $bit] ne "zero7_test_${mhz}MHz.bit")} {error "Bad image"}
open_hw_manager
connect_hw_server -url localhost:3121
set targets [get_hw_targets -quiet]
if {[llength $targets]!=1} {error "Need exactly one adapter"}
set t [lindex $targets 0]
current_hw_target $t
if {![string match -nocase "*JTAG-HS3*" [get_property PARAM.DEVICE $t]]} {error "Wrong adapter"}
set_property PARAM.FREQUENCY 3000000 $t
open_hw_target
set ds [get_hw_devices -quiet]
if {[llength $ds]!=1} {error "Expected only one device"}
set d [lindex $ds 0]
if {[get_property PART $d] ne "xc7s25"} {error "Expected xc7s25"}
puts "TEST_DEVICE_FOUND xc7s25"
current_hw_device $d
if {$bit ne ""} {
    set_property PROGRAM.FILE $bit $d
    program_hw_devices $d
    puts "TEST_PROGRAMMED [file tail $bit] SRAM"
}
refresh_hw_device -update_hw_probes false $d
foreach {p expected} {BIT00_CRC_ERROR 0 BIT04_END_OF_STARTUP_(EOS)_STATUS 1 BIT14_DONE_PIN 1} {
    set x [get_property REGISTER.CONFIG_STATUS.$p $d]
    puts "CHECK $p $x"
    if {$x ne $expected} {error "Configuration check failed"}
}
close_hw_target
current_hw_target $t
open_hw_target -jtag_mode true
proc check_id {} {
    run_state_hw_jtag RESET
    run_state_hw_jtag IDLE
    scan_ir_hw_jtag 6 -tdi 09
    set id [string trim [scan_dr_hw_jtag 32 -tdi 00000000]]
    puts "SAMPLE_ID $id"
    if {![regexp -nocase {^(0x)?[0-9a-f]?37c4093$} $id]} {error "Unexpected IDCODE"}
}
proc observe {} {
    check_id
    scan_ir_hw_jtag 6 -tdi 01
    set f [open samples.tsv w]
    puts $f "start_us\tend_us\tbsr_hex"
    set zero [string repeat 0 127]
    set t0 [clock microseconds]
    set n 0
    while {[clock microseconds]-$t0 < 12000000 && $n<1000} {
        set a [clock microseconds]
        set data [scan_dr_hw_jtag 507 -tdi $zero]
        set b [clock microseconds]
        puts $f "[expr {$a-$t0}]\t[expr {$b-$t0}]\t$data"
        incr n
        after 14
    }
    close $f
    check_id
    puts "SAMPLE_COUNT $n"
}
set failed [catch {observe} msg]
catch {run_state_hw_jtag RESET}
close_hw_target
close_hw_manager
if {$failed} {error $msg}
exit

