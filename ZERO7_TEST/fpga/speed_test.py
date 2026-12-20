"""Build 125 and 150 MHz ROM self-tests without modifying the 100 MHz release."""
from pathlib import Path
import json,hashlib,shutil,subprocess,sys,tempfile,time
root=Path(__file__).resolve().parents[1]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def save(path,obj):
    path.write_text(json.dumps(obj,indent=2)+'\n')
if __name__=='__main__':
    tool=sys.argv[1] if len(sys.argv)>1 else r'C:\AMDDesignTools\2026.2\Vivado\bin\vivado.bat'
    base=json.loads((root/'fpga/reports/run.json').read_text())
    dest=root/'fpga/reports'/('speed_'+str(time.time_ns()))
    dest.mkdir()
    w=Path(tempfile.mkdtemp(prefix='z7speed_'))
    print(dest,w,flush=True)
    for folder in ('weights','vectors','hw_rtl/rtl'):
        shutil.copytree(root/folder,w/Path(folder).name)
    shutil.copyfile(root/'fpga/test.xdc',w/'board.xdc')
    for f,h in base['files'].items():
        if f!='test.tcl' and sha(w/f)!=h: raise RuntimeError('Input changed: '+f)
    clock=w/'rtl/zero7_clocking.v'
    old=clock.read_bytes()
    new=old.replace(b'.CLKFBOUT_MULT(50)',b'.CLKFBOUT_MULT(45)').replace(b'.CLKOUT0_DIVIDE(10)',b'.CLKOUT0_DIVIDE(6)')
    assert new!=old and b'.CLKFBOUT_MULT(45)' in new and b'.CLKOUT0_DIVIDE(6)' in new
    clock.write_bytes(new)
    shutil.copyfile(root/'fpga/speed_test.tcl',w/'speed_test.tcl')
    info=dict(target=base['target'],top=base['top'],base_bit=base['bit_sha256'],files={f.relative_to(w).as_posix():sha(f) for f in w.rglob('*') if f.is_file()})
    save(dest/'run.json',info)
    with (dest/'console.log').open('w') as log:
        code=subprocess.call([tool,'-mode','batch','-nojournal','-source','speed_test.tcl'],cwd=w,stdout=log,stderr=subprocess.STDOUT)
    info['exit_code']=code
    for mhz in ('125','150'):
        if (w/mhz).exists():
            shutil.copytree(w/mhz,dest/mhz)
            info[mhz]={p.name:sha(p) for p in (dest/mhz).iterdir() if p.is_file()}
    if (w/'routed.dcp').exists():
        cache=root/'fpga/build'/dest.name
        cache.mkdir(parents=True)
        shutil.copyfile(w/'routed.dcp',cache/'routed.dcp')
        info['checkpoint_sha256']=sha(cache/'routed.dcp')
    save(dest/'run.json',info)
    if code:raise RuntimeError('See console.log and staging directory '+str(w))
    if w.parent==Path(tempfile.gettempdir()) and w.name.startswith('z7speed_'):
        shutil.rmtree(w)
    for report in dest.glob('*/metrics.tsv'): print(report.read_text())
