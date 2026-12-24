"""Run from the project root. Verify each physical output against frozen integer vectors."""
from pathlib import Path
import argparse,json,time
from spi_link import Link
root=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--mode',choices=['pio','dma'],default='dma')
    p.add_argument('--mhz',type=int,choices=[1,2],default=2)
    p.add_argument('--repeat',type=int,choices=range(1,6),default=1)
    args=p.parse_args()
    if args.mode=='pio' and args.mhz!=1:p.error('Use --mhz 1 for PIO')
    dest=root/'docs/evidence'/('spi_'+str(time.time_ns()));dest.mkdir()
    print(dest,flush=True)
    link=Link(); results=[]
    try:
        link.connect(args.mode)
        for j in range(args.repeat):
            for i in range(8):
                a,b=[bytes.fromhex((root/'vectors'/f'{n}{i}.mem').read_text()) for n in ('raw','out')]
                out,t,total,st=link.run(a,i%4,args.mhz)
                wrong=sum(x!=y for x,y in zip(out,b))
                (dest/f'out{i}_{j}').write_bytes(out)
                results.append(dict(vector=i,trial=j,mode=args.mode,mhz=args.mhz,pico_ms=t,host_ms=total,status=st,wrong=wrong))
                (dest/'timing.json').write_text(json.dumps(results,indent=2))
                print(i,j,t,round(total,2),st,wrong,flush=True)
                if wrong:raise ValueError('Pixel mismatch')
    finally:link.close()
if __name__=='__main__':main()
