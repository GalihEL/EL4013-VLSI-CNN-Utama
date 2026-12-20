"""Fail closed on missing or stale simulation inputs. Only standard library here."""
import binascii
import hashlib
import json
from pathlib import Path
import re

CASES=24


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def words(path,count,width=2):
    entries=path.read_bytes().split()
    pattern=re.compile(rb'[0-9a-fA-F]{%d}' % width)
    if len(entries)!=count or not all(map(pattern.fullmatch,entries)):
        raise ValueError(f'Invalid memory file {path}, expected {count} words of {width} hex digits')
    return entries


def weights(root):
    expected={}
    for name in ('mode0_denoise','mode1_deblur'):
        for key,n in dict(w1=72,w2=576,w3=72,b1=64,b2=64,b3=8).items():
            p=root/'weights'/f'{name}_{key}.mem'
            words(p,n,2 if key[0]=='w' else 8)
            expected[p.name]=digest(p)
    if set(expected)!={p.name for p in (root/'weights').glob('*.mem')}:
        raise ValueError('Unexpected memory file in weights')
    training=json.loads((root/'docs/evidence/training.json').read_text())
    if expected!=training['weights_sha256']:
        raise ValueError('Weight bank does not match training.json')
    return expected


def validate(root):
    bank_hash=weights(root)
    folder=root/'vectors'
    cases=json.loads((folder/'cases.json').read_text())
    origin=json.loads((folder/'provenance.json').read_text())
    if bank_hash!=origin['weights_sha256'] or len(cases)!=CASES:
        raise ValueError('Regenerate vectors with the current weights')
    meta=words(folder/'meta.mem',CASES)
    crc=words(folder/'crc.mem',2*CASES,4)
    scores=words(folder/'stats.mem',5*CASES,6)
    expected_names={f'{stem}{i}.mem' for i in range(CASES) for stem in ('in','out')}
    expected_names.update(('crc.mem','meta.mem','stats.mem'))
    if expected_names!={p.name for p in folder.glob('*.mem')}:
        raise ValueError('Missing or unexpected test vector')
    covered=set()
    oriented=set()
    for i,case in enumerate(cases):
        mode,b,d=case['mode'],case['bin'],case['direction']
        covered.add((mode,b))
        if [int(w,16) for w in scores[5*i:5*i+5]]!=[case['statistic'],*(case['scores'] if mode else [0]*4)]:
            raise ValueError(f'Incorrect sample totals for case {i}')
        if mode:
            oriented.add(d)
        if case['case']!=i or int(meta[i],16)!=(mode<<5|b<<2|d):
            raise ValueError(f'Incorrect metadata for case {i}')
        for j,key in enumerate(('in','out')):
            path=folder/f'{key}{i}.mem'
            data=bytes.fromhex(b''.join(words(path,16384)).decode('ascii'))
            if hashlib.sha256(data).hexdigest()!=case[key+'put_sha256']:
                raise ValueError(f'Vector hash mismatch for {path}')
            if int(crc[2*i+j],16)!=binascii.crc_hqx(data,0xffff):
                raise ValueError(f'CRC mismatch for {path}')
    if covered!={(m,b) for m in (0,1) for b in range(8)} or oriented!=set(range(4)):
        raise ValueError('Missing bank or transform coverage')
    for f,h in origin['sources'].items():
        if digest(root/f)!=h:
            raise ValueError(f'Golden-model source changed: {f}. Regenerate vectors.')
    return [*(root/'weights'/k for k in bank_hash),*sorted(folder.glob('*.mem')),
            folder/'cases.json',folder/'provenance.json',root/'docs/evidence/training.json']


def start_run(root,tag):
    folder=root/'docs/evidence'
    folder.mkdir(exist_ok=True,parents=True)
    for ext in ('json','log'):
        (folder/f'{tag}.{ext}').unlink(missing_ok=True)
    return folder


def verify_report(root,tag):
    out=root/'docs/evidence'
    info=json.loads((out/(tag+'.json')).read_text())
    if info['log_sha256']!=digest(out/(tag+'.log')):
        raise ValueError(f'{tag} has a changed log')
    for path,h in info['files'].items():
        if digest(root/path)!=h:
            raise ValueError(f'{tag} no longer matches {path}')
    if info['mismatches']!=0 or info['pixels']!=info['frames']*16384:
        raise ValueError(f'{tag} has incomplete results')
    return info
