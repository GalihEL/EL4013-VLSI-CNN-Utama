"""Run the actual self-test RTL with its two ROM pairs and two injected errors."""
import subprocess,tempfile,json,hashlib,os
from pathlib import Path
root=Path(__file__).resolve().parents[1]
os.chdir(root)
out=Path('docs/evidence')
out.mkdir(exist_ok=True,parents=True)
files=sorted(Path('hw_rtl/rtl').glob('*v'))+[Path('hw_rtl/tb/tb_test.sv')]
tracked=files+sorted(Path('weights').glob('*.mem'))+sorted(Path('vectors').glob('*.mem'))
info=dict(tool=subprocess.check_output(['verilator','--version'],text=True).strip(),
          inputs={p.as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in tracked})
with tempfile.TemporaryDirectory() as temp:
    r=subprocess.run(['verilator','--binary','--timing','-j','2','-Wno-fatal','--top-module','tb_test',
                    '--Mdir',temp,*map(str,files)],capture_output=True,text=True)
    if r.returncode:
        raise RuntimeError((r.stdout+r.stderr)[-3500:])
    info['warnings']=[l for l in r.stderr.splitlines() if 'Warning-' in l]
    for i,s in enumerate(['PASS full_cases=2 checked=32768','PASS expected_fault=1 checked=32768',
                          'PASS expected_fault=2 checked=1']):
        r=subprocess.run([str(Path(temp)/'Vtb_test'),f'+BAD={i}'],capture_output=True,text=True)
        print(r.stdout,r.stderr,flush=True)
        if r.returncode or s not in r.stdout:raise RuntimeError('Simulation failed')
        info[f'run_{i}']=r.stdout.splitlines()[0]
    (out/'selftest_sim.json').write_text(json.dumps(info,indent=2)+'\n')
