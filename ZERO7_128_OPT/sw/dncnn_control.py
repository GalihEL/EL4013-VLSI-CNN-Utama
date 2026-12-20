"""Optional independent CPU port of MatConvNet DnCNN-S for a matched-input control.
Weights are obtained from the original authors, never embedded in the distribution.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import h5py
import numpy as np
import torch
import torch.nn.functional as F

from evaluate import CASES, metric, pair, write_rows
from model import ROOT

URL='https://raw.githubusercontent.com/cszn/DnCNN/e93b27812d3ff523a3a79d19e5e50d233d7a8d0a/model/specifics/sigma=25.mat'
SHA='5a5404c9e3ef14e353760e14b885439408a654618e14f13b2e97b99b9835020b'


def layers(path):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=SHA:
        raise ValueError('Wrong DnCNN-S model')
    params=[]
    with h5py.File(path) as mat:
        for ref in mat['net/layers'][:].flatten():
            layer=mat[ref]
            kind=''.join(map(chr,layer['type'][:].flatten()))
            if kind=='relu' and layer['leak'][0,0]==0:
                params.append(None)
            elif kind=='conv' and layer['pad'][0,0]==layer['stride'][0,0]==1:
                w,b=[torch.from_numpy(mat[t][:]).float() for t in layer['weights'][:].flatten()]
                # HDF5 presents H,W,I,O as O,I,W,H and elides a singleton final O.
                if w.ndim==3:
                    w=w.unsqueeze(0)
                params.append((w.transpose(2,3).contiguous(),b.flatten()))
            else:
                raise ValueError('Unsupported checkpoint layout')
    if sum(p[0].numel() for p in params if p)!=554112:
        raise ValueError('Unexpected model size')
    return params


@torch.inference_mode()
def run(folder,path):
    torch.set_num_threads(3)
    dst=ROOT/'docs/evidence'
    params=layers(path)
    case=next(c for c in CASES if c[0]=='denoise_25')
    with (dst/'pairs.csv').open() as f:
        tests=[r for r in csv.DictReader(f) if r['case']==case[0] and r['method']=='proposed']
    rows=[]
    for j in range(0,len(tests),4):
        sub=tests[j:j+4]
        pairs=[pair(folder/'valid'/row['source'],case) for row in sub]
        y=torch.from_numpy(np.stack([a for x,a in pairs])).float()[:,None]/255
        h=y
        for op in params:
            h=F.relu(h) if op is None else F.conv2d(h,*op,padding=1)
        out=((y-h)*255).round().clamp(0,255).byte().numpy()[:,0]
        for row,(clean,a),pred in zip(sub,pairs,out):
            if hashlib.sha256(a.tobytes()).hexdigest()!=row['input_sha256']:
                raise ValueError('Input mismatch')
            p,s=metric(clean,pred)
            rows.append(dict(source=row['source'],input_sha256=row['input_sha256'],dncnn_db=p,
                             dncnn_ssim=s,proposed_db=float(row['psnr']),proposed_ssim=float(row['ssim'])))
    if not rows:
        raise ValueError('No test images')
    write_rows(dst/'dncnn.csv',rows)
    info=dict(sigma=25,images=len(rows),url=URL,model_sha256=SHA,torch=str(torch.__version__),
              **{k:float(np.mean([r[k] for r in rows])) for k in ('dncnn_db','dncnn_ssim','proposed_db','proposed_ssim')})
    print(info)
    (dst/'dncnn.json').write_text(json.dumps(info,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('data',type=Path)
    p.add_argument('mat',type=Path)
    a=p.parse_args()
    run(a.data,a.mat)
