"""ZERO7 host for 128x128 input. Process one frame, no PS-side restoration."""
import argparse
import binascii
import json
from pathlib import Path
import time
from PIL import Image

N=128*128
BLOCK=2048


def transfer(spi,ready,pixels,mode,timeout=5):
    if len(pixels)!=N or mode not in (0,1):
        raise ValueError('Expected 16384 bytes and mode 0 or 1')
    def send(op,data):
        ans=spi.xfer2([op,*data])
        if len(ans)!=len(data)+1:
            raise IOError('Short SPI transfer')
        return bytes(ans[1:])
    t0=time.perf_counter()
    for i in range(0,N,BLOCK):
        send(0xA0|mode if i==0 else 0xB0,pixels[i:i+BLOCK])
    t1=time.perf_counter()
    while not ready():
        if time.perf_counter()-t1>timeout:
            raise TimeoutError('GPIO22 not ready. Check bitstream, SPI0 and right LED.')
        time.sleep(.0001)
    t2=time.perf_counter()
    out=b''.join(send(0xC0,bytes(BLOCK)) for _ in range(N//BLOCK))
    status=send(0xD0,bytes(5))
    if status[0]!=(0xA4|mode):
        raise IOError(f'Frame incomplete, wrong mode or incompatible RTL (status 0x{status[0]:02x})')
    for label,data,checksum in [('input',pixels,status[1:3]),('output',out,status[3:5])]:
        if binascii.crc_hqx(data,0xffff)!=int.from_bytes(checksum,'big'):
            raise IOError(f'{label} CRC mismatch')
    if ready():
        raise RuntimeError('Unexpected GPIO22 high after frame')
    t3=time.perf_counter()
    return out,dict(write_ms=(t1-t0)*1000,wait_ms=(t2-t1)*1000,read_ms=(t3-t2)*1000,
                    total_ms=(t3-t0)*1000,host_fps=1/(t3-t0),status_crc_ok=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('image',type=Path)
    p.add_argument('result',type=Path)
    p.add_argument('--mode',required=True,type=int,choices=(0,1))
    p.add_argument('--hz',type=int,default=1_000_000,choices=(250_000,500_000,1_000_000,2_000_000,4_000_000,5_000_000,10_000_000))
    p.add_argument('--check',type=Path,help='Compare bytes with an out*.mem test vector')
    args=p.parse_args()
    if args.hz>4_000_000 and not args.check:
        p.error('For experimental high-rate transfers provide --check with a matching reference.')
    if args.image.suffix=='.mem':
        raw=bytes(int(t,16) for t in args.image.read_text().split())
    else:
        with Image.open(args.image) as img:
            if img.size!=(128,128):
                raise ValueError('Input image must be 128 x 128')
            raw=img.convert('L').tobytes()
    if int(Path('/sys/module/spidev/parameters/bufsiz').read_text())<BLOCK+1:
        raise RuntimeError('spidev buffer smaller than 2049 bytes')
    import spidev
    from gpiozero import DigitalInputDevice
    bus=spidev.SpiDev()
    with DigitalInputDevice(22,pull_up=None,active_state=True) as pin:
        bus.open(0,0)
        try:
            bus.mode=0
            bus.max_speed_hz=args.hz
            bus.xfer2([0xF0])
            time.sleep(.001)
            result,report=transfer(bus,lambda:pin.is_active,raw,args.mode)
        finally:
            bus.close()
    if args.check:
        golden=bytes(int(s,16) for s in args.check.read_text().split())
        if len(golden)!=N:
            raise ValueError('Reference must contain exactly 16384 bytes')
        report['mismatch_pixels']=sum(a!=b for a,b in zip(golden,result))
    report.update(mode=args.mode,requested_hz=args.hz)
    print(json.dumps(report,indent=2))
    if report.get('mismatch_pixels'):
        raise SystemExit('Byte mismatch')
    Image.frombytes('L',(128,128),result).save(args.result,format='PNG')


if __name__=='__main__':
    main()
