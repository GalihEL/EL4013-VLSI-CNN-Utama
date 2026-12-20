"""Fast RTL verification with Verilator. Python standard library only."""
from pathlib import Path
import argparse
import json
import os
import subprocess
import tempfile
import time
import shutil
import csv
import hashlib
from evidence import CASES,digest,start_run,validate,verify_report

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--spi',action='store_true',help='Verilator >=5, SystemVerilog timing test')
    p.add_argument('--spi-cpp',action='store_true',help='Portable C++ SPI test, no --timing')
    p.add_argument('--half',type=int,choices=[50,100,125,250,500],default=500)
    p.add_argument('--core-ps',type=int,default=10000,help='Half period of PLL bypass clock in ps')
    p.add_argument('--heldout',type=Path,help='Also replay 24 held-out photos prepared with heldout.py')
    p.add_argument('--count',type=int,choices=range(1,7),default=2,help='SPI only')
    a=p.parse_args()
    if a.heldout:
        if a.spi or a.spi_cpp:p.error('Heldout tests use the core')
        a.heldout=a.heldout.resolve()
    os.chdir(ROOT)
    rtl=sorted(Path('hw_rtl/rtl').glob('*v'))
    if a.spi_cpp:
        if a.core_ps!=10000: p.error('C++ SPI driver uses 50 MHz')
        a.spi=True
    tag=f'spi_{a.half}ns' if a.spi else 'core'
    if a.spi:tag+=f'_core{a.core_ps}ps'
    top='tb_spi' if a.spi else 'probe'
    if not a.spi:
        rtl.append(Path('hw_rtl/tb/probe.sv'))
    tb=Path('hw_rtl/tb')/('tb_spi.sv' if a.spi else 'check.cpp')
    flags=['--binary','--timing'] if a.spi else ['--cc','--exe','--build']
    if a.spi_cpp:
        top='zero7_128_top'
        tag='portable_'+tag
        tb=Path('hw_rtl/tb/check_spi.cpp')
        flags=['--cc','--exe','--build','-GSIM_BYPASS_PLL=1']
    out=start_run(ROOT,tag)
    if a.heldout:start_run(ROOT,'heldout')
    files=[*rtl,tb,Path('sw/verify.py'),Path('sw/evidence.py'),*validate(Path('.'))]
    hashes={f.as_posix():digest(f) for f in files}
    version=subprocess.check_output(['verilator','--version'],text=True).strip()
    count=a.count if a.spi else CASES
    start=time.time()
    with tempfile.TemporaryDirectory() as tmp:
        build=['verilator',*flags,'-j','2','-Wno-fatal','--top-module',top,
               '--Mdir',tmp,*[str(f) for f in rtl],str(tb.resolve())]
        print(version,'compiling',top,flush=True)
        proc=subprocess.run(build,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        if proc.returncode:
            print(proc.stdout[-5000:])
            raise RuntimeError('Verilator compilation failed')
        warnings=[s for s in proc.stdout.splitlines() if s.startswith('%Warning')]
        args=[str(Path(tmp)/('V'+top))]
        if a.spi_cpp:
            args.extend([str(count),str(a.half)])
        elif a.spi:
            args.extend(['+START=0',f'+COUNT={count}',f'+HALF={a.half}',f'+CORE_HALF_PS={a.core_ps}'])
        proc=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        print(proc.stdout,flush=True)
        lines=proc.stdout.splitlines()
        if proc.returncode or any(sum(s.startswith(f'PASS case={i} ') and 'exact=16384' in s for s in lines)!=1 for i in range(count)):
            raise RuntimeError('Simulation failed or incomplete')
        log=out/(tag+'.log')
        log.write_text(version+'\n'+proc.stdout,encoding='utf-8')
        report=dict(tool=version,top=top,frames=count,pixels=count*16384,mismatches=0,
                    build_warnings=warnings,log_sha256=digest(log),
                    elapsed_s=round(time.time()-start,2),files=hashes)
        (out/(tag+'.json')).write_text(json.dumps(report,indent=2)+'\n')
        verify_report(ROOT,tag)
        print('PASS',count*16384,'pixels',flush=True)
        if a.heldout:
            vector_dir=a.heldout/'vectors'
            selected=json.loads((vector_dir/'selected.json').read_text())
            if len(selected)!=24:raise ValueError('Expected 24 natural examples')
            with open('docs/evidence/full_pairs.csv') as fp:
                full={(r['case'],r['source']):r for r in csv.DictReader(fp) if r['method']=='proposed'}
            for i,r in enumerate(selected):
                ref=full[r['condition'],r['source']]
                for key,stem in [('input','in'),('output','out')]:
                    data=bytes.fromhex((vector_dir/f'{stem}{i}.mem').read_text())
                    if hashlib.sha256(data).hexdigest()!=r[key+'_sha256'] or r[key+'_sha256']!=ref[key+'_sha256']:
                        raise ValueError('Heldout image does not match FULL run')
            work=Path(tmp)/'heldout'
            work.mkdir()
            shutil.copytree('weights',work/'weights')
            (work/'vectors').symlink_to(vector_dir,target_is_directory=True)
            run=subprocess.run(args,cwd=work,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
            print(run.stdout,flush=True)
            if run.returncode or sum(line.startswith('PASS case=') for line in run.stdout.splitlines())!=24:
                raise RuntimeError('Heldout test failed')
            log=out/'heldout.log'
            log.write_text(version+'\n'+run.stdout)
            extra={str(f):digest(f) for f in [Path('sw/heldout.py'),Path('docs/evidence/full_pairs.csv')]}
            details={**report,'files':{**{k:v for k,v in hashes.items() if not k.startswith('vectors/')},**extra},
                     'log_sha256':digest(log),'selected':selected,'elapsed_s':round(time.time()-start,2)}
            (out/'heldout.json').write_text(json.dumps(details,indent=2)+'\n')
            verify_report(ROOT,'heldout')


if __name__=='__main__':
    main()
