"""Mixed alpine edge. Run from the repository root with NumPy, Pillow and SciPy.
Centimetres, RH +Z, exported in metres Y-up. Procedural source, no external maps.
"""
from io import BytesIO
from math import pi, sin, cos
from pathlib import Path
from random import Random
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import map_coordinates, distance_transform_edt

from woodland import branch, foliage, axis, save, UP, unit


def bole(species):
    # U wraps around the trunk. Warp strata before cutting the brittle bark.
    y,x=np.indices((2048,768),dtype='f')
    rng=np.random.default_rng(170501+species)
    def noise(dx,dy):
        a=rng.normal(size=(round(2048/dy),round(768/dx))).astype('f')
        return map_coordinates(a,(y*a.shape[0]/2048,x*a.shape[1]/768),order=1,mode='grid-wrap')
    lich=noise(53,86)+.63*noise(12,22)+.4*noise(5,5)
    x+=15*noise(77,351)+4*noise(24,49)+2*noise(6,9)
    y+=15*noise(63,32)+6*noise(14,17)
    flake=noise(34,113)+.51*noise(12,31)+.22*noise(6,5)
    vein=noise(8,117)
    fibre=noise(2,19)
    grain=noise(1,2)
    clip=lambda t:np.clip(t,0.,1.)
    fissure=clip(1.19-6*abs(flake+.13*grain))
    recess=clip(.88*vein+.41*fibre-.79)
    if species==2:
        # Grey alder. Silver lenticels, shadowed undersides, small islands of moss.
        lent=clip(noise(22,3)+.37*noise(41,8)-1.37)
        level=11*flake+7*grain+5*fibre-32*lent+18*np.roll(lent,3,0)-21*recess
        col=level[...,None]+[108,106,91]
    else:
        level=15*flake+13*fibre+8*grain-52*fissure+17*np.roll(fissure,3,1)-37*recess
        col=level[...,None]+[106,81,62]
        wash=clip(.9*noise(132,511)+.36*vein+.23*fibre-.41+y*.00013)
        col+=wash[...,None]*([147,114,79]+level[...,None]*.56-col)
        if species==4:
            # Spalled plates expose longitudinal bleached fibres below.
            exposed=clip(1.57*noise(114,535)+.53*vein+.2*fibre+1.35-y*.0009)
            col+=exposed[...,None]*([160,145,119]+(16*fibre+14*vein+9*grain-43*recess)[...,None]-col)
    islands=clip(2.14*lich-2.53)
    col+=islands[...,None]*([136,144,111]+(14*grain+11*lich)[...,None]-col)*.7
    moss=clip((y-1594)/370+.33*lich+.11*grain)
    col+=moss[...,None]*([66,68,41]+(grain*8+fibre*7)[...,None]-col)*.79
    return Image.fromarray(col.clip(16,231).astype('u1'))


def panel(species,index):
    r=Random(170602+index+10*species)
    u=r.uniform
    im=Image.new('RGBA',(640,1024))
    d=ImageDraw.Draw(im)
    def shade(color,factor):
        return tuple(min(249,max(12,round(c*factor))) for c in color)
    def vec(a):
        return np.array([cos(a),sin(a)])
    def line(x,y,col,w):
        d.line([tuple(x),tuple(y)],col,width=max(1,int(w)))
    def leaf(p,a,length,col):
        # A shallow curl about the midrib, serrations and veins on each blade.
        v=vec(a)*length
        n=vec(a+pi/2)*length
        bend=u(-.16,.16)
        def mid(t):
            return p+v*t+n*bend*sin(pi*t)
        for sign in (-1,1):
            width=u(.27,.41)*sign
            def out(t):
                return mid(t)+n*(width*max(0,sin(pi*t))**.67*(.84+.28*t))
            edge=[]
            for j in range(17):
                t=j/16
                edge.append(tuple(out(t)+v*.021*(j%2)))
            d.polygon(edge+[tuple(mid(j/8)) for j in range(8,-1,-1)],shade(col,1+sign*.115))
            for j in range(1,6):
                t=j/8
                line(mid(t),out(t+.17),shade(col,1.15+sign*.12),1)
        d.line([tuple(mid(j/8)) for j in range(9)],shade(col,1.34),2)
    def stem(t):
        return np.array([320+sin(t*7+index)*29*t,1019-917*t])
    dry=species==4
    for i in range(24):
        line(stem(i/24),stem((i+1)/24),(101,81,60),17-i*.56)
    for j in range(18 if not dry else 12):
        t=.085+j*(.88/(18 if not dry else 12))
        p=stem(t)
        dx=(-1)**j
        span=u(116,217)*(.48+.52*sin(t*pi))
        q=np.clip(p+[span*dx,-u(72,203)],[104,126],[536,901])
        elbow=(q+p)*.5+[dx*17,u(4,28)]
        line(p,elbow,(91,73,51),6)
        line(elbow,q,(93,77,57),4)
        skipped=r.choice([2,3,5,6])
        for i in range(1,11):
            if species==2 and i in (skipped,skipped+1,skipped+3):
                continue
            f=i/5
            base=p+(elbow-p)*f if f<=1 else elbow+(q-elbow)*(f-1)
            a=-1.25+(-1)**i*.76+dx*.42+u(-.29,.29)
            end=np.clip(base+vec(a)*u(44,105),[72,82],[568,939])
            strength=u(.65,1.12)*(.81+t*.22+.31*i/10)
            if dry:
                line(base,end,(105,89,68),4)
                for k in range(3):
                    v=base+(end-base)*u(.25,.9)
                    line(v,v+vec(a+u(-1.1,1.1))*u(13,56),(95,87,68),2)
            elif species==2:
                line(base,end,(68,81,40),3)
                rgb=[(91,116,53),(73,104,59),(111,135,69),(96,114,66)][index]
                for k in range(r.choice([2,2,3])):
                    ang=a+(-1)**k*u(.43,1.6)
                    leaf(base+(end-base)*((k+1)/3),ang,u(31,66),shade(rgb,strength*u(.87,1.19)))
            else:
                rgb=[(61,92,68),(76,100,66),(65,88,68),(97,111,69)][index]
                line(base,end,shade(rgb,strength*.69),6)
                for k in range(32):
                    pos=base+(end-base)*k/32
                    ang=a+(-1)**k*u(.41,1.26)
                    needle=vec(ang)*u(19,44)
                    tone=shade(rgb,strength*u(.65,1.31))
                    line(pos,pos+needle*.7,tone,4)
                    line(pos+needle*.7,pos+needle,shade(tone,1.23),2)
    pixels=np.array(im)
    pixels[:10,:,3]=pixels[-6:,:,3]=pixels[:,:10,3]=pixels[:,-10:,3]=0
    indices=distance_transform_edt(pixels[:,:,3]<98,return_distances=False,return_indices=True)
    pixels[:,:,:3]=pixels[tuple(indices)][:,:,:3]
    return Image.fromarray(pixels)


def paint(species):
    im=Image.new('RGBA',(2048,2048))
    im.paste(bole(species),(0,0))
    for i in range(4):
        im.paste(panel(species,i),(768+640*(i%2),1024*(i//2)))
    stream=BytesIO()
    im.save(stream,format='PNG',compress_level=4)
    return stream.getvalue()


def rootflare(part,r,radius):
    # Buttress roots plunge independently into the slope at varying distances.
    for j in range(8):
        x,y=axis(j*pi/4+r.uniform(-.22,.21))
        reach=radius*r.uniform(2.9,5.3)
        start=x*radius*.32+UP*radius*r.uniform(1.65,2.78)
        knee=x*radius+UP*radius*.72
        ankle=x*radius*1.47+y*4+UP*2
        toe=x*reach*.77+y*r.uniform(-15,12)-UP*2
        tip=x*reach+y*7-UP*22
        branch(part,[start,knee,ankle,toe,tip],radius*np.array([.25,.52,.38,.23,.072]),6,(.72,.98),.14,True)
        if j%2==0:
            branch(part,[ankle,ankle+x*13-y*19,ankle+x*34-y*37-UP*16],[4.1,3.,.6],4,(.87,.98),.07,True)


def pine(part,r,far):
    # One-sided crown carried downwind.
    u=r.uniform
    def center(t):
        return np.array([134*t**1.65+28*sin(t*6)*t,42*t*sin(t*9),1076*t])
    steps=7 if far else 17
    branch(part,[center(0)-UP*54]+[center(j/steps) for j in range(steps+1)],
           [32]+[22*(1-j/steps)**.68+.83+5*np.exp(-j*2) for j in range(steps+1)],
           6 if far else 14,(.992,.014))
    if not far:
        rootflare(part,r,23)
        for j in range(23):
            x,y=axis(2.39996*j)
            p=center(.117+j*.014)
            q=p+x*u(20,75)+UP*u(-23,18)
            a=(p+q)*.55-UP*p[2]*.1+y*7
            branch(part,[p,a,q],[3.7,2.3,.92],4,(.47,.41),.052)
            if j%3==1:
                branch(part,[a,a+x*u(14,30)+y*15-UP*16],[1.52,.41],3,(.45,.39),.024)
    for j in range(33):
        u=Random(1712+j).uniform
        t=j/32
        h=.37+t*.581+u(-.012,.012)
        x,y=axis(j*2.39996+u(-.31,.29))
        p=center(h)
        reach=u(138,245)*(1.-.73*t*t)*(1+.37*x[0])
        drift=np.array([36.,-16.,0.])
        knee=p+x*reach*.4+UP*u(-44,27)
        q=p+x*reach+drift+UP*(u(5,103)+65*t)
        twig=knee+(q-knee)*.66-UP*21
        if far:
            if j%2==0:
                branch(part,[p,twig],[5.,.85],3,(.57,.37),.067)
            foliage(part,p,q+UP*24,y*reach*.48,-UP*36,UP*48,j%4,2)
            continue
        branch(part,[p,(p+knee)*.5-UP*6,knee,(knee+twig)*.5-UP*7,twig,q],
               [5.4-2*t,4.7-1.7*t,3.8-1.3*t,3.-.9*t,2.1,.72],5,(.78,.21),.069)
        for k in range(8):
            frac=.13+k*.115
            origin=knee+(twig-knee)*(frac*1.5) if frac<=.66 else twig+(q-twig)*((frac-.66)/.34)
            sign=(-1)**k
            length=u(57,116)*(1.1-.35*t)
            direction=unit(x*u(.21,.84)+y*sign*u(.51,1.3)+UP*u(.17,1.09))
            tip=origin+direction*length
            width=unit(np.cross(direction,UP))
            foliage(part,origin,tip,width*length*.38,-UP*u(3,22),UP*sign*37,(k+j)%4,3)
            if k%3==1:
                foliage(part,origin,tip+UP*9,unit(np.cross(width,direction))*length*.29,-UP*8,y*22,(k+j+1)%4,2)
    # Terminal pencil tuft.
    for j in range(6):
        x,y=axis(j*2.4)
        foliage(part,center(.94),center(1.)+x*35+UP*19,y*24,-UP*12,UP*16,j%4,1 if far else 2)


def alder(part,r,far):
    # A close-grown coppice. Different trunk bends and less leaf mass inside the group.
    if not far:
        rootflare(part,r,15)
    for j in range(5):
        x,y=axis(j*2.39996+.73)
        def point(t):
            run=[180,132,160,108,48][j]
            height=[430,492,450,481,544][j]
            return x*(6+run*(1.8*t-.80*t*t))+y*(t*36*sin(6*t+j))+UP*(height*t)
        steps=3 if far else 9
        branch(part,[point(0)-UP*38]+[point(i/steps) for i in range(steps+1)],
               [13]+[.74+10*(1.-i/steps)**.82 for i in range(steps+1)],
               4 if far else 9,(.993,.046))
        for i in range(10):
            u=Random(170044+j*100+i).uniform
            t=.31+i*.071+u(-.014,.014)
            p=point(t)
            side,width=axis(j*2.39996+(-1)**i*u(.37,1.55))
            span=u(76,139)*(1.27-.64*t)
            q=p+side*span+UP*u(36,84)
            elbow=p+(q-p)*.57-UP*22+width*14
            if far:
                foliage(part,p,q+side*32+UP*18,width*span*.59,-UP*16,UP*59,i%4,2)
                if i%4==1:
                    foliage(part,p,q+UP*49,unit(np.cross(q-p,width))*span*.47,-UP*17,x*42,(i+2)%4,1)
                continue
            branch(part,[p,elbow,q],[2.93,1.75,.5],4,(.61,.36),.053)
            for k in range(8):
                a=.06+.12*k
                start=p+(elbow-p)*a/.57 if a<.57 else elbow+(q-elbow)*(a-.57)/.43
                angle=side*.56+width*(-1)**k*u(.31,1.3)+UP*u(.13,1.4)
                length=u(58,93)
                tip=start+unit(angle)*length
                wing=unit(np.cross(UP,angle))
                if k%3==0:
                    wing=unit(np.cross(wing,angle))
                foliage(part,start,tip,wing*length*u(.28,.47),-UP*u(1,16),width*19,(i+k+j)%4,3)


def snag(part,r,far):
    def center(t):
        return np.array([t*t*48,18*sin(t*5)*t,736*t])
    steps=6 if far else 18
    # A ragged fluted spear at the top. Individual longitudinal cracks expose
    # the separately modelled splinters and an opaque broken core.
    branch(part,[center(0)-UP*49]+[center(i/steps) for i in range(steps+1)],
           [41]+[14+16*(1.-i/steps)+6*np.exp(-i*2) for i in range(steps+1)],
           7 if far else 18,(.993,.016))
    if not far:
        rootflare(part,r,29)
    for i in range(3 if far else 13):
        x,y=axis(2.39996*i)
        u=Random(19141+i).uniform
        p=center(1)+x*9
        q=p+x*u(1,5)+y*2+UP*(75 if i==0 else u(11,62))
        branch(part,[p-UP*14,p,q],[4.7,4.3,.33],3 if far else 5,(.23,.01),.068)
    for i in range(31):
        u=Random(1917+i).uniform
        x,y=axis(2.39996*i+u(-.1,.1))
        t=.265+i*.023
        p=center(t)
        span=u(38,159)*(1. if i%2==0 else .58)
        knee=p+x*span*.48+y*u(-14,14)-UP*14
        q=p+x*span+UP*u(-54,32)
        twig=q+x*u(6,21)+y*u(-26,21)+UP*u(-28,48)
        if far:
            if i%2==0:
                branch(part,[p,q,twig],[6.,2.25,.54],3,(.6,.29),.06)
                if i%4==0:
                    foliage(part,knee,twig+UP*30,y*41,-UP*14,UP*28,i//4%4,1)
            continue
        branch(part,[p,knee,q,twig],[5.6,3.91,2.54,.56],5,(.57,.23),.074)
        for k in range(3):
            s=knee+(q-knee)*(.12+.42*k)
            tip=s+x*26+y*(-1)**k*u(11,54)+UP*u(-33,21)
            fork=tip+y*13+UP*u(-12,33)
            branch(part,[s,tip,fork],[1.92,1.12,.34],3,(.47,.31),.034)
            if i%4==0:
                foliage(part,tip,fork+x*47,x*28,UP*6,y*19,(i+k)%4,2)


def bake(key):
    kind,builder={'N01':(1,pine),'N02':(2,alder),'N03':(4,snag)}[key]
    folder=Path('Assets/Environment/Work')/key/'V01'
    for far in (False,True):
        save(key,kind,lambda part,r:builder(part,r,far),far,painter=paint)
    sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'Validation/Alpes'))
    from verify_forest import read
    export=folder/'Export'
    near,distant=[read(export/f'SM_{key}{suffix}.glb') for suffix in ('','_LOD1')]
    assert near[0]==distant[0] and distant[1]<=400 and distant[1]<near[1]<=5200
    assert near[2][1]<0<near[3][1] and distant[2][1]<0<distant[3][1]
    assert abs(near[3][1]-distant[3][1])<near[3][1]*.10
    (folder/'Textures').mkdir(exist_ok=True)
    (folder/'Textures'/f'T_{key}_Foliage.png').write_bytes(near[0])
    for suffix in ('','_LOD1'):
        (export/f'SM_{key}{suffix}.glb').replace(export/f'{key}{suffix}.glb')


if __name__=='__main__':
    for item in sys.argv[1:] or ['N01','N02','N03']:
        bake(item)
