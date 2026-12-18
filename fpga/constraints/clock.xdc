# Template constraint clock untuk sintesis awal (OUT-OF-CONTEXT / estimasi frekuensi)
# ZERO7 memiliki osilator 20 MHz (50 ns). Untuk target 50 MHz (20 ns) atau 100 MHz (10 ns),
# sesuaikan period di bawah dan sesuaikan dengan Clocking Wizard jika deploy ke board fisik.

create_clock -period 10.000 -name clk [get_ports clk]
