# Run from repository root.
set root [file normalize [pwd]]
set name spi_125
set top el_spi_top
set target reports
file mkdir $root/build
set work [file normalize [file join $::env(TEMP) elv3f_[pid]_[clock seconds]]]
file mkdir $work
cd $work
file mkdir reports
file copy $root/hw_rtl/rtl rtl
file copy $root/fpga/spi.xdc spi.xdc
file copy $root/weights weights
set_param general.maxThreads 1
foreach f [lsort [glob rtl/*v]] {read_verilog -sv $f}
read_xdc spi.xdc
synth_design -top $top -part xc7s25csga225-1
set_param general.maxThreads 3
report_utilization -file reports/synth.rpt
opt_design
place_design
phys_opt_design
route_design
if {[get_property SLACK [get_timing_paths -max_paths 1]]<0} {phys_opt_design -directive Explore}
report_timing_summary -check_timing_verbose -report_unconstrained -file $target/timing.rpt
report_utilization -file $target/util.rpt
report_utilization -hierarchical -file $target/hier.rpt
report_route_status -file $target/route.rpt
report_cdc -details -file $target/cdc.rpt
report_drc -file $target/drc.rpt
report_clocks -file $target/clocks.rpt
if {[catch {report_design_analysis -congestion -file $target/congestion.rpt} msg]} {puts "Congestion report skipped: $msg"}
set wns [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
set whs [get_property SLACK [get_timing_paths -delay_type min -max_paths 1]]
set dsps [llength [get_cells -hier -filter {REF_NAME == DSP48E1}]]
set f [open $target/metrics.txt w]
puts $f "part=[get_property PART [current_design]] top=$top variant=spi MHz=125 tool=[version -short] WNS=$wns WHS=$whs DSP=$dsps"
close $f
foreach r [glob reports/*] {file copy -force $r $root/build}
if {$wns eq "" || $whs eq "" || $wns<0 || $whs<0} {error "timing not closed"}
write_bitstream -force $target/v3f_$name.bit
file copy -force $target/v3f_$name.bit $root/build
puts "EL_BUILD_OK $name WNS=$wns WHS=$whs DSP=$dsps"
exit
