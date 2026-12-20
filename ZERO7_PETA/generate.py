from pathlib import Path
import json,csv,re,hashlib,collections
root=Path(__file__).resolve().parent
src=root.parent/'ZERO7_128_OPT'
test=root.parent/'ZERO7_TEST'
r=src/'fpga/reports/final_m45_d6_phys'
v=root/'fpga/reports'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def mem(p,bits=0):
    data=[int(i,16) for i in p.read_text().split()]
    if bits:data=[n-(1<<bits) if n>=(1<<(bits-1)) else n for n in data]
    return data
def tsv(name):
    with (v/name).open() as f:return list(csv.reader(f,delimiter='\t'))
build=json.loads((r/'run.json').read_text())
rtl={}
for k,h in build['inputs'].items():
    if k.startswith('rtl/'):
        p=src/'hw_rtl'/k
        assert sha(p)==h,k
        rtl[p.stem]=p.read_text()
    if k.startswith('weights/'):assert sha(src/k)==h
assert sha(src/'fpga/zero7_128.xdc')==build['inputs']['board.xdc']
rtl['zero7_128.xdc']=(src/'fpga/zero7_128.xdc').read_text()
rtl['zero7_test']=(test/'hw_rtl/rtl/zero7_test.sv').read_text()
rtl['on_pico.py']=(test/'pico/on_pico.py').read_text()
vectors=[]
for m,name in enumerate(['mode0_denoise','mode1_deblur']):
    data={k:mem(src/'weights'/(name+'_'+k+'.mem'),8 if k[0]=='w' else 32) for k in ['w1','w2','w3','b1','b2','b3']}
    for k in ('in','out'):
        p=test/'vectors'/f'{k}{m}.mem'
        assert sha(p)==json.loads((test/'fpga/reports/run.json').read_text())['files']['vectors/'+p.name]
        data[k]=mem(p)
    vectors.append(data)
cells=tsv('cells.tsv')
pins=tsv('pins.tsv')
types=collections.Counter(c[1] for c in cells)
assert types['DSP48E1']==72 and types['RAMB36E1']==16 and types['PLLE2_ADV']==1,types
netidx={}
netlist=[]
for row in pins:
    row[0]=int(row[0])
    assert 0<=row[0]<len(cells)
    name=row[3]
    if name not in netidx:
        netidx[name]=len(netlist)
        netlist.append(name)
    row[3]=netidx[name]
assert len(set(c[0] for c in cells))==len(cells)
assert 'EXPORTED_TOTAL '+str(len(cells)) in (v/'console.log').read_text()
assert 'Checks found: 0' in (v/'drc.rpt').read_text()
sweep=[]
for row in csv.DictReader((r/'sweep.tsv').open(),delimiter='\t'):
    if (row['M'],row['D']) in [('50','10'),('50','8'),('45','6'),('47','6'),('48','6')]:
        sweep.append([round(20*int(row['M'])/int(row['D']),3),*[float(row[k]) for k in ('period_ns','wns_ns','whs_ns')]])
audit={'cells':len(cells),'pin_connections':len(pins),'net_groups':len(netidx),'types':types,'source':{p.name:sha(p) for p in (root/'vivado').glob('*.dcp')},'sweep':sweep}
(root/'docs/evidence/manifest.json').write_text(json.dumps(audit,indent=2))
print(audit)
payload=json.dumps([cells,pins,netlist,rtl,vectors,sweep],separators=(',',':')).replace('</','<\\/')
(root/'Peta_ZERO7.html').write_text((root/'template.html').read_text(encoding='utf-8-sig').replace('/*DATA*/',payload),encoding='utf-8')
