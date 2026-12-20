"""Offline physical test report. All traces come from recorded JTAG scans."""
import csv,json,sys
from pathlib import Path
from speed_test import root,sha
from physical_test import verify
from read_led import read_trace
evidence=root/'docs/evidence'
reports=root/'fpga/reports'
run=Path(sys.argv[1]).resolve()
output=evidence/'ZERO7_uji_fisik.html'
rows=[]
for name in sys.argv[2:]:
    folder=Path(name).resolve()
    mhz=int(folder.name.split('_')[1])
    if mhz==100:
        m=dict(line.split('\t') for line in (reports/'metrics.tsv').read_text().splitlines())
        w,h=m['wns'],m['whs']
        b=reports/'zero7_test_100MHz.bit'
        if sha(b)!=json.loads((reports/'run.json').read_text())['bit_sha256']:raise ValueError('100 MHz')
    else:
        b,m=verify(run,mhz)
        w,h=m['wns_ns'],m['whs_ns']
        prog=json.loads((folder/'program.json').read_text())
        if prog['bit_sha256']!=sha(b) or prog['exit_code']!=0: raise ValueError('Programming log')
    r=read_trace(folder,mhz)
    with (folder/'led.csv').open() as f: trace=list(csv.reader(f))[1:]
    rel=folder.relative_to(evidence).as_posix()
    rows.append((mhz,w,h,r,trace,rel))
def number(x,n=3):return f'{x:.{n}f}'.replace('.',',') if x is not None else '—'
def plot(data):
    grid=''.join(f'<path d="M{88+i*70} 6v97" stroke="#d9e3e8"/><text x="{88+i*70}" y="122" text-anchor="middle">{i}</text>' for i in range(13))
    lines=''
    for index,base,col,label in [(1,45,'#007669','D5 · L'),(2,95,'#a64516','D6 · R')]:
        path=[]
        for sample in data:
            x=88+70*float(sample[0])
            y=base-30*int(sample[index])
            path.append(f'H{x:.1f}V{y}' if path else f'M{x:.1f} {y}')
        lines+=f'<text x="5" y="{base-10}">{label}</text><text x="67" y="{base-26}">1</text><text x="67" y="{base+4}">0</text><path d="{"".join(path)}" fill="none" stroke="{col}" stroke-width="2.4"/>'
    return f'<svg viewBox="0 0 970 140" role="img" aria-label="Logika D5 dan D6 dalam detik">{grid}{lines}<text x="953" y="122">s</text></svg>'
table=cards=''
warning=''
if any(r[0]>100 for r in rows):
    warning='<p><strong>Catatan timing.</strong> Implementasi uji 125 dan 150 MHz memiliki satu peringatan PLBUFGOPT-1 tentang dua buffer clock berantai setelah optimasi. Kedua buffer tercakup dalam laporan timing. Margin setup 150 MHz hanya 0,003 ns. Untuk demonstrasi yang mengutamakan margin timing, gunakan 125 MHz.</p>'
for mhz,w,h,r,tr,rel in rows:
    status=r['status']
    table+=f'<tr><th>{mhz} MHz</th><td>{number(float(w))}</td><td>{number(float(h))}</td><td>{r["samples"]}</td><td>{number(r["expected_D5_hz"])}</td><td>{number(r["observed_D5_hz"])}</td><td>{r["D6_edges"]}</td><td class="{status}">{status}</td></tr>'
    cards+=f'<section><h2>{mhz} MHz</h2><p>{r["D5_edges"]} transisi D5 dan {r["D6_edges"]} transisi D6 selama {number(r["duration_s"],2)} detik. <a href="{rel}/led.csv">Data CSV</a> · <a href="{rel}/result.json">Hasil JSON</a></p>{plot(tr)}</section>'
output.write_text('''<!doctype html><html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZERO7 | Uji fisik CNN</title>
<style>body{background:#f3f6f7;color:#142b39;font:16px/1.5 system-ui;margin:0 auto;padding:26px;max-width:1030px}header{padding:25px 30px;background:#123240;color:white;border-radius:14px}small{letter-spacing:.1em;color:#95e2d5}h1,h2{margin:4px 0}h1{font-size:clamp(24px,4vw,36px)}p{margin:6px 0 12px}section{background:white;padding:20px 24px;border:1px solid #dae3e7;border-radius:14px;margin-top:16px;break-inside:avoid}table{border-collapse:collapse;width:100%;text-align:right;font-size:15px;white-space:nowrap}th,td{padding:9px 8px;border-bottom:1px solid #e2e8ec}th:first-child{text-align:left}thead{background:#edf3f5}a,.PASS{color:#006e60;font-weight:650}.FAIL,.INCONCLUSIVE{color:#a33}svg{display:block;width:100%;font:14px system-ui;fill:#364c5b}details{margin-top:18px}summary{cursor:pointer;font-weight:650}@media print{body{background:white;font-size:12px}header{background:white;color:#142b39;padding:4px}small{color:#007669}section{padding:8px;margin-top:8px}svg{max-height:105px}table{font-size:11px}}</style>
<header><small>EL4013 · ZERO7 / XC7S25 · 20 DESEMBER 2026</small><h1>Uji fisik CNN restorasi citra</h1>
<p>Bobot FULL · dua citra sintetis 128 × 128 · pemrograman SRAM lewat JTAG-HS3</p></header>
<section><h2>Ringkasan</h2><div style="overflow:auto"><table><thead><tr><th>Clock nominal</th><th>WNS (ns)</th><th>WHS (ns)</th><th>Sampel</th><th>D5 teori (Hz)</th><th>D5 terukur (Hz)</th><th>Transisi D6</th><th>Hasil</th></tr></thead><tbody>'''+table+'''</tbody></table></div>
<p>WNS dan WHS berasal dari analisis timing Vivado setelah routing. Frekuensi D5 dihitung dari transisi pin keluaran yang direkam lewat JTAG. Grafik menunjukkan level logika, sehingga level 0 bisa tampak menyala pada LED aktif rendah.</p></section>'''+warning+cards+'''
<section><h2>Apa yang diuji</h2><p>FPGA membandingkan setiap piksel hasil denoising dan deblurring dengan acuan di ROM. D5 hanya beralih setelah kedua citra lulus, total 32.768 piksel per pasangan. Jika terjadi kegagalan, D5 berhenti beralih dan D6 berkedip cepat.</p>
<p>Kedipan D5 mengikuti clock inti dibagi 2²⁶. JTAG SAMPLE membaca keluaran R3 dan R2 selama sekitar 12 detik dengan penanda waktu dari komputer. Data ini menguji fungsi pada clock nominal. Uji ini tidak mengukur Fmax, akurasi seluruh dataset, FPS melalui SPI, atau hasil baca balik piksel ke PC.</p>
<details><summary>Detail pemeriksaan</summary><p>Vivado 2026.2, JTAG 3 MHz. Identitas perangkat dicek sebelum dan sesudah pengambilan sampel. Model AMD xc7s25_csga225.bsd mendefinisikan 507 sel, dengan keluaran R3 di bit 36 dan R2 di bit 33. Penguji memeriksa konfigurasi, kedua output aktif, periodisitas D5, dan D6 tetap pada level logika nol. Durasi setiap transisi dibatasi resolusi sampling.</p></details></section></html>''',encoding='utf-8')
print(output)
