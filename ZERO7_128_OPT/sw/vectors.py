"""Synthetic fixtures. No dataset or user image is distributed."""
import binascii
import hashlib
import json
import numpy as np
import torch
from scipy.ndimage import correlate
from model import ROOT, Net, kernel, BINS
from reference import restore, stats
from evidence import weights, digest, validate


def save_mem(p,a):
    p.write_text(''.join(f'{int(v):02x}\n' for v in a.ravel()),encoding='ascii')


def stimuli():
    y,x=np.mgrid[:128,:128]
    rng=np.random.default_rng(703)
    raw=(40+.65*x+.4*y+60*((x//8+y//13)%2)+30*np.sin(y/7)+rng.normal(0,18,x.shape)).clip(0,255)
    for i,(mode,angle,sigma) in enumerate([(0,25,24),(1,115,5),(0,0,50),(1,25,0),(1,65,0),(1,155,1)]):
        frame=correlate(raw,kernel(5,angle),mode='mirror') if mode else raw
        frame=(frame+rng.normal(0,sigma,raw.shape)).round().clip(0,255).astype(np.uint8)
        if i in (3,4):
            # A fixed textured target and its transpose exercise both permutations.
            detail=np.random.default_rng(2027).integers(0,256,(128,128)).astype(float)
            a=correlate(detail,kernel(5,25,0),mode='mirror').round().astype(np.uint8)
            frame=a if i==3 else a.T.copy()
        yield mode,frame,dict(kind='synthetic',sigma=sigma,angle=angle if mode else None)
    # At sample sites (4+4i,4+4j), each top-left corner contributes with
    # coefficient +1 to one stencil only. Test upper-bin inclusion exactly.
    for level in range(8):
        for mode in (0,1):
            frame=np.zeros((128,128),dtype=np.uint8)
            if level:
                frame[3:124:4,3:124:4]=3*BINS[mode][level-1]
            yield mode,frame,dict(kind='threshold',target=level)
    # Overflow sentinel: maximum absolute stencil response at every site.
    for mode in (0,1):
        yield mode,((x+y)%2*255).astype(np.uint8),dict(kind='checker',target=7)


@torch.no_grad()
def make(root=ROOT):
    torch.set_num_threads(2)
    bank_hash=weights(root)
    vec=root/'vectors'
    vec.mkdir(exist_ok=True,parents=True)
    outputs=[]
    checksums=[]
    statistics=[]
    for i,(mode,frame,details) in enumerate(stimuli()):
        out,b,d=restore(frame,root/'weights',mode)
        net=Net(mode,root/'weights').eval()
        pred=net(torch.tensor(frame[None,None],dtype=torch.float32)).numpy()[0,0]
        if not np.array_equal(pred,out) or details.get('target',b)!=b:
            raise ValueError(f'Case {i}: incorrect bin or {np.count_nonzero(pred!=out)} mismatches')
        save_mem(vec/f'in{i}.mem',frame)
        save_mem(vec/f'out{i}.mem',out)
        _,_,total,scores=stats(frame,mode)
        statistics.extend([total,*(scores if mode else [0]*4)])
        checksums.extend(binascii.crc_hqx(a.tobytes(),0xffff) for a in (frame,out))
        outputs.append(dict(case=i,mode=mode,**details,bin=b,direction=d,
                            statistic=total,scores=scores,input_sha256=hashlib.sha256(frame.tobytes()).hexdigest(),
                            output_sha256=hashlib.sha256(out.tobytes()).hexdigest()))
        print(i,mode,b,d,total,scores,flush=True)
    if len(outputs)!=24 or {r['direction'] for r in outputs if r['mode']==1}!={0,1,2,3}:
        raise RuntimeError('Incomplete vector suite')
    (vec/'crc.mem').write_text(''.join(f'{v:04x}\n' for v in checksums),encoding='ascii')
    (vec/'stats.mem').write_text(''.join(f'{v:06x}\n' for v in statistics),encoding='ascii')
    save_mem(vec/'meta.mem',np.array([r['mode']*32+r['bin']*4+r['direction'] for r in outputs]))
    (vec/'cases.json').write_text(json.dumps(outputs,indent=2)+'\n')
    inputs=['sw/model.py','sw/reference.py','sw/vectors.py']
    provenance=dict(weights_sha256=bank_hash,sources={f:digest(root/f) for f in inputs},
                    qat_integer_pixels=len(outputs)*16384,mismatches=0)
    (vec/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    validate(root)
    print('QAT / integer PASS',len(outputs)*16384,'pixels')


if __name__=='__main__':
    make()
