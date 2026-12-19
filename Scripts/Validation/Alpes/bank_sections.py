"""Compare Cutbank and Glade shoulder profiles without launching the game."""
import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image

root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'Scripts/Maps/Alpes'))
import road_banks as base
import cutbank


def sections():
    mask=np.asarray(Image.open(base.tex/'T_Shoulder_Masks.png'))
    span=np.linspace(-3.5,3.5,141)
    samples=np.r_[np.arange(5650,6831,5),np.arange(7210,10221,5)]
    k=np.searchsorted(base.station,samples)
    p=(base.centre[k,None]+base.normal(base.direction[k])[:,None]*span[None,:,None]).reshape(-1,2)
    valid,ground,*_=base.ground(p)
    if not valid.all():
        raise ValueError('Profile outside detailed terrain')
    before=base.surface(p,mask)[0]
    after=cutbank.surface(p,mask)[0]
    def rows(a):
        return a.reshape(len(k),-1)
    if np.max(np.abs(rows(after-before)[:,62:79]))>.001:
        raise ValueError('Tread centre changed')
    ground=rows(ground)
    result=np.stack((ground-ground[:,70:71],rows(before)-ground,rows(after)-ground),axis=1)
    return dict(chainage=samples.tolist(),values=np.rint(result*1000).astype(int).tolist())


page="""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Alpes · 路肩横截面</title>
<style>
body{background:#111d20;color:#e7edeb;font:16px/1.6 system-ui,sans-serif;max-width:1170px;margin:4vw auto;padding:0 4vw}
h1{font-size:clamp(24px,3vw,40px);margin:.25em 0}p,small{color:#b1c5c1}
nav,footer{display:flex;flex-wrap:wrap;gap:1.2em;align-items:center}
button{font:inherit;cursor:pointer;border:1px solid #597572;border-radius:6px;background:#223838;color:#d8ece4;padding:.3em 1em}
button:hover{background:#36534c}
input{accent-color:#a3dc97}#track{flex:1;min-width:200px}
output{font-size:1.15rem;font-variant-numeric:tabular-nums}
svg{width:100%;display:block;background:#19292c;border-radius:9px;margin:1em 0}
text{font:15px system-ui;fill:#bbceca}b{font-size:1.28rem;font-weight:500}
</style>
<small>ALPES　 /　20 Glade　·　21 Cutbank</small>
<h1>车辙两侧的高差</h1>
<p>每隔 5 米取一条横截面。拖动里程查看土坎起伏和缺口，村道区间已跳过。横向零点是车辙中心。</p>
<nav><button id="meadow">草甸</button><button id="forest">森林</button>
<input aria-label="里程" id="track" type="range" min="0"><output id="where"></output>
<label><input type="checkbox" id="terrain">叠加原始横坡</label></nav>
<svg id="chart" viewBox="0 0 1050 360" role="img" aria-label="道路两侧高差曲线"></svg>
<footer><span style="color:#edbe80">20 版　<b id="old"></b></span><span style="color:#97e3aa">21 版　<b id="next"></b></span><span id="measure"></span></footer>
<p>默认显示相对原地形的高度变化。叠加横坡后以中心原始地面为零点，竖向比例随范围改变。数值为左右各 2.5 米内的峰谷差。20 版按生成剖面估算，21 版按导出网格三角形插值，未计入远景简化。灰色虚线是原有碰撞地形。</p>
<script>
const {chainage,values}=PROFILE_DATA,el=id=>document.getElementById(id),slider=el('track')
slider.max=values.length-1
function render(){
 const i=+slider.value,[ground,a,b]=values[i],full=el('terrain').checked
 const g=ground.map(h=>full?h:0),old=a.map((h,k)=>h+g[k]),now=b.map((h,k)=>h+g[k])
 const tick=Math.max(100,50*Math.ceil(Math.max(...now,...g,-2*Math.min(...g,...old,...now))/200))
 const X=k=>60+6.8*k,Y=h=>214-h*45/tick
 let svg=''
 for(let j=-2;j<=4;j++){
  let y=Y(j*tick)
  svg+='<path stroke="#35494a" d="M60 '+y+'H1012"/><text x="48" y="'+(y+5)+'" text-anchor="end">'+j*tick/10+'</text>'
 }
 for(let j=-3;j<=3;j++){
  let x=X(70+j*20)
  svg+='<path stroke="'+(j?'#35494a':'#879996')+'" d="M'+x+' 34V304"/><text x="'+x+'" y="335" text-anchor="middle">'+j+' m</text>'
 }
 const line=arr=>arr.map((v,k)=>X(k)+','+Y(v)).join(' ')
 svg+='<text x="15" y="18">cm</text><polygon fill="#87cb9826" points="'+line(now)+' '+line(g).split(' ').reverse().join(' ')+'"/>'
 for(const [arr,c] of [[g,'#91a0a0'],[old,'#edbe80'],[now,'#97e3aa']])svg+='<polyline fill="none" stroke="'+c+'" stroke-width="3" stroke-dasharray="'+(arr===g?'5 5':'none')+'" points="'+line(arr)+'"/>'
 el('chart').innerHTML=svg
 el('where').textContent=chainage[i].toLocaleString()+' 米'
 el('measure').textContent=full?'计入横坡的峰谷差':'路肩造型的峰谷差'
 for(const [id,row] of [['old',old],['next',now]]){
  const z=row.slice(20,121)
  el(id).textContent=((Math.max(...z)-Math.min(...z))/10).toFixed(1)+' cm'
 }
}
function pick(s){slider.value=chainage.indexOf(s);render()}
slider.oninput=el('terrain').onchange=render
el('meadow').onclick=()=>pick(6480)
el('forest').onclick=()=>pick(7690)
pick(7690)
</script></html>"""


if __name__=='__main__':
    path=root/'Saved/Reports/Tests/Alpes/Cutbank/Sections.html'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(page.replace('PROFILE_DATA',json.dumps(sections(),separators=(',',':'))),encoding='utf8')
    print(path)
