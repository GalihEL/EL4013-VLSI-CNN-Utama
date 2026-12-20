"""Does joint deblurring add value over simply denoising the same degraded pixels?"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import numpy as np
import torch
from evaluate import CASES, crop, pair, metric, interval, write_rows
from model import Net,ROOT
from reference import restore


@torch.inference_mode()
def main(valid):
    torch.set_num_threads(2)
    dest=ROOT/'docs/evidence'
    with (dest/'full_pairs.csv').open() as f:
        records={(r['case'],r['source']):r for r in csv.DictReader(f) if r['method']=='proposed'}
    sources=json.loads((dest/'quality.json').read_text())['sources']
    inputs=[crop(valid/n) for n in sources]
    models=[Net(i,ROOT/'weights').eval() for i in (0,1)]
    results={}
    rows=[]
    for condition in CASES:
        case,mode=condition[:2]
        group=[]
        for i in range(0,len(sources),6):
            files=sources[i:i+6]
            pairs=[pair(valid/n,condition,x) for n,x in zip(files,inputs[i:i+6])]
            batch=torch.tensor(np.stack([y for x,y in pairs])[:,None],dtype=torch.float32)
            predictions=[m(batch)[:,0].numpy().astype(np.uint8) for m in models]
            for j,(x,y) in enumerate(pairs):
                rec=records[case,files[j]]
                if any(hashlib.sha256(a.tobytes()).hexdigest()!=rec[key] for a,key in
                      [(y,'input_sha256'),(predictions[mode][j],'output_sha256')]):
                    raise ValueError(f'Input or FULL output changed at {files[j]} in {case}')
                if i==j==0:
                    other=restore(y,ROOT/'weights',1-mode)[0]
                    if not np.array_equal(other,predictions[1-mode][j]):
                        raise ValueError('Integer mismatch')
                p0,s0=metric(x,predictions[0][j])
                p1,s1=metric(x,predictions[1][j])
                group.append(dict(source=files[j],case=case,input_sha256=rec['input_sha256'],mode0=p0,
                                  mode1=p1,ssim0=s0,ssim1=s1,diff=p1-p0))
        rows.extend(group)
        diff=np.array([r['diff'] for r in group])
        results[case]=dict(n=len(group),mode1_minus_mode0_db=float(diff.mean()),paired_ci95=interval(diff),
                           mode1_better=int((diff>0).sum()),mode0_better=int((diff<0).sum()),
                           **{k:float(np.mean([r[k] for r in group])) for k in ('mode0','mode1','ssim0','ssim1')})
        print(case,round(diff.mean(),3),flush=True)
    write_rows(dest/'modes.csv',rows)
    (dest/'modes.json').write_text(json.dumps(results,indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('valid',type=Path)
    main(parser.parse_args().valid)
