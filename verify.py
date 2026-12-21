"""Offline consistency checks for the final archive. No board access."""
from pathlib import Path
import binascii, hashlib, json, re
import numpy as np
from sw.reference import restore

root = Path(__file__).resolve().parent

def require(ok, message):
    if not ok:
        raise ValueError(message)

def mem(kind, index):
    return bytes.fromhex((root / 'vectors' / f'{kind}{index}.mem').read_text())

def crc(data):
    return binascii.crc_hqx(data, 65535).to_bytes(2, 'big')

for i, k in enumerate([1, 7, 5, 9] * 2):
    raw = np.frombuffer(mem('raw', i), np.uint8).reshape(128, 128)
    out, fir, _, _ = restore(raw, k)
    require(out.tobytes() == mem('out', i) and fir.tobytes() == mem('fir', i), f'Golden {i}')

sim = root / 'hw_rtl/sim'
log = ''.join((sim / name).read_text() for name in ('tb_spi.log', 'remaining.log'))
require(sorted(re.findall(r'PASS case=(\d+) .*exact=16384 .*status_crc=ok', log)) == list('01234567'), 'RTL logs')
require('spi_half_ns=500' in (sim/'spi_1mhz.log').read_text(), '1 MHz log')
for run, reps in [(1, 1), (2, 3)]:
    path = root / f'docs/evidence/run{run}'
    rows = json.loads((path / 'checks.json').read_text())
    require(sorted((r['vector'],r['trial']) for r in rows)==[(i,j) for i in range(8) for j in range(reps)], 'Coverage')
    for r in rows:
        i,j = r['vector'],r['trial']
        output = (path / f'out{i}_{j}').read_bytes()
        expected = bytes([164+int(i%4!=0)]) + crc(mem('raw',i)) + crc(output)
        require(len(output)==16384 and output==mem('out',i) and r['passed'] and r['status']==expected.hex(), f'{run}/{i}/{j}')
rpt=root/'fpga/reports'
require('All user specified timing constraints are met.' in (rpt/'timing.rpt').read_text(), 'Timing')
require(re.search(r'nets with routing errors\.+\s*:\s*0\s*:',(rpt/'route.rpt').read_text()), 'Routing')
require(hashlib.sha256((root/'fpga/v3f_spi_125.bit').read_bytes()).hexdigest()=='8ff9aa564701c0f2678c938d32f26d68f77a535b3ed5bcb102ec22b14bf33e13', 'Bitstream')
print('PASS | 8 integer vectors | RTL logs | 32 Pico frames | 524288 pixels | timing, route and bitstream')
