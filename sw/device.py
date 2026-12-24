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
txdma=rp2.DMA()
rxdma=rp2.DMA()
tc=txdma.pack_ctrl(size=0,inc_read=True,inc_write=False,treq_sel=0)
rc=rxdma.pack_ctrl(size=0,inc_read=False,inc_write=True,treq_sel=4)
def tr(data):
    r=bytearray(len(data))
    cs(0);time.sleep_us(10)
    try:
        rxdma.config(read=sm,write=r,count=len(data),ctrl=rc,trigger=True)
        txdma.config(read=data,write=sm,count=len(data),ctrl=tc,trigger=True)
        start=time.ticks_ms()
        while rxdma.active():
            if time.ticks_diff(time.ticks_ms(),start)>500:raise RuntimeError("DMA timeout")
    finally:
        if txdma.active():txdma.active(0)
        if rxdma.active():rxdma.active(0)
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
    sm.active(0);cs(1)
    Pin(18,Pin.OUT,value=0);Pin(19,Pin.OUT,value=0)
def frame(a,mode):
    tr(b'\xf0');time.sleep_ms(1)
    t=time.ticks_us()
    for i in range(8):
        tr(bytes([160+mode if not i else 176])+a[i*2048:i*2048+2048])
        st=status()
        if st[:2]!='00' or st=='0000000000':return 'W'+str(i),st,0,None
    start=time.ticks_us()
    while not ready() and time.ticks_diff(time.ticks_us(),start)<20000:time.sleep_us(25)
    if not ready():return 'WAIT',status(),0,None
    out=bytearray(16384)
    for i in range(8):
        out[2048*i:2048*i+2048]=tr(b'\xc0'+bytes(2048))[1:]
        st=status()
        if st[:2]=='e1':return 'R'+str(i),st,0,None
    return ('DONE' if not ready() else 'BUSY'),st,time.ticks_diff(time.ticks_us(),t),out
import sys,gc,binascii
assert 'RP2040' in __import__('os').uname().machine
def chunk(data):
    incoming.extend(binascii.a2b_base64(data))
incoming=bytearray()
def process(mode,hz):
    global incoming
    assert len(incoming)==16384
    gc.collect()
    init(hz,0)
    try:
        stage,st,us,out=frame(incoming,mode)
        print('RESULT',stage,st,us)
        if out is not None:
            for i in range(0,len(out),384):
                print(binascii.b2a_base64(out[i:i+384]).strip().decode())
                time.sleep_ms(3)
    finally:
        incoming=bytearray()
        stop()
def finish():
    txdma.close();rxdma.close()
    cs(1)

def serve():
    print('HELLO')
    while True:
        h=sys.stdin.buffer.read(2)
        if h==b'XX':return
        for i in range(43):
            chunk(sys.stdin.buffer.read(512 if i<42 else 344))
        process(h[0]-48,(h[1]-48)*1000000)
