"""Train both modes using non-overlapping source IDs and byte inputs."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time

import numpy as np
from PIL import Image
import torch

from model import ROOT, Net, psf_set, degrade, measure, NAMES

PILOT = json.loads((ROOT/'sw/pilot_ids.json').read_text())
PROFILES = ('full','pilot','smoke')


def split_ids(profile):
    if profile=='smoke':
        return dict(train=[f'{i:04}.png' for i in range(1,9)],
                    valid=[f'{i:04}.png' for i in range(801,805)],
                    test=[f'{i:04}.png' for i in range(805,809)],regression=[])
    if profile=='pilot':
        return PILOT
    if profile!='full':
        raise ValueError(profile)
    # All sources used to develop either revision are kept out of the main test.
    return dict(train=[f'{i:04}.png' for i in range(1,801)],
                valid=sorted(PILOT['valid']+PILOT['regression']),
                test=PILOT['test'],regression=[])


def images(files, device):
    frames=[]
    for path in files:
        with Image.open(path) as src:
            img=src.convert('L')
            w,h=img.size
            if min(w,h)<512:
                raise ValueError(f'Image too small: {path}')
            side=min(w,h)
            x,y=(w-side)//2,(h-side)//2
            frames.append(np.array(img.crop((x,y,x+side,y+side)).resize((512,512),Image.Resampling.BICUBIC)))
            x,y=(w-512)//2,(h-512)//2
            frames.append(np.array(img.crop((x,y,x+512,y+512))))
    # Hash what the optimizer actually sees, including decoder/resizer output.
    array=np.stack(frames)
    return torch.as_tensor(array,device=device), hashlib.sha256(array).hexdigest()


def batch(pool,n,g):
    dev=pool.device
    r=torch.arange(128,device=dev)
    idx=torch.randint(len(pool),(n,1,1),device=dev,generator=g)
    a,b=torch.randint(385,(2,n,1,1),device=dev,generator=g)
    flip=torch.randint(2,(2,n,1,1),device=dev,generator=g)
    rr=torch.where(flip[0].bool(),r,127-r).transpose(1,2)
    cc=torch.where(flip[1].bool(),r,127-r)
    return pool[idx,a+rr,b+cc][:,None].float()


def save(obj,path):
    tmp=path.with_suffix('.partial')
    torch.save(obj,tmp)
    tmp.replace(path)


def loss_per_image(pred,x):
    err=pred-x
    dims=(1,2,3)
    mse=err.square().mean(dims)
    grad=err.diff(dim=-1).square().mean(dims)+err.diff(dim=-2).square().mean(dims)
    # A floor prevents nearly clean patches from dominating the gradient.
    return torch.log1p((mse+.04*grad)/16.0)


def fit(mode,train,valid,cfg,signature):
    dev=train.device
    model=Net(mode).to(dev)
    opt=torch.optim.Adam([{'params':model.w},{'params':model.b}],eps=1e-8)
    g=torch.Generator(device=dev).manual_seed(cfg.seed+mode)
    vg=torch.Generator(device=dev).manual_seed(720+mode)
    kernels=psf_set(dev)
    # Exactly four fixed patches per validation ID, covering both native and resized views.
    vx=torch.cat([valid[:,None,64:192,64:192],valid[:,None,256:384,256:384]]).float()
    vy=degrade(vx,mode,kernels,vg)
    ck=cfg.run/f'{NAMES[mode]}.pt'
    signature=dict(signature,mode=mode)
    start=0
    history=[]
    best=-float('inf')
    best_step=0
    best_state=None
    histogram=torch.zeros(8,dtype=torch.int64,device=dev)
    best_counts=None
    if ck.exists():
        obj=torch.load(ck,map_location='cpu',weights_only=True)
        if obj['signature']!=signature:
            raise ValueError('Changed code, input, device type or configuration. Choose a new --run directory.')
        model.load_state_dict(obj['model'])
        opt.load_state_dict(obj['opt'])
        g.set_state(obj['rng'])
        start,history,best,best_state=obj['step'],obj['history'],obj['best'],obj['best_state']
        histogram.copy_(obj['histogram'])
        best_counts,best_step=obj['best_counts'],obj['best_step']
        print('Resume',NAMES[mode],start,flush=True)
    t=time.time()
    for step in range(start+1,cfg.steps+1):
        frac=step/cfg.steps
        qat=frac>.55
        lr=0.00008+0.0016*(1+math.cos(math.pi*frac))/2
        opt.param_groups[0]['lr']=lr
        opt.param_groups[1]['lr']=lr*1.7
        x=batch(train,cfg.batch,g)
        y=degrade(x,mode,kernels,g)
        cond=measure(y,mode)
        histogram.scatter_add_(0,cond[0],torch.ones_like(cond[0]))
        pred=model(y,qat,condition=cond)
        loss=loss_per_image(pred,x).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
        opt.step()
        with torch.no_grad():
            for w in model.w:
                w.clamp_(-1,127/128)
        if step%cfg.every==0 or step==cfg.steps or step==1:
            with torch.no_grad():
                val=torch.cat([model(a) for a in vy.split(8)])
                mse=(val-vx).square().mean((1,2,3))
                psnr=(10*torch.log10(255**2/mse.clamp_min(1e-9))).mean().item()
                if not math.isfinite(psnr) or not torch.isfinite(loss):
                    raise ValueError('Numerical error')
                history.append(dict(step=step,qat=qat,val_int8_psnr=psnr,loss=loss.item()))
                if qat and psnr>best:
                    best=psnr
                    best_counts=histogram.cpu().tolist()
                    best_step=step
                    best_state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
                print(f'{NAMES[mode]} {step}/{cfg.steps} QAT={qat} val={psnr:.3f} dB {time.time()-t:.1f}s',flush=True)
                save(dict(signature=signature,model=model.state_dict(),opt=opt.state_dict(),rng=g.get_state(),
                          histogram=histogram,best_counts=best_counts,best_step=best_step,
                          step=step,history=history,best=best,best_state=best_state),ck)
    if cfg.profile!='smoke' and min(best_counts)==0:
        raise ValueError('At least one bias bank received no training. Increase steps or batch.')
    model.load_state_dict(best_state)
    model.export(cfg.out/'weights')
    return dict(signature=signature,history=history,best_val_psnr=best,best_step=best_step,
                bin_counts_at_export=best_counts,bin_counts_total=histogram.cpu().tolist())


def code_hash():
    h=hashlib.sha256()
    for p in [ROOT/'sw/train.py',ROOT/'sw/model.py',*sorted((ROOT/'seed').glob('*.mem'))]:
        h.update(p.name.encode())
        h.update(p.read_bytes().replace(b'\r\n',b'\n'))
    return h.hexdigest()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--data',required=True,type=Path)
    p.add_argument('--run',required=True,type=Path)
    p.add_argument('--out',type=Path,default=ROOT)
    p.add_argument('--profile',choices=PROFILES,default='full')
    p.add_argument('--steps',type=int,default=12000)
    p.add_argument('--batch',type=int,default=24)
    p.add_argument('--every',type=int,default=300)
    p.add_argument('--seed',type=int,default=4013)
    p.add_argument('--device',default='cuda' if torch.cuda.is_available() else 'cpu')
    args=p.parse_args()
    if min(args.steps,args.every,args.batch)<1:
        p.error('steps, batch, every must be positive')
    args.run.mkdir(exist_ok=True,parents=True)
    torch.set_num_threads(4)
    torch.manual_seed(args.seed)
    torch.backends.cudnn.allow_tf32=False
    torch.backends.cuda.matmul.allow_tf32=False
    split=split_ids(args.profile)
    names=sum(split.values(),[])
    if len(set(names))!=len(names):
        raise ValueError('Duplicate source IDs')
    ts=[args.data/'train'/n for n in split['train']]
    vs=[args.data/'valid'/n for n in split['valid']]
    print('Loading',len(ts),len(vs),args.device,flush=True)
    train,ht=images(ts,args.device)
    valid,hv=images(vs,args.device)
    signature=dict(paths=split,profile=args.profile,seed=args.seed,steps=args.steps,batch=args.batch,
                   every=args.every,device=train.device.type,version=2,
                   code_seed_sha256=code_hash(),train_sha256=ht,valid_sha256=hv)
    info=dict(torch=str(torch.__version__),device=args.device,profile=args.profile)
    dst=args.out/'docs/evidence'
    dst.mkdir(exist_ok=True,parents=True)
    for mode in (0,1):
        info[NAMES[mode]]=fit(mode,train,valid,args,signature)
    info['weights_sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in sorted((args.out/'weights').glob('*.mem'))}
    (dst/'training.json').write_text(json.dumps(info,indent=2)+'\n')


if __name__=='__main__':
    main()
