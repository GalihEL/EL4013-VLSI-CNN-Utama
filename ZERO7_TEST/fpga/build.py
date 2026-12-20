"""Build only the standalone SRAM diagnostic, never issue a JTAG command."""
import hashlib,json,subprocess,shutil,tempfile,time,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

tool=sys.argv[1] if len(sys.argv)>1 else r'C:\AMDDesignTools\2026.2\Vivado\bin\vivado.bat'
reports=ROOT/'fpga/reports'
if (reports/'run.json').exists():
    reports=reports/str(time.time_ns())
reports.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(prefix='z7_self_') as temp:
    w=Path(temp)
    for folder in ('weights','vectors','hw_rtl/rtl'):
        shutil.copytree(ROOT/folder,w/Path(folder).name)
    shutil.copyfile(ROOT/'fpga/test.xdc',w/'board.xdc')
    shutil.copyfile(ROOT/'fpga/test.tcl',w/'test.tcl')
    info=dict(target='xc7s25csga225-1',mhz=100,top='zero7_test',
              files={p.relative_to(w).as_posix():sha(p) for p in w.rglob('*') if p.is_file()})
    print('Build',w,reports,flush=True)
    (reports/'run.json').write_text(json.dumps(info,indent=2))
    with (reports/'console.log').open('w') as log:
        info['exit_code']=subprocess.call([tool,'-mode','batch','-nojournal','-source','test.tcl',
                                         '-tclargs','phys','bit'],cwd=w,stdout=log,stderr=subprocess.STDOUT)
    for p in w.iterdir():
        if p.suffix in ('.rpt','.tsv','.bit'):shutil.copyfile(p,reports/p.name)
    bit=reports/'zero7_test_100MHz.bit'
    if bit.exists():
        info['bit_sha256']=sha(bit)
    (reports/'run.json').write_text(json.dumps(info,indent=2))
    if info['exit_code'] or not bit.exists():raise RuntimeError('Check console.log and timing.rpt')
    print((reports/'metrics.tsv').read_text())
