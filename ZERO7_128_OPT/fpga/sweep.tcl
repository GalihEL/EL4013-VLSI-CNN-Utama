# Static timing sweep on ONE routed netlist; never label these independent routes.
# Only change the clock primitive. Do not relax data path exceptions.
set pll [get_cells -hier -filter {REF_NAME == PLLE2_ADV}]
if {[llength $pll]!=1} {error "Expected a single PLL"}
set pin [get_pins -of_objects $pll -filter {REF_PIN_NAME == CLKOUT0}]
proc measure {pll pin m d} {
    set_property CLKFBOUT_MULT $m $pll
    set_property CLKOUT0_DIVIDE $d $pll
    update_timing
    set c [get_clocks -of_objects $pin]
    if {[llength $c]!=1} {error "Missing generated clock"}
    set period [get_property PERIOD $c]
    if {abs($period-50.0*$d/$m)>0.002} {error "PLL did not propagate, got $period ns"}
    set ss [get_property SLACK [get_timing_paths -max_paths 1 -delay_type max]]
    set hs [get_property SLACK [get_timing_paths -max_paths 1 -delay_type min]]
    if {$ss eq "" || $hs eq ""} {error "No constrained setup/hold path"}
    return [list $period $ss $hs]
}
set f [open sweep.tsv w]
puts $f "M\tD\tperiod_ns\twns_ns\twhs_ns"
set best {}
foreach {m d} {50 20 50 16 48 12 45 10 50 10 44 8 48 8 50 8 44 7 45 7 46 7 40 6 47 7 48 7 42 6 50 7 43 6 44 6 45 6 46 6 47 6 48 6 49 6 50 6 42 5 43 5 44 5 45 5 46 5 47 5 48 5 49 5 50 5} {
    lassign [measure $pll $pin $m $d] period ss hs
    puts $f "$m\t$d\t$period\t$ss\t$hs"
    flush $f
    puts "PLL STA: $m / $d -> $period ns setup $ss hold $hs"
    if {$ss>=0 && $hs>=0} {set best [list $m $d]}
}
close $f
if {[llength $best]} {
    lassign $best m d
    measure $pll $pin $m $d
    report_route_status -file best_route.rpt
    report_timing_summary -check_timing_verbose -report_unconstrained -file best_timing.rpt
    report_drc -file best_drc.rpt
    if {[lindex $argv 1] eq "bit"} {write_bitstream -force best_m${m}_d${d}.bit}
}
