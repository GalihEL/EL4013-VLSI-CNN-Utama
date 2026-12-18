# Vivado Batch Synthesis Script for AMD Spartan-7 XC7S25CSGA225-1
# Jalankan dari folder UAS/:
#   vivado -mode batch -source fpga/synth_xc7s25.tcl
# Atau tentukan nama top module:
#   vivado -mode batch -source fpga/synth_xc7s25.tcl -tclargs my_top_module

set part_name "xc7s25csga225-1"
set top_module "cnn_top"
if {$argc >= 1} {
    set top_module [lindex $argv 0]
}

set script_dir [file dirname [file normalize [info script]]]
set root_dir   [file dirname $script_dir]
set rtl_dir    [file join $root_dir "hw_rtl" "rtl"]
set xdc_dir    [file join $script_dir "constraints"]
set rpt_dir    [file join $script_dir "reports"]

set xdc_file [file join $xdc_dir "clock.xdc"]
if {$argc >= 2} {
    set xdc_file [lindex $argv 1]
}

file mkdir $rpt_dir

set rtl_files [glob -nocomplain -directory $rtl_dir *.v]
if {[llength $rtl_files] == 0} {
    puts "ERROR: Tidak ada file .v di $rtl_dir"
    exit 1
}

puts "=== Target Part : $part_name ==="
puts "=== Top Module  : $top_module ==="
puts "=== XDC File    : $xdc_file ==="
puts "=== RTL Files   : $rtl_files ==="

foreach f $rtl_files {
    read_verilog -sv $f
}

if {[file exists $xdc_file]} {
    puts "=== Reading XDC : $xdc_file ==="
    read_xdc $xdc_file
}

synth_design -top $top_module -part $part_name

report_utilization -file [file join $rpt_dir "${top_module}_utilization_synth.rpt"]
report_utilization -hierarchical -file [file join $rpt_dir "${top_module}_utilization_hier_synth.rpt"]
report_timing_summary -file [file join $rpt_dir "${top_module}_timing_synth.rpt"]

puts "=== Sintesis selesai. Cek laporan di: $rpt_dir ==="
