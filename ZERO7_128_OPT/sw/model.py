"""128 x 128 grayscale, adaptive biases, one residual CNN pass per frame."""
from pathlib import Path
import math
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[1]
NAMES = ('mode0_denoise', 'mode1_deblur')
CHANNELS = (1,8,8,1)
# Thresholds in units of 3 times the old statistic. Compare sums, no divider.
BINS = ((5,11,17,24,34,48,62),(3,6,10,15,21,28,35))
LEGACY_BINS = (5,10,16,24,34,48,65)
DIRS = ((1,2),(1,-2),(2,1),(-2,1))
COUNT = 31*31


def read_bank(folder, mode, key):
    bits = 8 if key[0]=='w' else 32
    text = (Path(folder)/f'{NAMES[mode]}_{key}.mem').read_text()
    n = np.array([int(w,16) for w in text.split()], dtype=np.int64)
    if not np.all((0<=n)&(n<2**bits)):
        raise ValueError(f'Out of range {key} for mode {mode}')
    return (n ^ (1 << (bits-1))) - (1 << (bits-1))


def quant(x, scale, lo, hi, qat):
    a = x.clamp(lo/scale,hi/scale)
    if qat:
        rounded = torch.floor(a*scale+0.5)/scale
        return a+(rounded-a).detach()
    return a


def measure(y,mode,legacy=False):
    # Byte units, 961 sites. No true sigma or motion vector is an input.
    def at(dy,dx):
        return y[:,0,4+dy:125+dy:4,4+dx:125+dx:4]
    if legacy:
        hh = at(0,0)+at(1,1)-at(0,1)-at(1,0)
        stat = hh.abs().clamp_max(127).sum((1,2))
        limits = y.new_tensor(LEGACY_BINS)*COUNT
    else:
        # Mixed second differences: outer([1,-2,1],[1,-2,1]).
        corners = at(-1,-1)+at(-1,1)+at(1,-1)+at(1,1)
        edges = at(-1,0)+at(1,0)+at(0,-1)+at(0,1)
        hh = corners+4*at(0,0)-2*edges
        stat = hh.abs().clamp_max(381).sum((1,2))
        limits = y.new_tensor(BINS[mode])*(3*COUNT)
    level = (stat[:,None] >= limits[None,:]).long().sum(1)
    if mode==0:
        return level,torch.zeros_like(level)
    def lap(i,j):
        return 4*at(i,j)-at(i-1,j)-at(i+1,j)-at(i,j-1)-at(i,j+1)
    mid = lap(0,0)
    scores = torch.stack([(mid-lap(i,j)).abs().sum((1,2)) for i,j in DIRS],1)
    return level,scores.argmin(1)


def warp(x,d,inverse=False):
    # Canonical input = flip after optional transpose. Output uses reverse order.
    axes = (1,2) if inverse else (2,1)
    for bit in axes:
        other = x.flip(-1) if bit==1 else x.transpose(-2,-1)
        x = torch.where((d&bit).bool()[:,None,None,None],other,x)
    return x


class Net(nn.Module):
    def __init__(self, mode, folder=ROOT/'seed',legacy=False):
        super().__init__()
        self.mode = mode
        self.legacy = legacy
        self.w,self.b = nn.ParameterList(), nn.ParameterList()
        for i,(c,o) in enumerate(zip(CHANNELS,CHANNELS[1:]),1):
            w = read_bank(folder,mode,f'w{i}').reshape(o,c,3,3)/128
            b = read_bank(folder,mode,f'b{i}').reshape(-1,o)/16384
            if Path(folder).name=='seed' and len(b)==1:
                b = np.repeat(b,8,axis=0)
            if b.shape!=(8,o):
                raise ValueError(f'Expected eight bias rows in {folder}, mode {mode}, layer {i}')
            self.w.append(nn.Parameter(torch.tensor(w,dtype=torch.float32)))
            self.b.append(nn.Parameter(torch.tensor(b,dtype=torch.float32)))

    def forward(self,y,qat=True,orient=True,adaptive=True,condition=None):
        level,d = measure(y,self.mode,self.legacy) if condition is None else condition
        if not adaptive:
            level = torch.full_like(level,5 if self.mode==0 else 0)
        if self.mode and orient:
            y = warp(y,d)
        skip = h = (y-128)/128
        for i,(w,b) in enumerate(zip(self.w,self.b)):
            # Bias is in accumulator units. Round only once per layer.
            h = F.conv2d(h,quant(w,128,-128,127,qat),padding=1)
            h = h+quant(b,16384,-65536,65535,qat)[level,:,None,None]
            if i<2:
                h = quant(h,128,0,127,qat)
            else:
                h = quant(h+skip,128,-128,127,qat)
        z = h*128+128
        return warp(z,d,True) if self.mode and orient else z

    @torch.no_grad()
    def export(self,folder):
        folder = Path(folder)
        folder.mkdir(parents=True,exist_ok=True)
        for key,items,scale,bits in [('w',self.w,128,8),('b',self.b,16384,32)]:
            for i,p in enumerate(items,1):
                limit = 128 if bits==8 else 65536
                arr = torch.floor(p*scale+.5).clamp(-limit,limit-1).long().cpu().flatten()
                words = [f'{int(v) & (2**bits-1):0{bits//4}x}' for v in arr]
                (folder/f'{NAMES[self.mode]}_{key}{i}.mem').write_text('\n'.join(words)+'\n',encoding='ascii')


def kernel(length,deg,gauss=.2):
    """Uniform linear exposure on a 7x7 grid with bilinear deposition."""
    yy,xx = np.mgrid[-3:4,-3:4]
    a = math.radians(deg)
    k = np.zeros((7,7))
    for t in np.linspace(-(length-1)/2,(length-1)/2,51):
        k += (1-np.abs(xx-t*math.cos(a))).clip(0)*(1-np.abs(yy-t*math.sin(a))).clip(0)
    g = np.exp(-(xx**2+yy**2)/(2*1.1**2))
    return ((1-gauss)*k/k.sum()+gauss*g/g.sum()).astype('float32')


def psf_set(device):
    return torch.tensor(np.stack([kernel(l,a,g) for l in (3,4,5,6,7)
                        for a in range(0,180,10) for g in (0.,.35)]),device=device)


def degrade(x, mode, kernels, gen):
    n = len(x)
    def rnd(*shape):
        return torch.rand(*shape,device=x.device,generator=gen)
    if mode:
        k = kernels[(rnd(n)*len(kernels)).long()]
        # All patches have independently sampled PSFs.
        y = F.conv2d(F.pad(x.transpose(0,1),(3,3,3,3),mode='reflect'),
                     k[:,None],groups=n).transpose(0,1)
        sigma = torch.where(rnd(n)<.22,0.,rnd(n).square()*25)
    else:
        y = x
        # Allocate more samples to weak noise while retaining high-noise examples.
        sigma = torch.where(rnd(n)<.05,0.,rnd(n).pow(1.3)*50)
    e = torch.randn(x.shape,generator=gen,device=x.device)
    return (y+sigma[:,None,None,None]*e).round().clamp(0,255)
