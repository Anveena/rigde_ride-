"""Offline world-space comparison of the N vegetation placements in successive Alpes builds."""
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'Scripts/Maps/Alpes'))
from road_banks import centre, coords, station

GLADE = '--glade' in sys.argv
VERSIONS = (19,20) if GLADE else (18,19)
OUT = ROOT/'Saved/Reports/Tests/Alpes'/('Glade' if GLADE else 'Habitat')/'Distribution.html'
NAMES = {
    'N01': '风剪松', 'N02': '山桤木', 'N03': '枯杉',
    'N11': '长叶禾草', 'N12': '白花草', 'N13': '蕨丛', 'N14': '越橘',
    'N15': '枯枝堆', 'N31': '伏草', 'N32': '苔藓幼苗', 'N33': '侧根', 'N34': '折枝针叶'
}
SAMPLES = {'N13': (7400, 10100), 'N12': (6170, 6740)}


def transforms(version, key):
    previous = 'AlpesOutcrop' if key.startswith('N0') else 'AlpesBanks'
    source = 'AlpesHabitat' if version >= 19 else previous
    if version==20 and key in ('N11','N14'):
        source='AlpesGlade'
    folder = ROOT/'Saved/Temp/AlpesBanks' if source == 'AlpesBanks' else ROOT/'Saved/Maps/Alpes/Placement'/source.removeprefix('Alpes')
    file = folder/(key+'.bin')
    if not file.stat().st_size or file.stat().st_size % 36:
        raise ValueError(file)
    rows = np.fromfile(file, '<f4').reshape(-1, 9)
    if not np.isfinite(rows).all() or (rows[:, 6:] <= 0).any():
        raise ValueError(file)
    return rows


def height_summary():
    # Compare like-for-like samples by chainage and lateral distance. Capture
    # the remote drop separately so the long forest corridor cannot hide it.
    result={}
    for key,cm in [('N11',43.),('N14',82.)]:
        for version in VERSIONS:
            rows=transforms(version,key)
            xy=rows[:,:2].astype(float)*.01
            s,d,_=coords(xy)
            for name,mask in [('草甸',(s>=6170)&(s<6740)&(abs(d)<16)),
                              ('森林',(s>=7400)&(s<10100)&(abs(d)<16)),
                              ('离路密林',np.linalg.norm(xy-[3994.13,-1999.90],axis=1)<90)]:
                values=rows[mask,8]*cm
                median=f'{np.median(values):.1f}' if len(values) else '—'
                print(key,version,name,len(values),median)
                result.setdefault((key,name),[]).append((median,f'{len(values):,}'))
    return ''.join(f'<tr><th>{NAMES[key]} · {name}</th>'
                   +''.join(f'<td>{v}</td>' for pair in zip(*data) for v in pair)+'</tr>'
                   for (key,name),data in result.items())


def stats(xy, start, end):
    s, side, _ = coords(xy)
    keep = (s >= start) & (s < end)
    side = side[keep]
    segment = ((s[keep]-start)//10).astype(int)
    left = np.unique(segment[(side < 0) & (side >= -6)])
    right = np.unique(segment[(side > 0) & (side <= 6)])
    both = np.intersect1d(left, right).size
    outer = int((np.abs(side) > 15).sum())
    return both, (end-start)//10, outer, len(side)


def summary(rows):
    lines, notes = [], []
    for key, (a, b) in SAMPLES.items():
        values = []
        for version in (18, 19):
            both, total, outer, count = rows[version, key]
            fraction = f'{outer/count:.1%}' if count else '无样本'
            values.append((f'{both} / {total}', f'{fraction}（{outer:,} / {count:,}）'))
            print(version, key, both, total, outer, count, fraction)
        lines.append(f'<tr><th scope="row">{key} {NAMES[key]}<br><small>{a:,}–{b:,} 米</small></th>'
                     + ''.join(f'<td>{value}</td>' for metric in zip(*values) for value in metric)+'</tr>')
        earlier = rows[18,key][0]
        change = f'减少 {earlier-both}' if earlier>both else f'增加 {both-earlier}'
        comparison = f'比 18 版{change} 段' if earlier!=both else '和 18 版相同'
        notes.append(f'{NAMES[key]}在两侧都出现的路段{comparison}。')
    return ''.join(lines), ''.join(notes)


DISTANCE_TABLE = """<h2>固定里程抽查</h2><p>SUMMARY_NOTES</p><div class="scroll"><table>
<thead><tr><th rowspan="2">对象与区间</th><th colspan="2">两侧 6 米内均有实例的路段</th><th colspan="2">横向距离超过 15 米的实例占比</th></tr>
<tr><th>18 版</th><th>19 版</th><th>18 版</th><th>19 版</th></tr></thead><tbody>SUMMARY_ROWS</tbody></table></div>
<p>按车辙中心线投影里程分组，每段 10 米，含起点、不含终点。两侧分别至少有一个实例才计入双侧段数。占比分母为区间内该模型的全部实例。表格统计固定区间，独立于地图筛选。</p>
"""

PAGE = r"""<!doctype html>
<html lang="zh-CN"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Alpes · 林缘与草甸散布对照</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;max-width:1510px;background:#101c1d;color:#edf4ec;
padding:2.4vw;font:15px/1.6 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
h1,h2,p{margin:0 0 10px}h1{font-size:clamp(22px,2.2vw,32px)}h2{font-size:19px}
p,small,output,figcaption span{color:#acc4bc}button,select{border:1px solid #47605b;background:#1a2d2d;
border-radius:6px;padding:6px 12px;color:inherit;font:inherit;cursor:pointer}button[aria-pressed=true]{background:#c3e2b8;color:#10221b}
nav,#legend,figcaption,.range{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
nav{margin:16px 0}.range{flex:1;min-width:235px}input{accent-color:#acd394;cursor:pointer}input[type=range]{flex:1}
main{display:grid;grid-template-columns:1fr 1fr;gap:16px}figure{margin:0;min-width:0}
canvas{display:block;width:100%;aspect-ratio:1.5;background:#182c2a;border-radius:7px}
figcaption{justify-content:space-between;margin-bottom:6px}figcaption b{font-size:18px}
#legend{gap:4px 15px;margin:11px 0 19px}#legend label{cursor:pointer}
i{display:inline-block;background:var(--c);width:9px;height:9px;border-radius:50%;margin:0 6px}
table{border-collapse:collapse;width:100%;text-align:center;margin-bottom:12px;min-width:630px}
th,td{padding:7px 10px;border-bottom:1px solid #36504d}td:nth-child(3),td:nth-child(5){color:#c3e2b8}
th{background:#1d3231;font-weight:500}.scroll{overflow:auto}
@media(max-width:810px){main{grid-template-columns:1fr}body{padding:14px}figcaption b{font-size:16px}}
</style>
<header><h1>Alpes · 路旁植物如何分布</h1>
<p>同一位置、相同比例。浅色线为车辙中心，圆点为实例原点，点径按图例分组，不代表冠幅。橙色圈标出离路试骑起点。右上方标出世界坐标方向。</p></header>
<nav id="tabs"><button data-pos="7660">森林</button><button data-pos="6550">草甸</button><button data-pos="-1">离路密林</button>
<label class="range"><output id="chain"></output><input aria-label="路线里程" id="slider" type="range" min="5650" max="10200" step="5"></label>
<label>图宽 <select id="scale"><option>60</option><option selected>150</option><option>300</option><option>540</option></select> 米</label></nav>
<main><figure><figcaption><b>EARLIER 版</b><span></span></figcaption><canvas></canvas></figure>
<figure><figcaption><b>LATER 版</b><span></span></figcaption><canvas></canvas></figure></main>
<div id="legend"><button id="all">全部</button><button id="fern">只看FILTER_ONE</button><button id="bloom">只看FILTER_TWO</button></div>
STATS_TABLE
<p>仅统计图例所列模型的布置文件。图中留白不代表地面没有植物。运行时生成的植被、遮挡、实际覆盖面积和碰撞范围均未计入。</p>
<script>
const models=MODEL_NAMES, routes=ROUTE_DATA, points=POINT_DATA
const hues=['#6ead89','#7aca55','#cf9568','#b6b05e','#fff1bb','#53e3cd','#a693ec','#c87553','#6e8b5c','#afd17b','#fbab78','#ddcab4']
const el=id=>document.getElementById(id)
let wild=false
const keys=Object.keys(models)
const inputs=keys.map((key,i)=>{
 const label=document.createElement('label'), input=document.createElement('input')
 input.type='checkbox'; input.checked=true; input.onchange=draw
 const dot=document.createElement('i')
 dot.style.setProperty('--c',hues[i])
 label.append(input,dot,key+' '+models[key]);el('legend').append(label)
 return input
})
function draw(){
 const s=Number(el('slider').value),width=Number(el('scale').value)
 const [cx,cy]=wild?[3994.13,-1999.90]:routes[s-5300]
 el('chain').textContent=wild?'离路起点':s.toLocaleString()+' 米'
 for(const btn of document.querySelectorAll('[data-pos]')){
  const preset=Number(btn.dataset.pos)
  btn.setAttribute('aria-pressed',String(wild?preset<0:preset>0&&(s<7100)===(preset<7100)))
 }
 document.querySelectorAll('canvas').forEach((can,v)=>{
  const w=Math.round(can.clientWidth*devicePixelRatio), h=Math.round(w/1.5)
  can.width=w;can.height=h
  const ctx=can.getContext('2d'),u=w/750,px=w/width
  const X=x=>w/2+(x-cx)*px,Y=y=>h/2-(y-cy)*px
  const step=width<=60?5:width<=150?10:width<=300?25:50
  ctx.beginPath()
  for(let x=Math.ceil((cx-width/2)/step)*step;x<cx+width/2;x+=step){ctx.moveTo(X(x),0);ctx.lineTo(X(x),h)}
  for(let y=Math.ceil((cy-width/3)/step)*step;y<cy+width/3;y+=step){ctx.moveTo(0,Y(y));ctx.lineTo(w,Y(y))}
  ctx.lineWidth=u;ctx.strokeStyle='#2b4540';ctx.stroke()
  let count=0
  for(let i=keys.length-1;i>=0;i--){
   if(!inputs[i].checked)continue
   const arr=points[v][i],r=(i<3?3.8:i<7?2.25:1.35)*u
   ctx.beginPath()
   for(let a=0;a<arr.length;a+=2){
    const x=X(arr[a]*.01),y=Y(arr[a+1]*.01)
    if(x<0||x>w||y<0||y>h)continue
    count++;ctx.moveTo(x+r,y);ctx.arc(x,y,r,0,2*Math.PI)
   }
   ctx.fillStyle=hues[i];ctx.fill()
  }
  ctx.beginPath()
  for(const [x,y] of routes)ctx.lineTo(X(x),Y(y))
  ctx.lineWidth=4*u;ctx.strokeStyle='#101919';ctx.stroke()
  ctx.lineWidth=1.85*u;ctx.strokeStyle='#f8f5ee';ctx.stroke()
  if(wild){
   ctx.strokeStyle='#ffac70';ctx.beginPath();ctx.arc(w/2,h/2,7*u,0,2*Math.PI);ctx.stroke()
  }
  ctx.fillStyle='#10201fe8';ctx.fillRect(0,h-48*u,130*u,48*u);ctx.fillRect(w-100*u,0,100*u,36*u)
  ctx.font='bold '+16*u+'px sans-serif';ctx.fillStyle='#e4eee9'
  ctx.fillText('↑ Y    X →',w-87*u,24*u);ctx.fillText(step+' 米',14*u,h-21*u)
  ctx.fillRect(14*u,h-12*u,step*px,2*u)
  can.parentNode.querySelector('span').textContent='图内 '+count.toLocaleString()+' 个实例'
 })
}
for(const b of document.querySelectorAll('[data-pos]'))b.onclick=()=>{
 const pos=Number(b.dataset.pos);wild=pos<0
 el('slider').value=wild?9655:pos;el('scale').value=wild?540:150;draw()
}
for(const [id,key] of [['all',''],['fern','KEY_ONE'],['bloom','KEY_TWO']]){
 el(id).onclick=()=>{inputs.forEach((x,i)=>x.checked=!key||keys[i]===key);draw()}
}
el('slider').oninput=()=>{wild=false;draw()}
el('scale').onchange=draw
window.addEventListener('resize',draw)
document.querySelector('[data-pos]').click()
</script></html>"""


def main():
    rows, points = {}, []
    for version in VERSIONS:
        layer = []
        for key in NAMES:
            xy = transforms(version, key)[:,:2].astype(float)*.01
            if not GLADE and key in SAMPLES:
                rows[version, key] = stats(xy, *SAMPLES[key])
            layer.append(np.rint(xy*100).astype(int).ravel().tolist())
        points.append(layer)
    stations = np.arange(5300, int(station[-1])+1)
    route = np.column_stack([np.interp(stations,station,col) for col in centre.T]).round(2)
    first,second=('N11','N14') if GLADE else ('N13','N12')
    page=PAGE.replace('EARLIER',str(VERSIONS[0])).replace('LATER',str(VERSIONS[1]))
    page=page.replace('FILTER_ONE',NAMES[first]).replace('FILTER_TWO',NAMES[second])
    page=page.replace('KEY_ONE',first).replace('KEY_TWO',second)
    if GLADE:
        details='''<h2>草丛与灌木的高度变化</h2>
<p>草甸取 6,170–6,740 米，森林取 7,400–10,100 米，均统计车辙两侧各 16 米。离路密林取试骑起点周围 90 米。表格独立于地图筛选。</p>
<div class="scroll"><table><thead><tr><th>位置</th><th colspan="2">估算高度中位数（厘米）</th><th colspan="2">实例数</th></tr>
<tr><th></th><th>19 版</th><th>20 版</th><th>19 版</th><th>20 版</th></tr></thead><tbody>'''+height_summary()+'''</tbody></table></div>
<p>高度按网格地上部分和实例纵向缩放估算，未扣除下沉、坡面倾斜或叶片裁切。</p>'''
    else:
        table, notes = summary(rows)
        details = DISTANCE_TABLE.replace('SUMMARY_ROWS', table).replace('SUMMARY_NOTES', notes)
    page=page.replace('STATS_TABLE',details)
    for marker, value in [('MODEL_NAMES', NAMES), ('ROUTE_DATA', route.tolist()), ('POINT_DATA', points)]:
        page = page.replace(marker, json.dumps(value, ensure_ascii=False, separators=(',', ':')))
    OUT.parent.mkdir(exist_ok=True,parents=True)
    OUT.write_text(page, encoding='utf-8')
    print(OUT)


if __name__ == '__main__':
    main()

