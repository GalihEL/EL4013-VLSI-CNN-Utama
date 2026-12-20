"""Validation of the independent SAMPLE decoder. These are not board results."""
import json,tempfile
from pathlib import Path
from read_led import read_trace
from speed_test import root,save

def check(folder,mhz,mode):
    f=folder/'samples.tsv'
    n=600
    with f.open('w') as out:
        print('start_us\tend_us\tbsr_hex',file=out)
        for i in range(n):
            count=int((i*.020)*mhz*1e6)
            left=(count>>25)&1
            right=0
            if mode=='stuck':left=1
            if mode=='fail':left,right=0,(count>>23)&1

            if mode=='glitch' and i==244:right=1
            if mode=='wrong_rate':left=(count>>26)&1
            bits=(left<<36)|(right<<33)|((mode=='disabled')<<35)
            print(f'{i*20000}\t{i*20000+1500}\t{bits:0127x}',file=out)
    checks='CHECK BIT00_CRC_ERROR 0\nCHECK BIT04_END_OF_STARTUP_(EOS)_STATUS 1\nCHECK BIT14_DONE_PIN 1\n'
    log=checks+'SAMPLE_ID 037c4093\nSAMPLE_ID 037c4093\nSAMPLE_COUNT 600\n'
    if mode=='crc':log=log.replace('CRC_ERROR 0','CRC_ERROR 1')
    if mode=='missing_id':log=log.replace('037c4093','00000000')
    if mode=='truncated':log=log.replace('COUNT 600','COUNT 653')
    (folder/'vivado.log').write_text(log)
    result=read_trace(folder,mhz)['status']
    expected={'pass':'PASS','fail':'FAIL'}.get(mode,'INCONCLUSIVE')
    if result!=expected:raise AssertionError((mhz,mode,result))
    return result

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        tests={m:{case:check(Path(tmp),m,case) for case in
            ('pass','fail','disabled','stuck','glitch','wrong_rate','crc','missing_id','truncated')} for m in (100,125,150)}
    save(root/'docs/evidence/synthetic_led_decoder_tests.json',{'synthetic_only':True,'cases':tests})
    print('PASS 27 synthetic decoder checks')
