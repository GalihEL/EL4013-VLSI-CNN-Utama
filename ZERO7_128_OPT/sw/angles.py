"""Orientations balanced within each image. Same noise realization per source."""
import argparse
import csv
import json
import numpy as np
import torch
from pathlib import Path
from model import ROOT, Net, measure
from evaluate import pair, crop, validate_training


@torch.no_grad()
def run(data,root):
    torch.set_num_threads(3)
    dest=root/'docs/evidence'
    info,ids=validate_training(root)
    quality=json.loads((dest/'quality.json').read_text())
    inputs=quality['sources']
    if inputs!=ids['test'] or info['weights_sha256']!=quality['weights_sha256']:
        raise ValueError('Run evaluation for this model before angles')
    net=Net(1,root/'weights')
    rows=[]
    for i,src in enumerate(inputs):
        native=crop(data/'valid'/src)
        for noise in (0,5,15):
            angles=[0,25,45,65,90,115,135,155]
            pairs=[pair(data/'valid'/src,('orientation',1,noise,5,a),native) for a in angles]
            y=torch.tensor(np.stack([p[1] for p in pairs])[:,None],dtype=torch.float32)
            clean=torch.tensor(np.stack([p[0] for p in pairs])[:,None],dtype=torch.float32)
            level,d=measure(y,1)
            def db(z):
                return 10*torch.log10(255**2/(z-clean).square().mean((1,2,3)))
            base=db(y)
            enabled=db(net(y))
            off=db(net(y,orient=False))
            for j,angle in enumerate(angles):
                rows.append(dict(source=src,noise=noise,angle=angle,level=int(level[j]),direction=int(d[j]),
                                 input_db=float(base[j]),with_direction=float(enabled[j]),without_direction=float(off[j]),
                                 difference=float(enabled[j]-off[j])))
        if i%10==0:
            print(i+1,'/',len(inputs),flush=True)
    with (dest/'angles.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    summary={}
    for noise in (0,5,15):
        s=[r for r in rows if r['noise']==noise]
        summary[noise]=dict(n=len(s),**{k:float(np.mean([r[k] for r in s]))
                                    for k in ('input_db','with_direction','without_direction','difference')})
    print(summary)
    (dest/'angles.json').write_text(json.dumps(summary,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--data',type=Path,required=True)
    p.add_argument('--root',type=Path,default=ROOT)
    a=p.parse_args()
    run(a.data,a.root)
