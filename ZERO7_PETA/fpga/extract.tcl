# Offline inspection of the routed SPI design. No hardware connection.
set_param general.maxThreads 2
open_checkpoint ../../vivado/SPI_150MHz.dcp
set pll [get_cells -hier -filter {REF_NAME == PLLE2_ADV}]
if {[llength $pll] != 1} {error "Unexpected PLL count"}
set pin [get_pins -of_objects $pll -filter {REF_PIN_NAME == CLKOUT0}]
foreach {m d mhz} {45 6 150 50 8 125} {
    if {$mhz==125} {
        set_property CLKFBOUT_MULT $m $pll
        set_property CLKOUT0_DIVIDE $d $pll
    }
    update_timing
    set p [get_property PERIOD [get_clocks -of_objects $pin]]
    if {abs($p-1000.0/$mhz)>0.002} {error "Clock mismatch"}
    set wns [get_property SLACK [get_timing_paths -max_paths 1 -delay_type max]]
    set whs [get_property SLACK [get_timing_paths -max_paths 1 -delay_type min]]
    puts "VERIFY $mhz $p $wns $whs"
    if {$wns eq "" || $whs eq "" || $wns<0 || $whs<0} {error "Timing check failed"}
    report_timing_summary -file timing_${mhz}.rpt
    if {$mhz==125} {
        report_utilization -hierarchical -file hier.rpt
        report_route_status -file route.rpt
        report_drc -file drc.rpt
        write_checkpoint -force ../../vivado/SPI_125MHz.dcp
    }
}
set fp [open cells.tsv w]
set fw [open pins.tsv w]
set i 0
foreach c [get_cells -hier -filter {IS_PRIMITIVE == 1}] {
    puts $fp [join [list [get_property NAME $c] [get_property REF_NAME $c] [get_property LOC $c] [get_property BEL $c]] "\t"]
    foreach q [get_pins -quiet -of_objects $c] {
        set ns [get_nets -quiet -segments -of_objects $q]
        if {![llength $ns]} {continue}
        set n [lindex [lsort [get_property NAME $ns]] 0]
        puts $fw [join [list $i [get_property REF_PIN_NAME $q] [get_property DIRECTION $q] $n] "\t"]
    }
    incr i
    if {$i%1000==0} {puts "EXPORTED $i"}
}
close $fp
close $fw
puts "EXPORTED_TOTAL $i"
exit
