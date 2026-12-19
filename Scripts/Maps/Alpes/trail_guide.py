"""Draw the opening fork directly from the baked surface and collision data."""
import os, json, struct, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from build import OUT

target=OUT/"Traverse" if "--traverse" in sys.argv else OUT/"Relief" if "--relief" in sys.argv else OUT/"Summit" if "--summit" in sys.argv else OUT/"Vista" if "--vista" in sys.argv else OUT/"Detail" if "--detail" in sys.argv else OUT/"Field" if "--field" in sys.argv else OUT/"Snow" if "--snow" in sys.argv else OUT
if "--rush" in sys.argv: target=OUT/"Rush"
data=(target/"Alpes.trails").read_bytes()
tag,_,n,items,_,_=struct.unpack_from("<4sIIIII",data)
assert tag in (b"TRL2",b"TRL3",b"TRL4",b"TRL5",b"TRL6",b"TRL7",b"TRL8",b"TRL9",b"TRLA",b"TRLB")
stride=23 if tag>=b"TRL6" else 19 if tag==b"TRL5" else 9
uv=np.frombuffer(data,"<u2",count=2*n,offset=24).reshape(n,2)
lookup=np.full((756,1008),-1)
lookup[uv[:,1],uv[:,0]]=np.arange(n)
nodes=np.frombuffer(data,"u1",offset=24+n*4,count=n*289*stride).reshape(n,17,17,stride)
features=np.frombuffer(data,"<i4",count=items*6,offset=24+n*(4+289*stride)).reshape(-1,6)
guide=np.loadtxt(OUT/"Guide.csv",delimiter=",",skiprows=1)
forks=json.loads((target/"Forks.json").read_text())
ink="#113039"; green="#19675d"; cream="#f7f5ed"; red="#b93423"
img=Image.new("RGB",(1600,1130),cream)
draw=ImageDraw.Draw(img)
def label(x,y,t,sz=22,color=ink,b=False,anchor="lm"):
    font=ImageFont.truetype(str(Path(os.environ["WINDIR"])/"Fonts"/("msyhbd.ttc" if b else "msyh.ttc")),sz)
    draw.text((x,y),t,fill=color,font=font,anchor=anchor)

label(72,53,"RIDGE RIDE     /     LES DEUX ALPES      +      "+format(int(tag[-1:],16),"02d"),20,green,True)
label(72,116,"冰川起步   ·   第一处分岔",46,ink,True)
label(1528,119,"向右为下山方向    /    图下方为骑行者右侧",23,green,False,"rm")
# Start is on the westbound straight. Eight extra metres of margin behind.
x0,y0=950000-guide[0,1],guide[0,2]-6439595
yy,xx=np.mgrid[0:300,0:1456]
u=np.rint((7056-x0-xx/5+8)/.875).astype(int)
v=np.rint((5292-y0-yy/5+19)/.875).astype(int)
idx=lookup[v//16,u//16]
node=nodes[idx,v%16,u%16]
palette=np.array([[214,231,239],[199,157,109],[238,202,131],[152,97,57],[255,165,42],[128,123,121]])
colors=palette[node[:,:,4]]*(.56+.44*node[:,:,5:6]/165)
if tag>=b"TRL4":
    colors=node[:,:,6:9]*(.56+.44*node[:,:,5:6]/165)
colors[idx<0]=[175,198,212] if tag>=b"TRL4" else palette[0]
img.paste(Image.fromarray(np.clip(colors,0,255).astype("uint8")),(72,180))
for i in range(0,276,25):
    x=112+5*i
    draw.line((x,180,x,188),ink,2)
    label(x,201,str(i)+" m",16,green,False,"mm")
def at(x,y):
    return (112+(x/100-x0)*5,275+(y/100-y0)*5)
for index,(kind,x,y,a,b,h) in enumerate(features):
    p,q=at(x,y),at(a,b)
    if 72<p[0]<1528 and 180<p[1]<480:
        if kind==1: draw.line([p,q],red if index%2 else cream,6)
        elif kind==2: draw.rectangle((p[0]-6,p[1],q[0]+6,q[1]),"#267591" if tag==b"TRLB" else "#ac470e",ink,2)
        else: draw.circle(((p[0]+q[0])/2,(p[1]+q[1])/2),6 if kind in (4,10) else 5,"#267591" if kind in (9,10) else ink)
ice=[(206,2,-57,126,"绕冰柱"),(215,-1,73,-46,"跳碎冰")]
if tag==b"TRLB":
    _,x,y,a,b,_=next(f for f in features if f[0]==9)
    ice=[((x+a)/200-x0,(y+b)/200-y0,73,-46,"跳碎冰")]
for x,y,dx,dy,t in [(50,0,-42,73,"右切"),(79,8,-8,110,"越绳"),(92,0,66,-45,"跳冰台" if tag==b"TRLB" else "跳箱"),*ice,(257,0,20,73,"汇合")]:
    a,b=112+x*5,275+y*5
    draw.line((a,b,a+dx,b+dy),ink,2)
    label(a+dx+6,b+dy,t,21,ink,True)
label(72,516,"主路一侧有连续起伏，灰色碎石耗速。沿金色小路可避开两组障碍，提前蓄力，在红白绳前约 10 米松开空格。",23,green)
label(72,611,"整山的 12 条小路",35,ink,True)
label(1528,614,"里程从冰川起点沿主路累计，距离按水平投影计算。",21,green,False,"rm")
for col in range(2):
    x=72+col*750
    for j,t in enumerate(["编号","分岔处","小路长度","比主路少走"]):
        label(x+[12,135,328,510][j],675,t,21,green,True)
    for i in range(6):
        k=i+col*6
        f=forks[k]
        y=726+51*i
        draw.line((x,y-25,x+698,y-25),"#ccdad1",2)
        for j,t in enumerate([f"{k+1:02d}",f"{guide[f['start'],0]:,.0f} m",f"{f['length']:.0f} m",
                              f"{f['saving']:.1f} m" if k else "多走 4.2 m"]):
            label(x+[12,135,328,510][j],y,t,22,ink,j==0)
label(72,1075,"01 是绕障练习线。其余小路可以截弯，但有些需要带速冲上反坡，实际用时取决于选线和落地。",22,green)
img.save(target/"TrailGuide.png")
