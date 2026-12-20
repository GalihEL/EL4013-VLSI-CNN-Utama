# Same diagnostic as 100 MHz. Target 150 MHz at placement, then
# generate both nominal clock settings from the same routed design.
set_param general.maxThreads 2
read_verilog -sv [lsort [glob rtl/*.v rtl/*.sv]]
read_xdc board.xdc
synth_design -top zero7_test -part xc7s25csga225-1
if {[llength [get_cells -hier -quiet -filter {REF_NAME =~ LD*}]]} {error "latch inferred"}
opt_design
place_design
phys_opt_design
route_design
if {[get_property SLACK [get_timing_paths -max_paths 1]] < 0} {
    phys_opt_design -directive Explore
}
write_checkpoint -force routed.dcp
set pll [get_cells -hier -filter {REF_NAME == PLLE2_ADV}]
if {[llength $pll] != 1} {error "PLL count"}
set pin [get_pins -of_objects $pll -filter {REF_PIN_NAME == CLKOUT0}]
foreach {mhz m d} {125 50 8 150 45 6} {
    set_property CLKFBOUT_MULT $m $pll
    set_property CLKOUT0_DIVIDE $d $pll
    update_timing
    set p [get_property PERIOD [get_clocks -of_objects $pin]]
    if {abs($p-1000.0/$mhz)>0.002} {error "Unexpected PLL period"}
    set wns [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
    set whs [get_property SLACK [get_timing_paths -delay_type min -max_paths 1]]
    if {$wns eq "" || $whs eq ""} {error "No constrained paths"}
    puts "SELFTEST $mhz MHz setup $wns hold $whs"
    file mkdir $mhz
    report_timing_summary -check_timing_verbose -report_unconstrained -file $mhz/timing.rpt
    report_utilization -file $mhz/util.rpt
    report_route_status -file $mhz/route.rpt
    report_drc -file $mhz/drc.rpt
    set f [open $mhz/metrics.tsv w]
    puts $f "mhz\tm\td\tperiod_ns\twns_ns\twhs_ns"
    puts $f "$mhz\t$m\t$d\t$p\t$wns\t$whs"
    close $f
    if {$wns>=0 && $whs>=0} {write_bitstream -force $mhz/zero7_test_${mhz}MHz.bit}
}
