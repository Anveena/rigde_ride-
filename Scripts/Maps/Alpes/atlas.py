"""Survey plates for the north-up regional grid. Windows fonts, no network."""
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from build import OUT, LEFT, TOP, WEST, NORTH, rasters

INK = "#163038"
PAPER = "#f5f4ed"
MUTED = "#526967"
ORANGE = "#ff6438"
fonts = Path(os.environ["WINDIR"])/"Fonts"


def text(x, y, s, size=22, fill=INK, bold=False, anchor="la", halo=False):
    f = ImageFont.truetype(str(fonts/("msyhbd.ttc" if bold else "msyh.ttc")),size)
    draw.text((x,y),s,font=f,fill=fill,anchor=anchor,stroke_width=3 if halo else 0,stroke_fill=INK)


def shaded(z, cell, interval):
    dy, dx = np.gradient(z/cell)
    light = (.65*dx+.64*dy+.68)/np.sqrt(1+dx**2+dy**2)
    colors = np.array([[41,96,100],[83,130,109],[142,163,123],[206,192,148],
                       [183,158,132],[173,173,171],[228,235,235],[252,254,250]])
    rgba = np.stack([np.interp(z, np.linspace(z.min(), z.max(), len(colors)), c)
                     for c in colors.T],axis=2)
    lines = (np.abs((z+interval/2)%interval-interval/2) < np.maximum(.15,cell*.26))
    return Image.fromarray(np.clip(rgba*(.72+.39*light-.17*lines)[:,:,None],0,255).astype("uint8"))


def scale(x,y,w,label):
    draw.rectangle((x-12,y-44,x+w+12,y+11),fill=INK)
    text(x+w/2,y-26,label,17,PAPER,True,"mm")
    draw.line((x,y,x+w,y),fill=PAPER,width=4)
    draw.line((x,y-6,x,y+3),fill=PAPER,width=3)
    draw.line((x+w,y-6,x+w,y+3),fill=PAPER,width=3)


def plate(title, sub, number, height):
    global canvas, draw
    canvas = Image.new("RGB",(1680,height),PAPER)
    draw = ImageDraw.Draw(canvas)
    text(60,35,"RIDGE RIDE    /    LES DEUX ALPES                                      TERRAIN STUDY     "+number,19,MUTED,True)
    text(60,76,title,44,INK,True)
    text(1620,104,sub,23,MUTED,False,"rm")
    draw.line((60,height-74,1620,height-74),fill="#bcc8c0",width=2)
    text(60,height-52,"IGN France   /   Géoplateforme     ·     EPSG 2154     ·     2026.12.12",18,MUTED)
    text(1620,height-52,"地形研究     /     非赛事轨迹",18,MUTED,False,"ra")


region, z, photo, _ = rasters(True)
plate("从冰川到山谷", "14.112 × 10.584 km     /     北向上     /     等高距 100 m", "01",1030)
canvas.paste(shaded(region,14,100).resize((1040,780)),(60,150))
k = 1040/14112
x,y = 60+(LEFT-WEST)*k,150+(NORTH-TOP)*k
draw.rectangle((x,y,x+504*k,y+504*k),outline=ORANGE,width=5)
text(x+54,y+20,"谷地高程采样区",24,PAPER,True,"lm",True)
text(260,490,"Les Deux Alpes",20,PAPER,True,"lm",True)
text(838,572,"冰川区",23,PAPER,True,"lm",True)
scale(92,901,round(k*2000),"2 km")
canvas.paste(photo.resize((488,366)),(1132,150))
draw.rectangle((1132+(x-60)*488/1040,150+(y-150)*488/1040,1132+(x-60+504*k)*488/1040,
                150+(y-150+504*k)*488/1040),outline=ORANGE,width=3)
text(1132,537,"正射影像  /  同范围",21,MUTED)
for i,(label,val) in enumerate([("区域高程范围","768 – 3,636 m"),("区域采样间距","14 m"),("局部采样间距","1 m")]):
    t=604+i*82
    draw.line((1132,t,1620,t),"#bcc8c0",2)
    text(1132,t+24,label,22)
    text(1620,t+21,val,26,INK,True,"ra")
text(1132,877,"橙框为 504 × 504 m 的 LiDAR 样区。",22,MUTED)
canvas.save(OUT/"Region.png")
