from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import sys,base64,json,threading,time,io,webbrowser,math,hashlib
import numpy as np
from PIL import Image

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from sw.reference import restore
from sw.spi_link import Link,ports
link=Link()
lock=threading.Lock()
samples=json.loads((here/'samples/samples.json').read_text())
cases={}
def png(x):
    buf=io.BytesIO()
    Image.fromarray(x).save(buf,format='PNG')
    return 'data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
def quality(x,ref):
    mse=np.mean((x.astype(float)-ref)**2)
    return round(10*math.log10(65025/max(mse,1e-12)),3)
for s in samples:
    i=s['id']
    a,b=[np.asarray(Image.open(here/f'samples/{i}_{n}.png')) for n in ('input','reference')]
    gold,filtered,_,_=restore(a,s["k"])
    cases[i]=(a,b,gold)
    fir=filtered.astype('int32')
    peak=int(np.abs(np.diff(fir.sum(1))).max())
    s.update(bank='guard' if s['k']==1 else 'belt' if peak<=5938 else 'balance900',raw=png(a),ref=png(b),before=quality(a,b))
def run(i,kind,speed):
    if kind not in ('dma','cpu') or speed!=2 or i not in cases:raise ValueError('Pilihan tidak valid')
    a,b,gold=cases[i]
    k=samples[i-1]['k']
    start=time.perf_counter()
    ms=total=crc=None
    if kind=='cpu':
        out=restore(a,k)[0]
        total=(time.perf_counter()-start)*1000
        source='Software · NumPy'
    else:
        if link.kind!=kind:link.connect(kind)
        data,ms,total,crc=link.run(a.tobytes(),[1,7,5,9].index(k),speed)
        out=np.frombuffer(data,np.uint8).reshape(128,128)
        source=f'ZERO7 · {link.port} · PIO + DMA · 2 MHz'
    neq=int(np.count_nonzero(out!=gold))
    if neq:raise ValueError(f'{neq} piksel berbeda dari referensi integer.')
    info=dict(mae=float(np.mean(abs(out.astype(float)-b))),id=i,kind=kind,source=source,ms=ms,total=total,crc=crc,after=quality(out,b),mismatch=neq,sha256=hashlib.sha256(out.tobytes()).hexdigest())
    if kind=='dma':
        d=here/'runs'/str(time.time_ns());d.mkdir(parents=True)
        Image.fromarray(out).save(d/'output.png')
        (d/'metrics.json').write_text(json.dumps({**info,'requested_mhz':speed,'before':samples[i-1]['before']},indent=2))
    return dict(**info,image=png(out))
class Handler(BaseHTTPRequestHandler):
    def send(self,x,code=200):
        data=x if type(x)==bytes else json.dumps(x).encode()
        self.send_response(code)
        self.send_header('Content-Type','text/html; charset=utf-8' if type(x)==bytes else 'application/json')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.path=='/':return self.send((here/'index.html').read_bytes())
        if self.path=='/samples':return self.send(dict(samples=samples,ports=ports()))
        self.send_error(404)
    def do_POST(self):
        if self.path!='/run' or self.headers.get('Origin')!=f'http://127.0.0.1:{self.server.server_port}' or self.headers.get('Content-Type')!='application/json':return self.send_error(403)
        if not lock.acquire(False):return self.send(dict(error='Board sibuk'),409)
        try:
            q=json.loads(self.rfile.read(min(512,int(self.headers['Content-Length']))))
            self.send(run(int(q['id']),q['kind'],int(q['speed'])))
        except Exception as e:
            link.close();self.send(dict(error=str(e) or type(e).__name__),502)
        finally:lock.release()
if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',8765),Handler) as srv:
        print('http://127.0.0.1:8765',flush=True)
        if '--open' in sys.argv:webbrowser.open('http://127.0.0.1:8765')
        try:srv.serve_forever()
        finally:link.close()
