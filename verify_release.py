from pathlib import Path
import sys,json,hashlib
r=Path(__file__).resolve().parent
a=r/'ZERO7_128_OPT'
t=r/'ZERO7_TEST'
sys.path[:0]=[str(a/'sw'),str(t/'fpga')]
from evidence import validate,verify_report
from physical_test import verify
from read_led import read_trace
validate(a)
for tag in ('core','heldout','spi_50ns_core3333ps','spi_125ns_core3333ps','spi_500ns_core3333ps','spi_50ns_core3226ps'):
    print(tag,verify_report(a,tag)['pixels'])
def check(p,h):
    if hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError(str(p))
for m in (100,125,150):
    folder,=list((t/'docs/evidence').glob('*_'+str(m)+'_*'))
    if m!=100:
        bit,metrics=verify(next((t/'fpga/reports').glob('speed_*')),m)
        check(bit,json.loads((folder/'program.json').read_text())['bit_sha256'])
    else:
        check(t/'fpga/reports/zero7_test_100MHz.bit',json.loads((t/'fpga/reports/run.json').read_text())['bit_sha256'])
    result=read_trace(folder,m)
    if result['status']!='PASS':raise ValueError(m)
    print('JTAG',m,result['samples'])
for n,h in json.loads((r/'ZERO7_PETA/docs/evidence/manifest.json').read_text())['source'].items():
    check(r/'ZERO7_PETA/vivado'/n,h)
for p in (t/'pico/spi_125MHz.bit',a/'fpga/reports/final_m45_d6_phys/fine/demo_125MHz.bit'):
    check(p,'c00d78d1dbc10784bc707d5a6a5ff31f1955d8d6772f2078fd500fae838caba3')
print('PASS')
