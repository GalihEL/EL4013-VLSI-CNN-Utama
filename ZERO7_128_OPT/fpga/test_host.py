"""Host protocol only, no device. Simulate transport failures with golden payloads."""
import binascii, hashlib, io, json
from pathlib import Path
from bench_pi import benchmark,ROOT
from pi_demo import BLOCK

class Mock:
    def __init__(self,frames,fault=None):
        self.frames=frames
        self.fault=fault
        self.i=0
        self.reset()
    def reset(self):
        self.n=0
        self.data=bytearray()
    def ready(self):
        return 8<=self.n<16
    def xfer2(self,packet):
        if packet==[0xf0]:
            self.reset()
            self.i=0
            return [0]
        mode,src,out=self.frames[self.i%len(self.frames)]
        opcode=packet[0]
        k=self.n
        self.n+=1
        if k<8:
            assert opcode==(0xB0 if k else 0xA0|mode)
            assert bytes(packet[1:])==src[k*BLOCK:(k+1)*BLOCK]
            self.data.extend(packet[1:])
            return [0]*len(packet)
        if k<16:
            assert opcode==0xc0
            block=list(out[(k-8)*BLOCK:(k-7)*BLOCK])
            if k==15:
                if self.fault=='short':block.pop()
                if self.fault=='miso':block[0]^=1
                if self.fault=='abort':block=[0]*BLOCK
            return [0]+block
        assert opcode==0xd0
        self.i+=1
        ci=binascii.crc_hqx(self.data,0xffff)
        co=binascii.crc_hqx(out,0xffff)
        status=0xa4|mode
        if self.fault=='mosi':ci^=1
        if self.fault=='abort':status=0
        if self.fault=='mode':status^=1
        self.reset()
        return [0,status,ci>>8,ci&255,co>>8,co&255]

if __name__=='__main__':
    base=ROOT/'vectors'
    frames=[]
    for row in json.loads((base/'cases.json').read_text()):
        frames.append((row['mode'],*[bytes.fromhex((base/f"{stem}{row['case']}.mem").read_text()) for stem in ('in','out')]))
    bus=Mock(frames)
    summary=benchmark(bus,bus.ready,frames,[1_000_000,4_000_000,10_000_000],1,io.StringIO())
    assert sum(x['frames'] for x in summary)==72
    errors={}
    for fault in ['mosi','miso','short','abort','mode']:
        bus=Mock(frames,fault)
        try:benchmark(bus,bus.ready,frames,[1_000_000],1,io.StringIO())
        except IOError as e:errors[fault]=str(e)
        else:raise AssertionError(fault)
    evidence={'backend':'mock only','frames':72,'mismatches':0,'rejected':errors,
        'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(__file__).parent.glob('*.py')}}
    (ROOT/'docs/evidence/host_mock.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print('PASS',evidence)
