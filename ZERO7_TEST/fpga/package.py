"""Package only verified diagnostic sources and reports. Exclude real captures and personal files."""
from pathlib import Path
import hashlib,json,zipfile
root=Path(__file__).resolve().parents[1]
reports=root/'fpga/reports'
evidence=root/'docs/evidence'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def verify():
    run=json.loads((reports/'run.json').read_text())
    sim=json.loads((evidence/'selftest_sim.json').read_text())
    if run['target']!='xc7s25csga225-1' or run['exit_code'] or run['bit_sha256']!=sha(reports/'zero7_test_100MHz.bit'):
        raise ValueError('Wrong build')
    for k,h in run['files'].items():
        if k.startswith('rtl/'):p=root/'hw_rtl'/k
        elif k=='board.xdc':p=root/'fpga/test.xdc'
        elif k=='test.tcl':p=root/'fpga/test.tcl'
        else:p=root/k
        if sha(p)!=h:raise ValueError(str(p))
    for k,h in sim['inputs'].items():
        if sha(root/k)!=h:raise ValueError(k)
    if 'PASS full_cases=2 checked=32768' not in sim['run_0'] or not all('PASS expected_fault=' in sim['run_'+str(i)] for i in [1,2]):
        raise ValueError('Missing functional evidence')
    if 'All user specified timing constraints are met.' not in (reports/'timing.rpt').read_text():
        raise ValueError('Timing failed')
    if sha(root/'pico/spi_125MHz.bit')!='c00d78d1dbc10784bc707d5a6a5ff31f1955d8d6772f2078fd500fae838caba3':
        raise ValueError('Wrong SPI image')
    if any(sha(root/'weights'/k)!=v for k,v in json.loads((evidence/'training.json').read_text())['weights_sha256'].items()):
        raise ValueError('Not FULL')
    return True
if __name__=='__main__':
    verify()
    files=[root/p for p in ('README.md','JTAG.ps1','Pico.ps1','fpga/test.tcl','fpga/test.xdc','fpga/jtag.tcl','fpga/build.py','fpga/simulate.py','fpga/package.py','pico/on_pico.py','pico/run_pc.py','pico/test_bridge.py','pico/spi_125MHz.bit','pico/spi_125MHz_timing.rpt')]
    files.extend(evidence/name for name in ('training.json','selftest_sim.json','pico_mock.json'))
    for group in ('hw_rtl/rtl/*v','hw_rtl/tb/*sv','vectors/*.mem','weights/*.mem','fpga/reports/*.*'):
        files.extend(root.glob(group))
    manifest={p.relative_to(root).as_posix():sha(p) for p in files}
    dest=root.parent/'dist/ZERO7_TEST.zip'
    dest.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        for k in sorted(manifest):archive.write(root/k,'ZERO7_TEST/'+k)
        archive.writestr('ZERO7_TEST/manifest.json',json.dumps(manifest,indent=2))
    with zipfile.ZipFile(dest) as archive:
        if archive.testzip() is not None:raise ValueError('Bad ZIP')
        for k,h in manifest.items():
            if hashlib.sha256(archive.read('ZERO7_TEST/'+k)).hexdigest()!=h:raise ValueError(k)
    print(dest,len(manifest),sha(dest))
