"""Decode the two LED output cells in Vivado's XC7S25-CSGA225 JTAG SAMPLE traces."""
import csv, json, re, statistics, sys
from pathlib import Path
from speed_test import sha,save

def read_trace(folder,mhz):
    if mhz not in (100,125,150): raise ValueError('Unsupported clock')
    path=folder/'samples.tsv'
    with path.open() as f:
        rows=list(csv.DictReader(f,delimiter='\t'))
    log_path=folder/'vivado.log'
    if not log_path.exists(): log_path=folder/'markers.txt'
    log=log_path.read_text(errors='replace')
    if len(rows)<3: raise ValueError('Insufficient data')
    with (folder/'led.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['time_s','D5_R3_out','D6_R2_out','R3_disable','R2_disable'])
        samples=[]
        for r in rows:
            a,b=int(r['start_us']),int(r['end_us'])
            bits=int(r['bsr_hex'],16)
            if not 0<=bits<2**507 or b<a:raise ValueError('Malformed trace')
            t=(a+b)/2e6
            v=[(bits>>i)&1 for i in (36,33,35,32)]
            samples.append((t,*v))
            w.writerow(samples[-1])
    cfg=all(re.search('^CHECK '+re.escape(p)+'$',log,re.M) for p in
            ('BIT00_CRC_ERROR 0','BIT04_END_OF_STARTUP_(EOS)_STATUS 1','BIT14_DONE_PIN 1'))
    ids=re.findall(r'^SAMPLE_ID (?:0x)?([0-9a-fA-F]+)$',log,re.M)
    ids_ok=len(ids)==2 and all(int(i,16)&0xfffffff==0x37c4093 for i in ids)
    complete=bool(re.search(r'^SAMPLE_COUNT '+str(len(rows))+r'$',log,re.M))
    duration=samples[-1][0]-samples[0][0]
    gaps=[b[0]-a[0] for a,b in zip(samples,samples[1:])]
    if min(gaps)<=0: raise ValueError('Sample times must increase')
    expected=mhz*1e6/(1<<26)
    def edges(col):
        return [(a[0]+b[0])/2 for a,b in zip(samples,samples[1:]) if a[col]!=b[col]]
    left,right=edges(1),edges(2)
    rate=(len(left)-1)/(2*(left[-1]-left[0])) if len(left)>1 else None
    enable=all(r[3]==0 and r[4]==0 for r in samples)
    # Require periodic toggling of the pass output and inactive error output.
    # A single lost or stuck output never qualifies as a pass.
    trusted=cfg and ids_ok and complete and enable and duration>=9 and statistics.median(gaps)<0.05
    periodic=rate and abs(rate/expected-1)<0.05 and all(abs((b-a)*2*expected-1)<0.45 for a,b in zip(left,left[1:]))
    passed=trusted and periodic and len(left)>20 and not any(r[2] for r in samples) and max(gaps)<0.2
    result=dict(status='PASS' if passed else ('FAIL' if trusted and len(right)>=4 and not left else 'INCONCLUSIVE'),
        nominal_mhz=mhz,measurement='XC7S25 JTAG SAMPLE output cells, host timestamps',
        configured=cfg,device_ids=ids,id_checks=ids_ok,trace_complete=complete,
        samples=len(rows),duration_s=duration,median_gap_s=statistics.median(gaps),max_gap_s=max(gaps),
        outputs_enabled=enable,D5_edges=len(left),D6_edges=len(right),D6_levels=sorted(set(r[2] for r in samples)),
        expected_D5_hz=expected,observed_D5_hz=rate,
        pixels_per_pair=32768,full_pixel_readback=False,spi_tested=False,fmax_measured=False,
        trace_sha256=sha(path),log_sha256=sha(log_path))
    if log_path.name=='markers.txt':
        recorded=json.loads((folder/'result.json').read_text())
        if any(recorded[key]!=result[key] for key in result if key!='log_sha256'):
            raise ValueError('Offline decode differs from the record')
        return recorded
    save(folder/'result.json',result)
    return result

if __name__=='__main__':
    print(json.dumps(read_trace(Path(sys.argv[1]),int(sys.argv[2])),indent=2))
