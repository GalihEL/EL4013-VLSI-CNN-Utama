"""Apply the exported INT8 model to one image with the NumPy reference."""
import argparse
from pathlib import Path
import numpy as np
from PIL import Image
from model import ROOT
from reference import restore


def process(image,result,mode,folder=ROOT/'weights'):
    with Image.open(image) as im:
        if im.size!=(128,128):
            raise ValueError('Supply a 128 x 128 image')
        y=np.asarray(im.convert('L'))
    out,b,d=restore(y,folder,mode)
    Image.fromarray(out).save(result,format='PNG')
    print('mode',mode,'noise index',b,'transform',d)
    return y,out


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('image',type=Path)
    p.add_argument('result',type=Path)
    p.add_argument('--mode',type=int,required=True,choices=(0,1))
    p.add_argument('--weights',type=Path,default=ROOT/'weights')
    a=p.parse_args()
    process(a.image,a.result,a.mode,a.weights)
