from pathlib import Path
import sys,time,subprocess,json,binascii,statistics
from serial.tools.list_ports import comports
base=Path(__file__).resolve().parents[1]
import argparse
parser=argparse.ArgumentParser()
parser.add_argument('--port',required=True)
parser.add_argument('--repeats',type=int,choices=[1,2,3],default=1)
args=parser.parse_args()
port=args.port
if port not in [p.device for p in comports() if p.vid==0x2e8a and p.pid==5]:
    raise SystemExit('Expected a MicroPython Pico serial port')
hz,drv,reps=1000000,0,args.repeats
folder=base/'docs/evidence'/('pio_'+str(time.time_ns()));folder.mkdir()
print(folder,flush=True)
(folder/'config').write_text(f'{hz} {drv} {reps}')
def mem(k,i):return bytes.fromhex((base/f'vectors/{k}{i}.mem').read_text())
for i in range(8):(folder/f'in{i}').write_bytes(mem('raw',i))
with (folder/'console.txt').open('w') as log:
 r=subprocess.run([sys.executable,'-m','mpremote','connect',port,'resume','mount',str(folder),'run',str(base/'sw/pio_link.py')],stdout=log,stderr=subprocess.STDOUT,timeout=300)
lines=(folder/'console.txt').read_text().splitlines()
crc=lambda x:binascii.crc_hqx(x,65535).to_bytes(2,'big')
records=[]
for line in lines:
 if not line.startswith('CASE '):continue
 _,i,j,stage,st,us=line.split();i=int(i)
 a,b=mem('raw',i),mem('out',i)
 p=folder/f'out{i}_{j}';out=p.read_bytes() if p.exists() else b''
 expected=(bytes([164+int(i%4!=0)])+crc(a)+crc(b)).hex()
 ok=stage=='DONE' and st==expected and out==b
 records.append(dict(vector=i,trial=int(j),stage=stage,status=st,expected=expected,us=int(us),received=len(out),mismatch=sum(x!=y for x,y in zip(out,b)) if len(out)==16384 else None,passed=ok))
 print(i,j,stage,st,expected,us,len(out),ok)
(folder/'checks.json').write_text(json.dumps(records,indent=2))
print('PASS count',sum(t['passed'] for t in records),len(records))
if r.returncode:print(lines[-8:]);sys.exit(1)
if len(records)!=8*reps or not all(t['passed'] for t in records):raise SystemExit(1)
