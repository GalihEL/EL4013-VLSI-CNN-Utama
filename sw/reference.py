"""V3F integer reference, NumPy, no training or RTL required."""
import json
from functools import lru_cache
from pathlib import Path
import numpy as np
base=Path(__file__).resolve().parents[1]
bank=base/'weights'
@lru_cache(None)
def tensor(mode,kind,i):
    f=bank/(('mode0_denoise','mode1_deblur','mode2_detail')[mode]+f'_{kind}{i}.mem')
    return np.array([int(t,16) for t in f.read_text().split()],dtype='uint8' if kind=='w' else 'uint32').view('int8' if kind=='w' else 'int32').astype('int32')
def restore(raw,k):
    if raw.shape!=(128,128) or raw.dtype!=np.uint8 or k not in (1,5,7,9):raise ValueError('Need 128x128 grayscale uint8 and a valid profile')
    mode=int(k>1)
    choice=json.loads((base/'gold/policy.json').read_text())[str(mode)]
    rule=[choice['scales'][str(k)]] if 'scales' in choice else choice.get('alpha_quarters',[4])
    if (len(rule)!=1 and rule[0]!=0):raise ValueError('Unsupported policy')
    q=rule[0] if len(rule)==1 else (rule[2] if raw.sum()<=rule[1] else rule[3])
    if mode:
        co=json.loads((base/'gold/coeff.json').read_text())[str(k)]
        pad=np.pad(raw.astype('int32'),((0,0),(7,7)),mode='edge')
        taps=np.array(co[:0:-1]+co,dtype='int32')
        initial=((np.lib.stride_tricks.sliding_window_view(pad,15,axis=1)@taps+128)>>8).clip(0,255).astype('uint8')
    else:initial=raw
    a=initial.astype('int32')
    h=a[:,2:]+a[:,:-2]-2*a[:,1:-1]
    mixed=h[:-2]+h[2:]-2*h[1:-1]
    total=int(abs(mixed[3:124:4,3:124:4]).clip(max=381).sum())
    thresholds=([5,11,17,24,34,48,62],[3,6,10,15,21,28,35])[mode]
    level=sum(total>=t*2883 for t in thresholds)
    if mode:
        if np.abs(np.diff(a.sum(1))).max()<=choice['threshold']:mode=2
        else:level={5:0,7:1,9:2}[k]
    v=a[None]-128
    for i,o in enumerate([8,8,1],1):
        w=tensor(mode,'w',i).reshape(o,-1)
        bias=tensor(mode,'b',i).reshape(8,o)[level]
        grid=np.lib.stride_tricks.sliding_window_view(np.pad(v,((0,0),(1,1),(1,1))),(3,3),axis=(1,2))
        v=((w@grid.transpose(0,3,4,1,2).reshape(w.shape[1],-1)+bias[:,None]+64)>>7).reshape(o,128,128)
        v=v.clip(0,127) if i<3 else (v+a-128).clip(-128,127)
    if 'local' in choice:
        small,large,limit=choice['local']
        q=np.where(abs(v[0]+128-a)<=limit,small,large)
    result=((a*(4-q)+(v[0]+128)*q+2)>>2).astype('uint8')
    return result,initial,level,q
