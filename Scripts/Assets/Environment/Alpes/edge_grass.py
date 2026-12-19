"""Low edge grasses and shade seedlings. Author in cm, Z up, along X."""
from math import cos, pi, sin
from random import Random
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter
from mesh import Part, WORK, export
from wild_groundcover import leaf, tint
from understory import pad


def blades(d,r,straw):
    u=r.uniform
    for i in range(r.randint(11,20)):
        hue=r.choice([(136,113,59),(172,152,92),(135,122,79)]) if r.random()<straw else r.choice(
            [(72,98,49),(112,127,67),(102,118,48),(84,105,54)])
        x=u(267,757)
        drift=u(-260,260)
        curl=u(-145,145)
        h=u(434,1008)
        width=u(6,19)
        for j in range(41):
            t=j/40
            mid=x+drift*t+curl*sin(t*pi)
            y=1024-h*t
            w=width*(1.03-t**2.6)
            left=(mid-w,y)
            right=(mid+w,y)
            if j:
                shade=u(.93,1.05)*(.61+.54*t)
                d.polygon([a,left,right,b],tint(hue,shade))
                d.line([a,left],tint(hue,1.24*shade),3)
                d.line([c,(mid,y)],tint(hue,.77*shade),2)
            a,b,c=left,right,(mid,y)


def shoots(d,r,moss):
    u=r.uniform
    for i in range(26 if moss else 3):
        x=u(110,914) if moss else u(305,719)
        height=u(405,950) if moss else u(580,865)
        drift=u(-134,134)
        hue=r.choice([(105,112,46),(122,133,61),(63,88,34)]) if moss else r.choice(
            [(65,91,31),(84,113,61),(60,94,52),(103,127,52)])
        start=np.array([x,1024.])
        axis=np.array([drift,-height])
        d.line([tuple(start),tuple(start+axis)],tint(hue,.8),11)
        for j in range(10 if moss else 6):
            t=.07+.092*j if moss else .14+.154*j
            side=(-1)**j
            a=start+t*axis
            b=a+[side*u(31,93) if moss else side*u(101,252),-u(57,138)]
            leaf(d,a,b,u(10,23) if moss else u(43,87),tint(hue,.52+.62*t),r)


def atlas(key,folder):
    r=Random(int(key[1:])+18)
    rng=np.random.default_rng(180)
    full=Image.new('RGBA',(2048,2048))
    for i in range(16):
        tile=Image.new('RGBA',(1024,1024))
        d=ImageDraw.Draw(tile)
        if key=='N31' or i<4:
            blades(d,r,.15+.15*(i%5))
        else:
            shoots(d,r,i<10)
        tile=tile.resize((512,512),Image.Resampling.LANCZOS)
        a=np.array(tile)
        grain=rng.standard_normal((512,512),dtype='f')
        tone=1.+grain*.046+gaussian_filter(grain,4)*.57
        a[:,:,:3]=np.clip(a[:,:,:3]*tone[:,:,None],0,255)
        full.paste(pad(Image.fromarray(a)),(512*(i%4),512*(i//4)))
    folder.mkdir(parents=True,exist_ok=True)
    full.save(folder/(key+'_BaseColor.png'),compress_level=4)


def patch(key,lod):
    part=Part(key,key,mask=True,both=True)
    r=Random(8721+int(key[1:]))
    u=r.uniform
    flat=key=='N31'
    # Irregular openings between small groups; sparse outer stems are shorter.
    centres=[(-30,-4),(-25,3),(-10,1),(-8,-3),(6,-1),(18,3),(25,-5)] if flat else [
        (-29,6),(-17,11),(-21,-7),(-12,-4),(2,1),(14,-7),(18,7),(28,11)]
    for i,(x,y) in enumerate(centres):
        for j in range(8 if flat else 7):
            x0=x+u(-4.,4.)
            y0=y+u(-3.6,3.6)
            height=u(2.3,6.4) if flat else u(3.5,7.1)
            length=u(7,16) if flat else u(3.4,8.4)
            width=u(3.2,6.9) if flat else u(5.3,9.2)
            theta=u(-.78,.78) if flat else u(-pi,pi)
            tile=r.randrange(16) if flat else r.randrange(4,10)
            if not flat and j in (0,4,6) and i in (1,3,4,6,7):
                tile=r.randrange(10,16)
                height=u(8.1,14.6)
                width=u(9.1,13.4)
            elif not flat and j in (1,5):
                tile=r.randrange(4)
                length*=1.42
            v=np.array([cos(theta),sin(theta),0.])
            side=np.array([-sin(theta),cos(theta),u(-.23,.23)])
            if lod and j>=3:
                continue
            paths=[]
            for t in ([0.,.55,1.] if lod else [0.,.30,.64,.85,1.]):
                z=height*(t+.56*sin(t*pi)) if flat else height*(t+.21*sin(t*pi))
                p=np.array([x0,y0,z-1.2*(1.-t)])+v*length*t**1.29
                paths.append([(p+side*(s-.5)*width*(1.36 if lod else 1.),
                               ((tile%4+s)/4,(tile//4+1.-t)/4)) for s in (0,1)])
            part.grid(paths,flip=True)
    return part


def build(key):
    folder=WORK/key/'V01'
    atlas(key,folder/'Textures')
    for lod in (0,1):
        part=patch(key,lod)
        coords=np.array([v[0] for v in part.verts])
        low=coords.min(0)
        high=coords.max(0)
        target=np.array([85,24,8] if key=='N31' else [75,43,15])
        scale=target/np.r_[high[:2]-low[:2],high[2]]
        centre=np.r_[(low[:2]+high[:2])/2,0]
        part.verts=[((v-centre)*scale,uv) for v,uv in part.verts]
        export(key,'Edge',lod,[part],{})
        base=folder/'Export'
        suffix='_LOD1' if lod else ''
        (base/f'SM_{key}_Edge_LOD{lod}.glb').replace(base/f'{key}{suffix}.glb')


if __name__=='__main__':
    for asset in sys.argv[1:] or ('N31','N32'):
        build(asset)
