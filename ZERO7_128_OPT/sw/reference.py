"""Independent numpy integer reference. Expects uint8 [128,128] images."""
import numpy as np
from model import BINS, COUNT, DIRS, CHANNELS, read_bank


def stats(y,mode):
    a=y.astype(np.int32)
    p,q=np.mgrid[4:125:4,4:125:4]
    assert p.size==COUNT
    # Separable implementation of the mixed second difference, independently
    # of the expanded 3x3 stencil used by the training model.
    dx=a[:,2:]-2*a[:,1:-1]+a[:,:-2]
    hh=dx[p-1,q-1]-2*dx[p,q-1]+dx[p+1,q-1]
    total=int(np.minimum(abs(hh),381).sum())
    b=int(np.searchsorted(np.array(BINS[mode])*3*COUNT,total,side='right'))
    lap=4*a[1:-1,1:-1]-a[:-2,1:-1]-a[2:,1:-1]-a[1:-1,:-2]-a[1:-1,2:]
    c=lap[p-1,q-1]
    costs=[int(abs(c-lap[p-1+dy,q-1+dx]).sum()) for dy,dx in DIRS]
    return b,int(np.argmin(costs)),total,costs


def restore(y,folder,mode):
    assert y.dtype==np.uint8 and y.shape==(128,128)
    b,d,_,_=stats(y,mode)
    if not mode:
        d=0
    a=y.astype(np.int32)-128
    if d&2:
        a=a.T
    if d&1:
        a=a[:,::-1]
    x=a[None]
    for i,(c,o) in enumerate(zip(CHANNELS,CHANNELS[1:]),1):
        w=read_bank(folder,mode,f'w{i}').reshape(o,c*9).astype(np.int32)
        bias=read_bank(folder,mode,f'b{i}').reshape(8,o)[b].astype(np.int32)
        assert abs(bias.astype(np.int64)).max()+c*9*128**2+64 < 2**31
        windows=np.lib.stride_tricks.sliding_window_view(np.pad(x,((0,0),(1,1),(1,1))),(3,3),axis=(1,2))
        cols=windows.transpose(0,3,4,1,2).reshape(c*9,-1)
        acc=w@cols + bias[:,None]
        h=((acc+64)>>7).reshape(o,128,128)
        x=np.clip(h,0,127) if i<3 else np.clip(h+a,-128,127)
    z=(x[0]+128).astype(np.uint8)
    if d&1:
        z=z[:,::-1]
    if d&2:
        z=z.T
    return z,b,d
