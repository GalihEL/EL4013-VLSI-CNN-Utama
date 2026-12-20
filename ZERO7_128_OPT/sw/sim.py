"""Run Icarus from the project root. No vendor tools required."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from evidence import CASES,start_run,validate,verify_report

root=Path(__file__).resolve().parents[1]


def executable(tool):
    found=shutil.which(tool)
    if found:
        return found
    for p in root.parents:
        candidate=p/'iverilog/bin'/(tool+'.exe')
        if candidate.is_file():
            return str(candidate)
    raise FileNotFoundError(f'{tool} missing. Install Icarus Verilog or add its bin directory to PATH.')


def run():
    p=argparse.ArgumentParser()
    p.add_argument('--start',type=int,default=0)
    p.add_argument('--count',type=int,default=2)
    p.add_argument('--spi',action='store_true')
    p.add_argument('--half',type=int,choices=(125,250,500),default=500,help='SCLK half period in ns')
    a=p.parse_args()
    if a.start<0 or a.count<1 or a.start+a.count>CASES:
        p.error(f'Choose cases within 0..{CASES-1}')
    os.chdir(root)
    rtl=sorted(f for f in Path('hw_rtl/rtl').iterdir() if f.suffix in ('.v','.sv'))
    top='tb_spi' if a.spi else 'tb_restore'
    files=rtl+[Path('hw_rtl/tb')/(top+'.sv')]
    tag=f'{top}_{a.start}_{a.count}'+(f'_{a.half}ns' if a.spi else '')
    dst=start_run(root,tag)
    tracked=files+[Path('sw/sim.py'),Path('sw/evidence.py')]+validate(Path('.'))
    hashes={f.as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in tracked}
    log=dst/(tag+'.log')
    begin=time.time()
    with tempfile.TemporaryDirectory() as tmp, log.open('w',encoding='utf8') as stream:
        def report(line):
            print(line,flush=True)
            print(line,file=stream,flush=True)
        target=str(Path(tmp)/'test.vvp')
        subprocess.run([executable('iverilog'),'-g2012','-s',top,'-o',target,*map(str,files)],check=True)
        cmd=[executable('vvp'),target,f'+START={a.start}',f'+COUNT={a.count}',f'+HALF={a.half}']
        report('Icarus / '+tag)
        success=0
        with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True) as proc:
            for line in proc.stdout:
                report(line.rstrip())
                success+=int(line.startswith('PASS case='))
            if proc.wait()!=0 or success!=a.count:
                raise SystemExit('Simulation failed or incomplete')
        report(f'ALL PASS frames={success} compared={success*16384}')
    (dst/(tag+'.json')).write_text(json.dumps(dict(log_sha256=hashlib.sha256(log.read_bytes()).hexdigest(),
        elapsed_s=round(time.time()-begin,2),files=hashes,top=top,frames=success,
        pixels=success*16384,mismatches=0),indent=2)+'\n')
    verify_report(root,tag)


if __name__=='__main__':
    run()
