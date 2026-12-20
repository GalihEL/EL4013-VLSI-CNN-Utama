"""Paired tests on the frozen split. Retain measured AND applied conditions."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import correlate
from skimage.metrics import structural_similarity
import torch
from model import ROOT, Net, kernel, measure, NAMES
from reference import restore
from train import split_ids

CASES=[('denoise_5',0,5,0,0),('denoise_15',0,15,0,0),('denoise_25',0,25,0,0),
       ('denoise_50',0,50,0,0),('blur_0deg',1,0,5,0),('blur_45deg',1,0,5,45),
       ('blur_25deg',1,0,5,25),('mixed_5',1,5,5,25),('mixed_15',1,15,5,115),
       ('mixed_25',1,25,7,45)]


def crop(path):
    with Image.open(path) as im:
        w,h=im.size
        if min(w,h)<128:
            raise ValueError(f'Source too small {path}')
        a,b=(w-128)//2,(h-128)//2
        return np.array(im.crop((a,b,a+128,b+128)).convert('L'))


def pair(path,case,clean=None):
    _,mode,sigma,length,angle=case
    if clean is None:
        clean=crop(path)
    x=clean.astype(float)
    if mode:
        x=correlate(x,kernel(length,angle,.2),mode='mirror')
    noisy=(x+np.random.default_rng(128000+int(path.stem)).normal(0,sigma,x.shape)).round().clip(0,255)
    return clean,noisy.astype(np.uint8)


def metric(x,z):
    mse=np.mean((x.astype(float)-z)**2)
    if not mse:
        raise ValueError('Unexpected zero test MSE')
    return float(10*np.log10(255**2/mse)),float(structural_similarity(x,z,data_range=255))


def interval(x):
    # Bootstrap the independent unit, one paired observation per source.
    x=np.asarray(x)
    return np.percentile(np.random.default_rng(4013).choice(x,(5000,len(x))).mean(axis=1),[2.5,97.5]).tolist()


def write_rows(path,rows):
    with path.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def validate_training(root):
    info=json.loads((root/'docs/evidence/training.json').read_text())
    ids=split_ids(info['profile'])
    for name in NAMES:
        if info[name]['signature']['paths']!=ids:
            raise ValueError('Split does not match training')
    weights={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (root/'weights').glob('*.mem')}
    if weights!=info['weights_sha256'] or len(weights)!=12:
        raise ValueError('Expected all weights from this training run')
    return info,ids


@torch.no_grad()
def evaluate(data,root,regression=False):
    torch.set_num_threads(3)
    dest=root/'docs/evidence'
    info,ids=validate_training(root)
    paths=[data/'valid'/name for name in ids['regression' if regression else 'test']]
    if not paths:
        raise ValueError('No images in this split')
    xs=[crop(p) for p in paths]
    results={'profile':info['profile'],'split':'regression' if regression else 'test',
             'sources':[p.name for p in paths],'n':len(paths),'cases':{},
             'weights_sha256':info['weights_sha256'],'integer_pixels':0,
             'clean_sha256':{p.name:hashlib.sha256(x.tobytes()).hexdigest() for p,x in zip(paths,xs)}}
    models=[Net(m,root/'weights').eval() for m in (0,1)]
    previous=[Net(m,ROOT/'control',legacy=True).eval() for m in (0,1)]
    seed=[Net(m,ROOT/'seed').eval() for m in (0,1)]
    rows=[]
    for case in CASES:
        name,mode=case[:2]
        pairs=[pair(p,case,x) for p,x in zip(paths,xs)]
        ys=torch.tensor(np.stack([y for x,y in pairs])[:,None],dtype=torch.float32)
        def infer(net,**kwargs):
            z=torch.cat([net(t,**kwargs) for t in ys.split(8)]).numpy()[:,0]
            if not ((z==z.round()).all() and (z>=0).all() and (z<=255).all()):
                raise ValueError('Invalid byte output')
            return z.astype(np.uint8)
        new=models[mode]
        preds=dict(seed=infer(seed[mode],orient=False),previous=infer(previous[mode]),
                   fixed_bias=infer(new,adaptive=False),proposed=infer(new))
        if mode:
            preds['no_direction']=infer(new,orient=False)
        b,d=measure(ys,mode)
        old_b,old_d=measure(ys,mode,legacy=True)
        start=len(rows)
        for i,(x,y) in enumerate(pairs):
            golden,index,direction=restore(y,root/'weights',mode)
            if (index,direction)!=(int(b[i]),int(d[i])) or not np.array_equal(golden,preds['proposed'][i]):
                raise ValueError(f'Integer mismatch {name}, {paths[i].name}')
            results['integer_pixels']+=golden.size
            p0,s0=metric(x,y)
            low=correlate(y.astype(float),np.outer([1,2,1],[1,2,1])/16,mode='mirror')
            classic=(2.*y-low if mode else low).round().clip(0,255).astype(np.uint8)
            for label,z in [(k,arr[i]) for k,arr in preds.items()]+[('classical',classic)]:
                p,s=metric(x,z)
                measured_bin=int(old_b[i]) if label=='previous' else index
                measured_dir=int(old_d[i]) if label=='previous' else direction
                applied_bin=(0 if mode else 5) if label=='fixed_bias' else measured_bin
                applied_dir=0 if label in ('no_direction','seed') else measured_dir
                if label in ('seed','classical'):
                    applied_bin=measured_bin=measured_dir=None
                if label=='classical':
                    applied_dir=None
                rows.append(dict(case=name,source=paths[i].name,method=label,mode=mode,sigma=case[2],
                                 length=case[3],angle=case[4] if mode else None,measured_bin=measured_bin,
                                 applied_bin=applied_bin,measured_dir=measured_dir,applied_dir=applied_dir,
                                 input_db=p0,psnr=p,gain=p-p0,ssim_in=s0,ssim=s,
                                 input_sha256=hashlib.sha256(y.tobytes()).hexdigest(),
                                 output_sha256=hashlib.sha256(z.tobytes()).hexdigest()))
        by_method={}
        for row in rows[start:]:
            by_method.setdefault(row['method'],[]).append(row)
        summary={}
        for label,sub in by_method.items():
            means={k:float(np.mean([r[k] for r in sub])) for k in ('input_db','psnr','gain','ssim_in','ssim')}
            summary[label]=dict(worse=sum(r['gain']<0 for r in sub),**means)
        diff=[a['psnr']-b['psnr'] for a,b in zip(by_method['proposed'],by_method['previous'])]
        summary['proposed'].update(delta_previous=float(np.mean(diff)),ci95_delta_previous=interval(diff))
        results['cases'][name]=summary
        print(name,'input / seed / pilot1 / new',
              *(round(summary[l][k],3) for l,k in [('seed','input_db'),('seed','psnr'),
                      ('previous','psnr'),('proposed','psnr')]),flush=True)
    prefix='regression_' if regression else ''
    write_rows(dest/(prefix+'pairs.csv'),rows)
    (dest/(prefix+'quality.json')).write_text(json.dumps(results,indent=2,allow_nan=False)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--data',required=True,type=Path)
    p.add_argument('--root',default=ROOT,type=Path)
    p.add_argument('--regression',action='store_true')
    a=p.parse_args()
    evaluate(a.data,a.root,a.regression)
