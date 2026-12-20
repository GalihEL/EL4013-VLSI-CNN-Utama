"""Load only a checked ROM diagnostic into SRAM and capture both LEDs via JTAG."""
import argparse,csv,json,re,subprocess,time
from pathlib import Path
from speed_test import root,sha,save
from read_led import read_trace

def require(condition, message):
    if not condition: raise ValueError(message)

def verify(run,mhz):
    require(mhz in (125,150),'Only the 125 and 150 MHz self-tests are accepted')
    info=json.loads((run/'run.json').read_text())
    base=json.loads((root/'fpga/reports/run.json').read_text())
    require(info['exit_code']==0 and info['target']=='xc7s25csga225-1' and info['top']=='zero7_test','Wrong build')
    require(info['base_bit']==base['bit_sha256'],'Base mismatch')
    for key,value in base['files'].items():
        if key not in ('test.tcl','rtl/zero7_clocking.v'):
            require(info['files'][key]==value,'Unmatched '+key)
    report=run/str(mhz)
    bit=report/f'zero7_test_{mhz}MHz.bit'
    for item in (bit.name,'drc.rpt','timing.rpt','route.rpt','metrics.tsv'):
        require(sha(report/item)==info[str(mhz)][item],'Artifact mismatch: '+item)
    with (report/'metrics.tsv').open() as f:
        metrics,=list(csv.DictReader(f,delimiter='\t'))
    require(int(metrics['mhz'])==mhz and abs(float(metrics['period_ns'])-1000/mhz)<0.002,'Clock mismatch')
    require(min(float(metrics[k]) for k in ('wns_ns','whs_ns'))>=0,'Negative slack')
    timing=(report/'timing.rpt').read_text(errors='replace')
    require('All user specified timing constraints are met.' in timing and 'unconstrained_internal_endpoints (0)' in timing,'Timing not closed')
    drc=(report/'drc.rpt').read_text(errors='replace')
    # Post-route Explore deliberately skewed y1_reg_1/y0_reg_2 through this buffer pair.
    # Accept only this reviewed advisory with both clock buffers present on timed paths.
    advisory=(re.search(r'Checks found:\s+1\b',drc) and
              re.search(r'\|\s*PLBUFGOPT-1\s*\|\s*Warning\s*\|',drc) and
              'A non-muxed BUFG clocks/g_pll_clock.u_core_buf is driven by another global buffer clocks/g_pll_clock.u_core_buf_replica' in drc and
              all('clocks/g_pll_clock.'+p+'/O' in timing for p in ('u_core_buf','u_core_buf_replica')))
    require(re.search(r'Checks found:\s+0\b',drc) or advisory,'Unreviewed DRC result')
    metrics['drc_warning']='PLBUFGOPT-1' if advisory else None
    require(re.search(r'nets with routing errors\.+\s*:\s*0\s*:',(report/'route.rpt').read_text()),'Routing failed')
    return bit,metrics

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('run',type=Path)
    parser.add_argument('mhz',type=int,choices=(125,150))
    parser.add_argument('--vivado',default=r'C:\AMDDesignTools\2026.2\Vivado\bin\vivado.bat')
    parser.add_argument('--program',action='store_true',help='Load SRAM and observe D5/D6 for 12 seconds')
    a=parser.parse_args()
    bit,metrics=verify(a.run.resolve(),a.mhz)
    print(bit,metrics,flush=True)
    if not a.program: return
    folder=root/'docs/evidence'/f'physical_{a.mhz}_{time.time_ns()}'
    folder.mkdir()
    print(folder,flush=True)
    script=root/'fpga/sample_led.tcl'
    info=dict(bit=bit.name,bit_sha256=sha(bit),metrics=metrics,script_sha256=sha(script),decoder_sha256=sha(root/'fpga/read_led.py'))
    save(folder/'program.json',info)
    with (folder/'console.log').open('w') as log:
        code=subprocess.call([a.vivado,'-mode','batch','-nojournal','-log','vivado.log','-source',str(script),'-tclargs',str(a.mhz),str(bit)],cwd=folder,stdout=log,stderr=subprocess.STDOUT)
    info['exit_code']=code
    save(folder/'program.json',info)
    s=(folder/'vivado.log').read_text(errors='replace')
    print('\n'.join(x for x in s.splitlines() if x.startswith(('TEST_','CHECK ','SAMPLE_','ERROR:'))),flush=True)
    require(code==0 and f'\nTEST_PROGRAMMED {bit.name} SRAM' in s, 'Inspect Vivado log')
    result=read_trace(folder,a.mhz)
    print(json.dumps(result,indent=2))
    require(result['status']=='PASS','Check LED trace before advancing')

if __name__=='__main__':main()
