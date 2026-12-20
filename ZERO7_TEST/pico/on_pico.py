# MicroPython RP2040. Sent to RAM with mpremote; no persistent main.py.
# ONLY for the SPI image, never for the stand-alone self-test image.
def transaction(bus,cs,clock,tx,rx):
    cs(0)
    try:
        clock.sleep_us(5)
        bus.write_readinto(tx,rx)
        clock.sleep_us(5)
    finally:
        cs(1)
    clock.sleep_us(8)


def restore(bus,cs,ready,clock,src,mode):
    if len(src)!=16384 or mode not in (0,1):
        raise ValueError("expected 128x128 and mode 0/1")
    tx=bytearray(2049)
    rx=bytearray(2049)
    answer=bytearray(16384)
    source=memoryview(src)
    target=memoryview(answer)
    transaction(bus,cs,clock,b'\xf0',bytearray(1))
    clock.sleep_ms(1)
    if ready():
        raise OSError('READY stuck high after abort')
    t0=clock.ticks_us()
    for offset in range(0,16384,2048):
        tx[0]=0xb0 if offset else 0xa0|mode
        tx[1:]=source[offset:offset+2048]
        transaction(bus,cs,clock,tx,rx)
    t1=clock.ticks_us()
    while not ready():
        if clock.ticks_diff(clock.ticks_us(),t1)>2000000:
            raise OSError('READY timeout. Check SPI bitstream and wiring')
        clock.sleep_us(25)
    t2=clock.ticks_us()
    tx=bytearray(2049)
    tx[0]=0xc0
    for offset in range(0,16384,2048):
        transaction(bus,cs,clock,tx,rx)
        target[offset:offset+2048]=memoryview(rx)[1:]
    status=bytearray(6)
    transaction(bus,cs,clock,b'\xd0\x00\x00\x00\x00\x00',status)
    t3=clock.ticks_us()
    if ready() or status[1]!=(0xa4|mode):
        raise OSError('wrong frame status')
    return answer,status[1:],(clock.ticks_diff(t1,t0),clock.ticks_diff(t2,t1),clock.ticks_diff(t3,t2))


def main():
    from machine import SPI,Pin
    import time
    import binascii
    import gc
    with open('/remote/input.bin','rb') as f:
        mode=f.read(1)[0]
        src=f.read()
    gc.collect()
    ready=Pin(20,Pin.IN,Pin.PULL_DOWN)
    cs=Pin(17,Pin.OUT,value=1)
    bus=SPI(0,baudrate=1000000,polarity=0,phase=0,bits=8,firstbit=SPI.MSB,
            sck=Pin(18),mosi=Pin(19),miso=Pin(16))
    try:
        out,status,timing=restore(bus,cs,ready,time,src,mode)
    finally:
        cs(1)
        bus.deinit()
        Pin(18,Pin.IN)
        Pin(19,Pin.IN)
        Pin(17,Pin.IN,Pin.PULL_UP)
    print('Z7STATUS',binascii.hexlify(status).decode(),timing[0],timing[1],timing[2])
    for i in range(0,len(out),128):
        print('Z7ROW',i//128,binascii.hexlify(out[i:i+128]).decode())


if __name__=='__main__':
    main()
