"""Stage official DIV2K HR images outside the project directory."""
from pathlib import Path
import argparse
import time
import zipfile
import numpy as np
import requests
from PIL import Image
from tqdm.auto import tqdm

URL='https://data.vision.ee.ethz.ch/cvl/DIV2K/'


def download(path):
    part=path.with_suffix('.part')
    for attempt in range(5):
        if path.exists() and zipfile.is_zipfile(path):
            return
        try:
            start=part.stat().st_size if part.exists() else 0
            if start and zipfile.is_zipfile(part):
                part.replace(path)
                return
            header={'Range':f'bytes={start}-'} if start else {}
            with requests.get(URL+path.name,stream=True,headers=header,timeout=(30,180)) as r:
                if r.status_code==416:
                    part.unlink(missing_ok=True)
                    continue
                r.raise_for_status()
                if r.status_code==206:
                    if not r.headers.get('Content-Range','').startswith(f'bytes {start}-'):
                        raise ValueError('Unexpected response offset')
                else:
                    start=0
                total=int(r.headers.get('Content-Length','0'))+start
                with part.open('ab' if start else 'wb') as f, tqdm(total=total or None,initial=start,unit='B',unit_scale=True,desc=path.name) as bar:
                    for block in r.iter_content(1<<20):
                        f.write(block)
                        bar.update(len(block))
                if total>start and part.stat().st_size!=total:
                    raise IOError('Incomplete archive')
            if not zipfile.is_zipfile(part):
                part.unlink(missing_ok=True)
                raise IOError('Invalid DIV2K archive')
            part.replace(path)
            return
        except (requests.RequestException,ValueError,IOError) as exc:
            print('Retry',attempt+1,exc,flush=True)
            time.sleep(2**attempt)
    raise RuntimeError(f'Could not obtain {path.name}. Place the official archive in {path.parent} and retry.')


def prepare(data,smoke=False):
    data.mkdir(parents=True,exist_ok=True)
    for split,ids in [('train',range(1,801)),('valid',range(801,901))]:
        dest=data/split
        dest.mkdir(exist_ok=True)
        if smoke:
            if data.name!='synthetic_smoke':
                raise ValueError('Use a separate synthetic_smoke directory')
            for i in list(ids)[:8]:
                a=np.random.default_rng(i).normal(0,12,(512,512))
                y,x=np.mgrid[:512,:512]
                a+=115+45*np.sin((x+i)/9)+38*((y//23+x//31)%2)
                Image.fromarray(a.round().clip(0,255).astype('uint8')).save(dest/f'{i:04}.png')
            continue
        if data.name=='synthetic_smoke':
            raise ValueError('Use different directories for DIV2K and smoke')
        path=data/f'DIV2K_{split}_HR.zip'
        names={f'{i:04}.png' for i in ids}
        if all((dest/name).is_file() for name in names):
            continue
        download(path)
        with zipfile.ZipFile(path) as z:
            members={Path(n).name:n for n in z.namelist() if Path(n).name in names}
            if members.keys()!=names:
                raise ValueError('Wrong DIV2K file list')
            for name,member in tqdm(sorted(members.items()),desc='CRC + extraction'):
                # read() checks CRC. Only our allowlisted file names reach the destination.
                temp=(dest/name).with_suffix('.part')
                temp.write_bytes(z.read(member))
                temp.replace(dest/name)
        print('Ready',split,len(names),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--data',type=Path,required=True)
    p.add_argument('--smoke',action='store_true')
    a=p.parse_args()
    prepare(a.data,a.smoke)
