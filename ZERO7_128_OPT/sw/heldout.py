"""Build 24 reproducible real-image fixtures outside the package for RTL replay."""
from pathlib import Path
import argparse,csv,hashlib,json
import numpy as np
from evaluate import CASES,pair
from reference import restore,stats
from model import ROOT


def write(path,values,width=2):
    path.write_text(''.join(f'{int(v):0{width}x}\n' for v in values))


def main():
    p=argparse.ArgumentParser()
    p.add_argument('valid',type=Path,help='DIV2K valid folder with 0801.png etc.')
    p.add_argument('dest',type=Path,help='Empty or new temporary directory, not under this project')
    args=p.parse_args()
    if args.dest.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError('Store the temporary fixtures outside the package')
    folder=args.dest/'vectors'
    folder.mkdir(parents=True,exist_ok=False)
    with (ROOT/'docs/evidence/full_pairs.csv').open() as f:
        rows=[r for r in csv.DictReader(f) if r['method']=='proposed']
    chosen=[]
    for case in CASES:
        group=sorted([r for r in rows if r['case']==case[0]],key=lambda r:float(r['gain']))
        assert len(group)==76
        for pos in ([0,1,38] if not case[1] else [0,38]):
            chosen.append((case,group[pos],pos))
    assert len(chosen)==24
    meta,statistics,manifest=[],[],[]
    for i,(case,r,pos) in enumerate(chosen):
        mode=case[1]
        _,frame=pair(args.valid/r['source'],case)
        out,b,d=restore(frame,ROOT/'weights',mode)
        for image,key in [(frame,'input'),(out,'output')]:
            if hashlib.sha256(image.tobytes()).hexdigest()!=r[key+'_sha256']:
                raise ValueError(f'FULL reference mismatch for {case} {key}')
        _,_,total,scores=stats(frame,mode)
        write(folder/f'in{i}.mem',frame.ravel())
        write(folder/f'out{i}.mem',out.ravel())
        meta.append(mode*32+b*4+d)
        statistics.extend([total,*(scores if mode else [0]*4)])
        manifest.append(dict(case=i,condition=case[0],source=r['source'],rank=pos+1,
                         input_sha256=r['input_sha256'],output_sha256=r['output_sha256']))
    write(folder/'meta.mem',meta)
    write(folder/'stats.mem',statistics,6)
    (folder/'selected.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('Prepared',len(chosen),'held-out inputs')


if __name__=='__main__':
    main()
