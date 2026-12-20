"""Reproducible PLL sweep for the FULL model. No programming of a device."""
import argparse,hashlib,json,os,re,shutil,subprocess,tempfile,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def build(args,point):
    m,d=map(int,point.split('/'))
    if not (40<=m<=50 and 5<=d<=25):
        raise ValueError('Use M=40..50, D=5..25')
    name=f'{args.variant}_m{m}_d{d}_{args.directive}'
    dest=ROOT/'fpga/reports'/name
    if dest.exists():
        dest=dest.with_name(name+'_'+str(time.time_ns()))
    dest.mkdir(parents=True,exist_ok=False)
    source=ROOT/('hw_rtl/rtl' if args.variant=='final' else args.variant+'/rtl')
    vivado=shutil.which(args.vivado) or args.vivado
    t=time.time()
    with tempfile.TemporaryDirectory(prefix='z7_route_') as tmp:
        wd=Path(tmp)
        shutil.copytree(source,wd/'rtl')
        shutil.copytree(ROOT/'weights',wd/'weights')
        shutil.copy(ROOT/'fpga/route.tcl',wd/'route.tcl')
        if args.sweep:shutil.copy(ROOT/'fpga/sweep.tcl',wd/'sweep.tcl')
        shutil.copy(ROOT/('fpga' if args.variant=='final' else args.variant)/'zero7_128.xdc',wd/'board.xdc')
        pll=wd/'rtl/zero7_clocking.v'
        s=pll.read_text()
        for key,x in [('CLKFBOUT_MULT',m),('CLKOUT0_DIVIDE',d)]:
            s,n=re.subn(r'(\.'+key+r'\()\d+\)',lambda z:z[1]+str(x)+')',s)
            assert n==1
        if s!=pll.read_text():pll.write_text(s)
        for f,h in json.loads((ROOT/'docs/evidence/training.json').read_text())['weights_sha256'].items():
            if sha(wd/'weights'/f)!=h:raise ValueError(f'Wrong model: {f}')
        info=dict(variant=args.variant,mult=m,divide=d,mhz=20*m/d,directive=args.directive,
                  inputs={p.relative_to(wd).as_posix():sha(p) for p in wd.rglob('*') if p.is_file()})
        (dest/'run.json').write_text(json.dumps(info,indent=2))
        print('Start',name,info['mhz'],wd,flush=True)
        with (dest/'console.log').open('w') as log:
            rc=subprocess.call([vivado,'-mode','batch','-nojournal','-source','route.tcl','-tclargs',args.directive,
                                'bit' if args.bit else 'reports','sweep' if args.sweep else 'single'],cwd=wd,stdout=log,stderr=subprocess.STDOUT)
        for p in wd.iterdir():
            if p.suffix in ('.rpt','.tsv','.bit'):shutil.copyfile(p,dest/p.name)
            if p.suffix=='.dcp':
                cache=ROOT/'fpga/build'/name
                cache.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(p,cache/p.name)
        info.update(exit_code=rc,elapsed_seconds=round(time.time()-t,1))
        (dest/'run.json').write_text(json.dumps(info,indent=2))
        if rc or not (dest/'metrics.tsv').is_file():raise RuntimeError(str(dest))
        print((dest/'metrics.tsv').read_text(),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('variant',choices=['final'])
    p.add_argument('points',nargs='+',help='PLL multiplier/output divider, e.g. 50/20 50/10')
    p.add_argument('--directive',choices=['normal','phys'],default='normal')
    p.add_argument('--bit',action='store_true')
    p.add_argument('--sweep',action='store_true')
    p.add_argument('--vivado',default=r'C:\AMDDesignTools\2026.2\Vivado\bin\vivado.bat' if os.name=='nt' else 'vivado')
    a=p.parse_args()
    for pt in a.points:build(a,pt)
