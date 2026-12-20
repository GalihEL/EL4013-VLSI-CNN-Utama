"""Compact tables and illustrative 128x128 crops for the notebook."""
import json
import argparse
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import torch
from model import ROOT, Net
from evaluate import pair, CASES, metric, validate_training


@torch.no_grad()
def report(root,data):
    torch.set_num_threads(2)
    dst=root/'docs/evidence'
    results=json.loads((dst/'quality.json').read_text())
    if validate_training(root)[0]['weights_sha256']!=results['weights_sha256']:
        raise ValueError('Stale results, rerun evaluate.py')
    print('Kasus          Masuk   Seed  Pilot 1  Usulan  Gain dB  SSIM   Turun')
    for name,v in results['cases'].items():
        a=v['proposed']
        print(f"{name:14s} {a['input_db']:6.2f} {v['seed']['psnr']:6.2f}  {v['previous']['psnr']:6.2f}  {a['psnr']:6.2f}  {a['gain']:+6.2f}  {a['ssim']:.3f}  {a['worse']:2d}/{results['n']}")
    choose=[0,2,8]
    fig,axs=plt.subplots(3,4,figsize=(10,8.5))
    for k,title in enumerate(['Referensi','Input','Pilot 1','Usulan INT8']):
        axs[0,k].set_title(title,fontsize=13,pad=9)
    for j,i in enumerate(choose):
        case=CASES[i]
        mode=case[1]
        src=results['sources'][j%len(results['sources'])]
        x,y=pair(data/'valid'/src,case)
        t=torch.tensor(y[None,None],dtype=torch.float32)
        a=Net(mode,ROOT/'control',legacy=True)(t)[0,0].numpy().astype(np.uint8)
        b=Net(mode,root/'weights')(t)[0,0].numpy().astype(np.uint8)
        axs[j,0].set_ylabel(case[0]+'\n'+src)
        for k,z in enumerate([x,y,a,b]):
            ax=axs[j,k]
            ax.imshow(z,cmap='gray',vmin=0,vmax=255,interpolation='nearest')
            if k:
                ax.set_xlabel(f'{metric(x,z)[0]:.2f} dB')
            ax.set_xticks([])
            ax.set_yticks([])
    fig.tight_layout()
    fig.savefig(dst/'examples.png',dpi=130)
    plt.close(fig)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--data',type=Path,required=True)
    p.add_argument('--root',type=Path,default=ROOT)
    a=p.parse_args()
    report(a.root,a.data)
