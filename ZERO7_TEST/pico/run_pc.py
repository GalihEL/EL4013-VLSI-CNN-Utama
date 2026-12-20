"""Run on Windows after manually loading spi_125MHz.bit and verifying pin labels."""
import argparse
import binascii
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent


def decode(text,src,mode,gold):
    status=None
    out=bytearray()
    for line in text.splitlines():
        if line.startswith('Z7STATUS '):
            if status is not None:
                raise ValueError('Duplicate status')
            _,status,a,b,c=line.split()
        elif line.startswith('Z7ROW '):
            _,row,hex_data=line.split()
            if int(row)*128!=len(out) or len(hex_data)!=256:
                raise ValueError('Missing, truncated or reordered row')
            out.extend(bytes.fromhex(hex_data))
    if len(out)!=16384 or status is None:
        raise ValueError('Incomplete Pico response')
    s=bytes.fromhex(status)
    if len(s)!=5 or s[0]!=(0xa4|mode):
        raise IOError('Mode/status mismatch')
    for label,data,d in [('input',src,s[1:3]),('output',out,s[3:5])]:
        if binascii.crc_hqx(data,0xffff)!=int.from_bytes(d,'big'):
            raise IOError(label+' CRC mismatch')
    if gold is not None and out!=gold:
        raise IOError('Mismatch against FULL vector: '+str(sum(x!=y for x,y in zip(out,gold))))
    return bytes(out),dict(mode=mode,requested_hz=1000000,write_us=int(a),wait_us=int(b),read_us=int(c),
                           input_sha256=hashlib.sha256(src).hexdigest(),output_sha256=hashlib.sha256(out).hexdigest(),
                           crc_ok=True,verified_pixels=16384 if gold is not None else 0)


def run(port,src,mode,gold):
    with tempfile.TemporaryDirectory(prefix='zero7_pico_') as tmp:
        path=Path(tmp)
        (path/'input.bin').write_bytes(bytes([mode])+src)
        cmd=[sys.executable,'-m','mpremote','connect',port,'mount',str(path),'run',str(HERE/'on_pico.py')]
        proc=subprocess.run(cmd,capture_output=True,text=True,errors='replace',timeout=90)
        if proc.returncode:
            raise RuntimeError((proc.stdout+proc.stderr)[-1500:])
        return decode(proc.stdout,src,mode,gold)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--port',required=True,help='Pico serial port, for example COM7')
    p.add_argument('--image',type=Path,help='Optional grayscale PNG/JPEG, 128x128')
    p.add_argument('--mode',type=int,choices=[0,1])
    args=p.parse_args()
    if bool(args.image)!=(args.mode is not None):
        p.error('--image and --mode must be used together')
    bit=hashlib.sha256((HERE/'spi_125MHz.bit').read_bytes()).hexdigest()
    if bit!='c00d78d1dbc10784bc707d5a6a5ff31f1955d8d6772f2078fd500fae838caba3':
        raise ValueError('Wrong local SPI bitstream')
    folder=ROOT/'docs/evidence'/('pico_'+str(time.time_ns()))
    folder.mkdir(parents=True)
    if args.image:
        from PIL import Image
        with Image.open(args.image) as img:
            if img.size!=(128,128):
                raise ValueError('Use a 128x128 image')
            inputs=[(img.convert('L').tobytes(),args.mode,None)]
    else:
        def read(name):
            x=bytes.fromhex((ROOT/'vectors'/name).read_text())
            if len(x)!=16384:
                raise ValueError('Bad vector')
            return x
        inputs=[(read(f'in{i}.mem'),i,read(f'out{i}.mem')) for i in (0,1)]
    for src,mode,gold in inputs:
        out,report=run(args.port,src,mode,gold)
        report['expected_bitstream_sha256']=bit
        report['port']=args.port
        print(json.dumps(report),flush=True)
        (folder/f'mode{mode}.json').write_text(json.dumps(report,indent=2)+'\n')
        (folder/f'mode{mode}.pgm').write_bytes(b'P5\n128 128\n255\n'+out)
        try:
            from PIL import Image
        except ImportError:
            continue
        Image.frombytes('L',(128,128),out).save(folder/f'mode{mode}.png')
    print('Output',folder)


if __name__=='__main__':
    main()
