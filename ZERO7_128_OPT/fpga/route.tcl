# Non-project flow. Run in a clean staging directory prepared by build.py.
set_param general.maxThreads 2
set part xc7s25csga225-1
set top zero7_128_top
if {[llength [get_parts -quiet $part]] != 1} {error "Missing Spartan-7 support"}
read_verilog -sv [lsort [glob rtl/*.v rtl/*.sv]]
read_xdc board.xdc
synth_design -top $top -part $part
report_utilization -file synth_util.rpt
report_timing_summary -file synth_timing.rpt
if {[llength [get_cells -hier -quiet -filter {REF_NAME =~ LD*}]]} {error "Latches inferred"}
opt_design
place_design
if {[lindex $argv 0] eq "phys"} {phys_opt_design}
route_design
if {[lindex $argv 0] eq "phys" && [get_property SLACK [get_timing_paths -max_paths 1]] < 0} {phys_opt_design -directive Explore}
report_timing_summary -check_timing_verbose -report_unconstrained -file timing.rpt
report_utilization -file util.rpt
report_utilization -hierarchical -file hier.rpt
report_timing -delay_type max -max_paths 15 -file paths.rpt
report_clock_utilization -file clocks.rpt
report_route_status -file route.rpt
report_cdc -details -file cdc.rpt
report_drc -file drc.rpt
set setup [get_timing_paths -delay_type max -max_paths 1]
set hold [get_timing_paths -delay_type min -max_paths 1]
if {[llength $setup]!=1 || [llength $hold]!=1} {error "No constrained paths"}
set wns [get_property SLACK $setup]
set whs [get_property SLACK $hold]
set f [open metrics.tsv w]
puts $f "part\t[get_property PART [current_design]]"
puts $f "tool\t[version -short]"
puts $f "wns\t$wns"
puts $f "whs\t$whs"
foreach clock [get_clocks] {puts $f "clock:$clock\t[get_property PERIOD $clock]"}
close $f
puts "POSTROUTE setup=$wns hold=$whs"
if {$wns>=0 && $whs>=0 && [lindex $argv 1] eq "bit"} {write_bitstream -force zero7_128.bit}
if {[lindex $argv 2] eq "sweep"} {
    write_checkpoint -force routed.dcp
    if {[catch {source sweep.tcl} why]} {
        puts "SWEEP ERROR: $why"
        puts $::errorInfo
    }
}
