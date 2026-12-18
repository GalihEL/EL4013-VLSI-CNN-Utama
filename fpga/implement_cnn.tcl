# Run from sw/ so the trained ROM initializers resolve under trained_64x64/.
# vivado -mode batch -source ../fpga/implement_cnn.tcl -tclargs proposed 64 8 <report-dir>
if {$argc ni {4 5 6}} {
    error "Usage: implement_cnn.tcl baseline|proposed|board|bankbaseline|bankproposed 64|128 1|4|8 report-directory ?threads? ?all|synth?"
}
lassign $argv variant size pes report_dir threads stage
if {$variant ni {baseline proposed board bankbaseline bankproposed} || $size ni {64 128} || $pes ni {1 4 8}} {
    error "Unsupported variant, image size, or PE count: $variant $size $pes"
}

set part xc7s25csga225-1
set board [expr {$variant eq "board"}]
set memory_probe [expr {$variant in {bankbaseline bankproposed}}]
set script_dir [file dirname [file normalize [info script]]]
set root [file dirname $script_dir]
set report_dir [file normalize $report_dir]
file mkdir $report_dir
set report_name [expr {$memory_probe ? "${variant}_${size}" : "${variant}_${size}_p${pes}"}]
set prefix [file join $report_dir $report_name]
if {$threads eq ""} { set threads 4 }
if {$stage eq ""} { set stage all }
if {$stage ni {all synth} || ($memory_probe && $stage ne "synth")} {
    error "Unsupported build stage for $variant: $stage"
}
if {![string is integer -strict $threads] || $threads < 1 || $threads > 8} {
    error "Unsupported thread count: $threads"
}
set_param general.maxThreads $threads

if {[llength [get_parts -quiet $part]] != 1} {
    error "Vivado device support missing for $part"
}
if {$memory_probe} {
    read_verilog -sv [list [file join $root hw_rtl rtl cnn_row_banks.v] \
        [file join $script_dir probes zero7_frame_store_probe.v]]
    set top zero7_frame_store_probe
    set generics [list IMG_W=$size IMG_H=$size ROW_BUFFERED=[expr {$variant eq "bankproposed"}]]
    read_xdc [list [file join $script_dir constraints cnn_core_50mhz.xdc]]
    synth_design -top $top -part $part -mode out_of_context -generic $generics
} elseif {$board} {
    # read_verilog expects a Tcl list; a bare path with spaces is split.
    read_verilog -sv [lsort [glob -directory [file join $root hw_rtl rtl] *.v]]
    set generics [list IMG_W=$size IMG_H=$size P=$pes]
    set top zero7_cnn_top
    read_xdc [list [file join $script_dir constraints zero7_cnn.xdc]]
    synth_design -top $top -part $part -generic $generics
} else {
    read_verilog -sv [lsort [glob -directory [file join $root hw_rtl rtl] *.v]]
    set generics [list IMG_W=$size IMG_H=$size P=$pes]
    set top cnn_${variant}_top
    read_xdc [list [file join $script_dir constraints cnn_core_50mhz.xdc]]
    synth_design -top $top -part $part -mode out_of_context -generic $generics
}

report_utilization -file ${prefix}_utilization_synth.rpt
report_utilization -hierarchical -file ${prefix}_utilization_hier_synth.rpt
report_timing_summary -file ${prefix}_timing_synth.rpt
set latch_count [llength [get_cells -quiet -hierarchical -filter {REF_NAME =~ LD*}]]
if {$latch_count != 0} {
    error "$top inferred $latch_count latches"
}
if {$stage eq "synth"} {
    report_ram_utilization -include_lutram -file ${prefix}_ram_utilization_synth.rpt
    return
}

opt_design
report_ram_utilization -include_lutram -file ${prefix}_ram_utilization_opt.rpt
place_design
route_design
report_route_status -file ${prefix}_route_status.rpt
report_utilization -file ${prefix}_utilization_route.rpt
report_utilization -hierarchical -file ${prefix}_utilization_hier.rpt
report_timing_summary -check_timing_verbose -report_unconstrained -file ${prefix}_timing_route.rpt
report_power -file ${prefix}_power.rpt
report_drc -file ${prefix}_drc.rpt
if {$board} {
    report_cdc -details -file ${prefix}_cdc.rpt
}

set setup_path [get_timing_paths -quiet -delay_type max -max_paths 1]
set hold_path [get_timing_paths -quiet -delay_type min -max_paths 1]
if {[llength $setup_path] != 1 || [llength $hold_path] != 1} {
    error "No constrained post-route setup or hold path for $top"
}
set wns [get_property SLACK $setup_path]
set whs [get_property SLACK $hold_path]
set clocks [get_clocks -quiet]
set fh [open ${prefix}_route_metrics.tsv w]
puts $fh "part\t[get_property PART [current_design]]"
puts $fh "vivado_version\t[version -short]"
puts $fh "top\t$top"
puts $fh "image_size\t$size"
puts $fh "pes\t$pes"
puts $fh "wns_ns\t$wns"
puts $fh "whs_ns\t$whs"
puts $fh "latch_count\t$latch_count"
foreach clock $clocks {
    puts $fh "clock_period_ns:$clock\t[get_property PERIOD $clock]"
}
close $fh

if {$wns < 0 || $whs < 0} {
    error "Post-route timing failed for $top: WNS $wns ns, WHS $whs ns"
}
if {$board} {
    write_bitstream -force ${prefix}.bit
}
