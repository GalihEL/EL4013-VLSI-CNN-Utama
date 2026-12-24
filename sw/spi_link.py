"""Host-side SPI verification. Keep one raw REPL session, no Pico filesystem writes."""
from pathlib import Path
import time, binascii, base64
from mpremote.transport_serial import SerialTransport
from serial.tools.list_ports import comports
base=Path(__file__).resolve().parent

def ports():
    return [x.device for x in comports() if x.vid==0x2e8a and x.pid==5]

class Link:
    def __init__(self):
        self.t=None
        self.kind=None
    def cmd(self,src):
        out,err=self.t.exec_raw(src,timeout=5)
        if err: raise RuntimeError(err.decode(errors='replace')[-320:])
        return out
    def connect(self,kind):
        self.close()
        devices=ports()
        if len(devices)!=1:raise RuntimeError('Hubungkan satu Pico RP2040 MicroPython.')
        self.t=SerialTransport(devices[0])
        self.t.serial.write_timeout=4
        self.t.enter_raw_repl(soft_reset=True)
        ident=self.cmd('import os,machine;print(os.uname().machine,machine.freq())')
        if b'RP2040' not in ident or b'125000000' not in ident:raise RuntimeError(str(ident))
        src=(base/'device.py').read_text()
        if kind=='pio':
            legacy=(base.parent/'sw/pio_link.py').read_text().split('import gc')[0]
            src=legacy+'\nimport sys,gc,binascii\n'+src[src.index('def chunk'):src.index('def finish')]+'def finish(): cs(1)\n'+src[src.index('def serve()'):]
        self.cmd(src)
        self.t.exec_raw_no_follow('serve()')
        self.ser=self.t.serial
        self.ser.timeout=3
        if self.ser.readline().strip()!=b'HELLO':raise RuntimeError('No handshake')
        self.port=devices[0]
        self.kind=kind
    def close(self):
        if self.t:
            try:
                if self.kind:
                    self.ser.write(b'XX')
                    self.t.follow(timeout=2)
                    self.cmd('finish()')
                self.t.exit_raw_repl()
            except Exception:pass
            finally:self.t.close();self.t=None;self.kind=None
    def run(self,a,mode,speed):
        assert len(a)==16384 and mode in range(4) and speed in (1,2)
        start=time.perf_counter()
        self.ser.write(bytes([48+mode,48+speed])+base64.b64encode(a))
        lines=[self.ser.readline().strip()]
        if not lines[0].startswith(b'RESULT DONE '):raise RuntimeError(str(lines[0]))
        _,stage,status,us=lines[0].decode().split()
        body=self.ser.read(21848+43*2)
        data=base64.b64decode(b''.join(body.split()),validate=True)
        elapsed=(time.perf_counter()-start)*1000
        crc=lambda b:binascii.crc_hqx(b,65535).to_bytes(2,'big')
        if len(data)!=16384 or bytes.fromhex(status)!=bytes([164+int(mode>0)])+crc(a)+crc(data):raise ValueError('CRC atau panjang salah '+status+' '+str(len(data)))
        return data,int(us)/1000,elapsed,status
