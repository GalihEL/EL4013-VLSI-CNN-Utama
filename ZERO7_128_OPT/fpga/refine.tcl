# Re-open the final placed and routed checkpoint, leaving all data paths
# unchanged. Check integer PLL settings near the pass/fail transition.
set_param general.maxThreads 2
open_checkpoint routed.dcp
set pll [get_cells -hier -filter {REF_NAME == PLLE2_ADV}]
if {[llength $pll]!=1} {error "Expected exactly one PLLE2_ADV"}
set pin [get_pins -of_objects $pll -filter {REF_PIN_NAME == CLKOUT0}]
proc test_clock {m d} {
    global pll pin
    set_property CLKFBOUT_MULT $m $pll
    set_property CLKOUT0_DIVIDE $d $pll
    update_timing
    set clocks [get_clocks -of_objects $pin]
    if {[llength $clocks] != 1} {error "Expected one generated clock"}
    set p [get_property PERIOD $clocks]
    if {abs($p-50.0*$d/$m)>0.002} {error "Unexpected generated period"}
    set ss [get_property SLACK [get_timing_paths -max_paths 1 -delay_type max]]
    set hs [get_property SLACK [get_timing_paths -max_paths 1 -delay_type min]]
    if {$ss eq "" || $hs eq ""} {error "Unconstrained clock"}
    return [list $p $ss $hs]
}
# Test every M,D pair between the coarse sweep's passing and failing points.
# 20 MHz, DIVCLK=1. M=40..64 gives VCO 800..1280 MHz. M<=64 by UG953.
set low [lindex $argv 0]
set high [lindex $argv 1]
set points {}
for {set m 40} {$m<=64} {incr m} {
    for {set d 1} {$d<=128} {incr d} {
        set freq [expr {20.0*$m/$d}]
        if {$freq>=$low-0.0001 && $freq<=$high+0.0001} {
            lappend points [list $freq $m $d]
        }
    }
}
set f [open refine.tsv w]
puts $f "M\tD\tperiod_ns\twns_ns\twhs_ns"
set best {}
set win -1
foreach row [lsort -real -index 0 $points] {
    lassign $row freq m d
    lassign [test_clock $m $d] p ss hs
    puts $f "$m\t$d\t$p\t$ss\t$hs"
    flush $f
    puts "REFINE $freq MHz setup $ss hold $hs"
    if {$ss>=0 && $hs>=0 && $freq>$win} {set best [list $m $d]; set win $freq}
}
close $f
if {![llength $best]} {error "Could not reproduce the passing point"}
lassign $best m d
test_clock $m $d
report_timing_summary -check_timing_verbose -report_unconstrained -file fine_timing.rpt
report_drc -file fine_drc.rpt
report_route_status -file fine_route.rpt
write_bitstream -force fine_m${m}_d${d}.bit
# A second, lower-clock board candidate with the final synchronous-reset RTL.
lassign [test_clock 50 8] p ss hs
if {$ss>=0 && $hs>=0} {
    report_timing_summary -check_timing_verbose -report_unconstrained -file demo_timing.rpt
    report_drc -file demo_drc.rpt
    write_bitstream -force demo_125MHz.bit
}
