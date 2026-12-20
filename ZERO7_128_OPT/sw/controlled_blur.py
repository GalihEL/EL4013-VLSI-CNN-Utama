"""Mode comparison varying noise only, balancing eight orientations within each source."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from scipy.ndimage import correlate

from evaluate import crop, interval, write_rows
from model import ROOT, Net, kernel
from reference import restore


@torch.no_grad()
def main(folder):
    torch.set_num_threads(2)
    dest=ROOT/'docs/evidence'
    info=json.loads((dest/'quality.json').read_text())
    sources=info['sources']
    nets=[Net(m,ROOT/'weights').eval() for m in (0,1)]
    orientations=(0,25,45,65,90,115,135,155)
    kernels=[kernel(5,a,.2) for a in orientations]
    rows=[]
    for i,name in enumerate(sources):
        x=crop(folder/name)
        if hashlib.sha256(x.tobytes()).hexdigest()!=info['clean_sha256'][name]:
            raise ValueError(name)
        blurred=np.stack([correlate(x.astype(float),k,mode='mirror') for k in kernels])
        noise=np.random.default_rng(128000+int(Path(name).stem)).normal(size=x.shape)
        for sigma in (0,5,15,25):
            y=(blurred+sigma*noise).round().clip(0,255).astype(np.uint8)
            batch=torch.tensor(y[:,None],dtype=torch.float32)
            def psnr(a):
                return 10*np.log10(255.**2/np.mean((a.astype(float)-x)**2,axis=(1,2)))
            def infer(m,**kwargs):
                z=nets[m](batch,**kwargs)[:,0].numpy().astype(np.uint8)
                if i==0 and not kwargs and not np.array_equal(restore(y[0],ROOT/'weights',m)[0],z[0]):
                    raise ValueError('Integer mismatch')
                return psnr(z)
            p0=psnr(y)
            denoise=infer(0)
            joint=infer(1)
            fixed=infer(1,orient=False)
            for j,a in enumerate(orientations):
                rows.append(dict(source=name,sigma=sigma,angle=a,input_db=p0[j],denoise=denoise[j],
                                 joint=joint[j],no_direction=fixed[j],delta=joint[j]-denoise[j],
                                 direction_effect=joint[j]-fixed[j]))
        if i%10==0:print(i,flush=True)
    write_rows(dest/'controlled_blur.csv',rows)
    out={}
    for sigma in (0,5,15,25):
        subset=[r for r in rows if r['sigma']==sigma]
        values={k:np.array([r[k] for r in subset]).reshape(len(sources),8).mean(axis=1)
                for k in ('input_db','denoise','joint','no_direction','delta','direction_effect')}
        out[sigma]=dict(n_sources=len(sources),angles=orientations,length=5,
                        **{k:float(v.mean()) for k,v in values.items()},
                        paired_ci95_delta=interval(values['delta']),
                        paired_ci95_direction=interval(values['direction_effect']))
    print(out)
    (dest/'controlled_blur.json').write_text(json.dumps(out,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('valid',type=Path)
    main(p.parse_args().valid)
