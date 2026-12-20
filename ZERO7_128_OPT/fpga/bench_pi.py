"""Optional physical SPI loop test. Run only after programming the matching ZERO7."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import time
from pi_demo import transfer, BLOCK

ROOT=Path(__file__).resolve().parents[1]


def benchmark(bus,ready,frames,rates,repeats,stream):
    results=[]
    for rate in rates:
        bus.max_speed_hz=rate
        bus.xfer2([0xF0])
        time.sleep(.001)
        start=time.perf_counter()
        times=[]
        for repeat in range(repeats):
            for i,(mode,src,gold) in enumerate(frames):
                record=dict(hz_requested=rate,repeat=repeat,case=i,mode=mode)
                try:
                    got,report=transfer(bus,ready,src,mode)
                    mismatch=sum(a!=b for a,b in zip(got,gold))
                    record.update(**report,output_sha256=hashlib.sha256(got).hexdigest(),mismatch=mismatch)
                    if mismatch or len(got)!=len(gold):
                        raise IOError('Golden mismatch')
                    times.append(report['total_ms'])
                except Exception as exc:
                    record['error']=str(exc)
                    raise
                finally:
                    print(json.dumps(record),file=stream,flush=True)
        elapsed=time.perf_counter()-start
        result=dict(hz_requested=rate,frames=len(times),median_transfer_ms=statistics.median(times),
                    p95_ms=sorted(times)[(95*len(times)-1)//100],
                    verified_fps_including_host_and_logging=len(times)/elapsed)
        results.append(result)
        print(json.dumps(result),file=stream,flush=True)
        print(result)
    return results


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--rates',nargs='+',type=int,default=[1000000],choices=[250000,500000,1000000,2000000,4000000,5000000,10000000])
    p.add_argument('--repeats',type=int,default=3)
    p.add_argument('--bitstream',required=True,type=Path,help='File used for programming, for provenance only')
    p.add_argument('--out',type=Path,default=ROOT/'docs/evidence'/f'board_{int(time.time())}.jsonl')
    a=p.parse_args()
    if a.repeats<1 or a.rates!=sorted(set(a.rates)):
        p.error('Use positive repeats and ascending rates')
    if int(Path('/sys/module/spidev/parameters/bufsiz').read_text())<BLOCK+1:
        raise RuntimeError('spidev buffer too small')
    vec=ROOT/'vectors'
    frames=[]
    for c in json.loads((vec/'cases.json').read_text()):
        data=[]
        for stem,key in [('in','input_sha256'),('out','output_sha256')]:
            raw=bytes.fromhex((vec/f"{stem}{c['case']}.mem").read_text())
            if len(raw)!=16384 or hashlib.sha256(raw).hexdigest()!=c[key]:
                raise ValueError('Wrong test data')
            data.append(raw)
        frames.append((c['mode'],*data))
    import spidev
    from gpiozero import DigitalInputDevice
    bus=spidev.SpiDev()
    bit_hash=hashlib.sha256(a.bitstream.read_bytes()).hexdigest()
    with a.out.open('x') as log, DigitalInputDevice(22,pull_up=None,active_state=True) as pin:
        print(json.dumps(dict(operator_supplied_bitstream_sha256=bit_hash)),file=log,flush=True)
        bus.open(0,0)
        try:
            bus.mode=0
            benchmark(bus,lambda:pin.is_active,frames,a.rates,a.repeats,log)
        finally:
            bus.close()


if __name__=='__main__':
    main()
