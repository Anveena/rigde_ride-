"""Draw a north-up relief and a forest detail from the same points as the game."""
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from build import OUT

data=np.load(OUT/"Study.npz")
z, route, trees, valley = [data[k] for k in ("z","route","trees","valley")]
profile=np.loadtxt(OUT/"Guide.csv",delimiter=",",skiprows=1)
start=np.where((504-route[:,0])*14>=3110)[0][0]
wild=np.array([504-399413/1400,378+199990/1400])
paper="#f6f5ec"
ink="#102f36"
green="#22615a"
gold="#ffb34f"
canvas=Image.new("RGB",(1800,1360),paper)
d=ImageDraw.Draw(canvas)


def txt(x,y,t,size=23,fill=ink,anchor="lm",bold=False,halo=False):
    font=ImageFont.truetype(str(Path(os.environ['WINDIR'])/"Fonts"/("msyhbd.ttc" if bold else "msyh.ttc")),size)
    d.text((x,y),t,fill,font=font,anchor=anchor,stroke_width=3 if halo else 0,stroke_fill=ink)


def relief(h,cell):
    dy,dx=np.gradient(h/cell)
    light=(.8*dx+.72*dy+.7)/np.sqrt(1+dx*dx+dy*dy)
    ramp=[[50,100,105],[102,146,104],[171,183,132],[204,186,148],
          [153,141,129],[182,186,184],[239,250,249]]
    col=np.stack([np.interp(h,[850,1260,1700,2050,2480,2900,3170],c) for c in zip(*ramp)],axis=-1)
    return Image.fromarray(np.clip(col*(.81+.34*light)[:,:,None],0,255).astype("uint8"))


def panel(img,origin,ratio,crop,box,radius):
    x,y,w,h=box
    left,top=crop
    factor=w/img.width
    canvas.paste(img.resize((w,h)),(x,y))
    def pos(p):
        return (x+(p[0]-left)*ratio*factor,y+(p[1]-top)*ratio*factor)
    for p in trees:
        a,b=pos(p)
        if x<a<x+w and y<b<y+h:
            d.circle((a,b),radius,fill="#214b40")
    pts=[pos(p) for p in route if x<=pos(p)[0]<x+w and y<=pos(p)[1]<y+h]
    d.line(pts,ink,width=8)
    d.line(pts,gold,width=4)
    return pos


def mark(at,t,dx,dy):
    x,y=at
    d.line((x,y,x+dx,y+dy),ink,width=3)
    d.circle(at,10,gold,ink,4)
    txt(x+dx+(7 if dx>0 else -7),y+dy,t,23,paper,"lm" if dx>0 else "rm",True,True)


txt(68,46,"RIDGE RIDE     /     LES DEUX ALPES                                      OPEN MOUNTAIN     01",20,green,bold=True)
txt(68,112,"从冰川到密林",50,bold=True)
txt(1730,114,"推荐线  10.34 km      /      起终点高差  2,234 m      /      北向上",25,green,"rm")
pos=panel(relief(z,14),0,1,(0,0),(68,178,1009,757),1)
mark(pos(route[0]),"冰川   3,196 m",40,-42)
mark(pos(route[start]),"林缘",25,-60)
mark(pos(wild),"密林",67,11)
mark(pos(route[-1]),"谷底   962 m",45,60)
d.rectangle((pos((152,448)),pos((272,584))),outline=paper,width=2)
d.rectangle((89,857,280,917),fill=ink)
d.line((113,900,256,900),paper,4)
txt(184,879,"2 km",20,paper,"mm")
txt(1122,205,"谷底林地放大图",30,bold=True)
txt(1122,251,"深绿色点为树干，橙线为下山参考。",21,green)
close=panel(relief(valley[224:,32:],3.5),0,4,(152,448),(1122,289,608,689),1.55)
mark(close(wild),"密林起点",24,-38)
mark(close(route[-1]),"谷底",46,17)
d.rectangle((1146,884,1280,950),fill=ink)
txt(1213,906,"250 m",19,paper,"mm")
d.line((1168,931,1258,931),paper,4)
txt(68,995,"沿推荐线的地面高程",26,bold=True)
for h in [1000,2000,3000]:
    y=1268-(h-900)*.092
    d.line((170,y,1710,y),"#cad1c6",2)
    txt(152,y,f"{h} m",18,anchor="rm")
pts=[(170+1540*r[0]/profile[-1,0],1268-(r[3]-900)*.092) for r in profile]
d.polygon(pts+[(1710,1270),(170,1270)],"#cddfd2")
d.line(pts,ink,5)
for k,cap in [(0,"冰川"),(start,"林缘"),(-1,"谷底")]:
    x,y=pts[k]
    d.circle((x,y),7,gold,ink,2)
    txt(x+15 if k!=-1 else x-15,y-17,cap,20,ink,"lm" if k!=-1 else "rm",True)
txt(68,1317,"IGN France  /  Géoplateforme     ·     地形按真实尺度采样，林地与推荐线为游戏设计。",20,green)
txt(1730,1317,"地图试玩版   /   非赛事 GPX",20,green,"rm",True)
canvas.save(OUT/"OpenMountain.png")
