"""Perform a narrow PLL sweep on the existing final routed checkpoint."""
import argparse,csv,json,shutil,subprocess,tempfile
from pathlib import Path
from build import ROOT,sha

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--vivado',default=r'C:\AMDDesignTools\2026.2\Vivado\bin\vivado.bat')
    p.add_argument('--run',default='final_m45_d6_phys')
    a=p.parse_args()
    data=ROOT/'fpga/reports'/a.run
    dcp=ROOT/'fpga/build'/a.run/'routed.dcp'
    with (data/'sweep.tsv').open() as f:
        points=[(20*int(r['M'])/int(r['D']),float(r['wns_ns']),float(r['whs_ns'])) for r in csv.DictReader(f,delimiter='\t')]
    lo=max(x for x,s,h in points if min(s,h)>=0)
    hi=min(x for x,s,h in points if x>lo)
    dest=data/'fine'
    dest.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='z7_fine_') as tmp:
        t=Path(tmp)
        shutil.copyfile(dcp,t/'routed.dcp')
        shutil.copyfile(ROOT/'fpga/refine.tcl',t/'refine.tcl')
        info=dict(dcp=sha(dcp),tcl=sha(t/'refine.tcl'),low_mhz=lo,high_mhz=hi,source_run=a.run)
        print(info,flush=True)
        with (dest/'console.log').open('w') as log:
            rc=subprocess.call([a.vivado,'-mode','batch','-nojournal','-source','refine.tcl','-tclargs',str(lo),str(hi)],
                               cwd=t,stdout=log,stderr=subprocess.STDOUT)
        for path in t.iterdir():
            if path.suffix in ('.tsv','.rpt','.bit'):shutil.copyfile(path,dest/path.name)
        info['exit_code']=rc
        (dest/'run.json').write_text(json.dumps(info,indent=2)+'\n')
        if rc:raise RuntimeError('Read '+str(dest/'console.log'))
        print((dest/'refine.tsv').read_text())

if __name__=='__main__':
    main()
