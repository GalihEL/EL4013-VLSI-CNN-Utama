"""PC loopback simulation only. Replays two FULL golden responses."""
import binascii
import json
from on_pico import restore
from run_pc import ROOT, decode

class Clock:
    def __init__(self):
        self.us=0
    def sleep_ms(self,n):
        self.us+=n*1000
    def sleep_us(self,n):
        self.us+=n
    def ticks_us(self):
        return self.us
    def ticks_diff(self,a,b):
        return a-b

class Device:
    def __init__(self,src,mode,out,stuck=False,bad=False):
        self.cs=1
        self.src,self.mode,self.out=src,mode,out
        self.i=-1
        self.stuck=stuck
        self.bad=bad
    def ready(self):
        return not self.stuck and 8<=self.i<16
    def set_cs(self,level):
        assert self.cs!=level
        self.cs=level
    def write_readinto(self,tx,rx):
        assert self.cs==0
        k=self.i
        self.i+=1
        if k==-1:
            assert tx==b'\xf0'
        elif k<8:
            assert tx[0]==(0xa0|self.mode if k==0 else 0xb0)
            assert tx[1:]==self.src[k*2048:(k+1)*2048]
        elif k<16:
            assert tx[0]==0xc0
            rx[1:]=self.out[(k-8)*2048:(k-7)*2048]
        else:
            assert tx==b'\xd0'+bytes(5)
            crc=lambda data:binascii.crc_hqx(data,65535).to_bytes(2,'big')
            rx[1:]=bytes([0 if self.bad else 0xa4|self.mode])+crc(self.src)+crc(self.out)


def test():
    results=[]
    for mode in [0,1]:
        src,out=[bytes.fromhex((ROOT/'vectors'/f'{s}{mode}.mem').read_text()) for s in ('in','out')]
        dev=Device(src,mode,out)
        got,status,_=restore(dev,dev.set_cs,dev.ready,Clock(),src,mode)
        assert dev.i==17 and dev.cs==1
        lines=['Z7STATUS '+status.hex()+' 0 0 0']
        lines.extend(f'Z7ROW {i} '+got[i*128:(i+1)*128].hex() for i in range(128))
        def check(rows):
            return decode('\n'.join(rows),src,mode,out)
        returned,record=check(lines)
        assert returned==out and record['verified_pixels']==16384
        for corrupt in [lines[:-1],lines[:2]+lines[1:],['Z7STATUS '+status.hex()[:-4]+'0000 0 0 0']+lines[1:]]:
            try:check(corrupt)
            except (ValueError,IOError):pass
            else:raise AssertionError('Corrupt data accepted')
        for flags in [dict(stuck=True),dict(bad=True)]:
            dev=Device(src,mode,out,**flags)
            try:restore(dev,dev.set_cs,dev.ready,Clock(),src,mode)
            except OSError:pass
            else:raise AssertionError('Bad handshake')
        results.append(dict(mode=mode,matched=len(out),negative_checks=5))
    info={'backend':'CPython mock, not a physical Pico or ZERO7','results':results}
    (ROOT/'docs/evidence/pico_mock.json').write_text(json.dumps(info,indent=2)+'\n')
    print('PASS',info)

if __name__=='__main__':
    test()
