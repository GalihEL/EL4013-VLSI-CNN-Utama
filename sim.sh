#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p build
verilator --binary --timing -Wno-fatal --top-module tb_spi --Mdir "$work" -j 2 hw_rtl/rtl/*v hw_rtl/tb/tb_spi.sv
"$work/Vtb_spi" +COUNT=8 +HALF=103 > build/spi.log
"$work/Vtb_spi" +COUNT=1 +HALF=500 > build/spi_1mhz.log
cat build/spi*.log
