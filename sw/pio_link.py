from machine import Pin
import machine,time,rp2
@rp2.asm_pio(out_init=rp2.PIO.OUT_LOW,sideset_init=rp2.PIO.OUT_LOW,out_shiftdir=rp2.PIO.SHIFT_LEFT,in_shiftdir=rp2.PIO.SHIFT_LEFT)
def spi():
    pull().side(0)
    set(x,7).side(0)
    label("loop")
    out(pins,1).side(0)[1]
    nop().side(1)[1]
    in_(pins,1).side(1)
    jmp(x_dec,"loop").side(0)[1]
    push().side(0)
cs=Pin(17,Pin.OUT,value=1)
ready=Pin(20,Pin.IN,Pin.PULL_DOWN)
def tr(data):
    r=bytearray(len(data))
    cs(0);time.sleep_us(10)
    try:
        for j,x in enumerate(data):
            sm.put(x,24)
            r[j]=sm.get()&255
    finally:
        time.sleep_us(10);cs(1);time.sleep_us(40)
    return r
def status():
    return tr(b'\xd0'+bytes(5))[1:].hex()
def init(hz,drive):
    global sm
    sm=rp2.StateMachine(0,spi,freq=hz*7,out_base=Pin(19),in_base=Pin(16),sideset_base=Pin(18))
    for n in (17,18,19):
        addr=0x4001c004+4*n
        machine.mem32[addr]=(machine.mem32[addr]&~0x31)|((drive if n==18 else 0)<<4)
    sm.active(1)
def stop():
    tr(b'\xf0');sm.active(0);cs(1)
    Pin(18,Pin.OUT,value=0);Pin(19,Pin.OUT,value=0)
def frame(a,mode):
    tr(b'\xf0');time.sleep_ms(1)
    t=time.ticks_us()
    for i in range(8):
        tr(bytes([160+mode if not i else 176])+a[i*2048:i*2048+2048])
        st=status()
        if st[:2]!='00' or st=='0000000000':return 'W'+str(i),st,0,None
    time.sleep_ms(4)
    if not ready():return 'WAIT',status(),0,None
    out=bytearray(16384)
    for i in range(8):
        out[2048*i:2048*i+2048]=tr(b'\xc0'+bytes(2048))[1:]
        st=status()
        if st[:2]=='e1':return 'R'+str(i),st,0,None
    return ('DONE' if not ready() else 'BUSY'),st,time.ticks_diff(time.ticks_us(),t),out
import gc
assert 'RP2040' in __import__('os').uname().machine
with open('/remote/config','r') as f: hz,drv,reps=map(int,f.read().split())
assert hz==1000000 and drv==0 and 1<=reps<=3
init(hz,drv)
try:
    for i in range(8):
        with open('/remote/in%d'%i,'rb') as f:a=f.read()
        assert len(a)==16384
        for j in range(reps):
            gc.collect()
            stage,st,us,out=frame(a,i%4)
            print('CASE',i,j,stage,st,us)
            if out is not None:
                with open('/remote/out%d_%d'%(i,j),'wb') as f:
                    for off in range(0,len(out),512):f.write(out[off:off+512])
            out=None
finally:stop()
