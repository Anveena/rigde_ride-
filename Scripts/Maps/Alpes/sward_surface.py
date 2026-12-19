"""Periodic alpine meadow, 4 m square, 2048 samples. Heights in millimetres."""
from math import sin, cos, tau
from pathlib import Path
from random import Random

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, map_coordinates


def bake():
    dest = Path(__file__).resolve().parents[3]/'Assets/Maps/Alpes/Traverse/Textures'
    dest.mkdir(exist_ok=True, parents=True)
    n = 2048
    rng = np.random.default_rng(31415)
    r = Random(936)
    u = r.uniform
    y,x = np.indices((n,n),dtype='f')/n

    def field(h,w):
        return map_coordinates(rng.standard_normal((h,w),dtype='f'),
                               [y*h,x*w], mode='grid-wrap',order=1)

    silt = field(436,521)
    chips = field(109,88)
    grain = rng.standard_normal((n,n),dtype='f')
    moisture = field(15,11)+.39*field(32,39)+.23*chips
    bare = np.clip(-1.15-.86*moisture-.24*silt,0.,1.)
    wind = .74*field(6,7)+.33*field(25,17)+.08*chips
    soil = np.array([37,52,38],dtype='f')+bare[...,None]*[44,16,16]
    soil += (6*chips+9*silt+4*grain)[...,None]
    rgba = np.zeros((n,n,4),dtype='u1')
    rgba[:,:,:3] = soil.clip(6,175)
    # Alpha is an intermediate microrelief plane, with higher tips on the
    # outer leaf layer. Every stroke reaching a seam is drawn on both edges.
    canvas = Image.fromarray(rgba)
    draw = ImageDraw.Draw(canvas)

    def pigment(rgb,k,depth):
        return tuple(min(248,int(c*k)) for c in rgb)+(depth,)

    def blade(cx,cy,ang,length,width,curve,clr,h,herb=False):
        dx,dy = cos(ang),sin(ang)
        left,right,mid = [],[],[]
        for j in range(7):
            f = j/6
            offset = curve*f*(1-f)*4
            a = cx+dx*f*length-dy*offset
            b = cy+dy*f*length+dx*offset
            w = width*(sin(f*tau*.5)**.72 if herb else .83+.39*f-1.19*f*f)
            mid.append((round(a),round(b)))
            left.append((round(a-dy*w),round(b+dx*w)))
            right.append((round(a+dy*w),round(b-dx*w)))
        draw.polygon(left+mid[::-1],pigment(clr,.81,h))
        draw.polygon(right+mid[::-1],pigment(clr,1.02,h+11))
        draw.line(mid[:4],pigment(clr,.72,h+3),1)
        draw.line(mid[3:],pigment(clr,1.21,h+19),1)

    def tile(px,py,seed,layer):
        # Keep the seed and integer translation for an exact toroidal copy.
        q = Random(seed)
        v = q.uniform
        sx,sy = px%n,py%n
        flow = wind[sy,sx]
        wet = moisture[sy,sx]
        straw = v(0,1)<.14-.13*wet
        if layer==2:
            length = v(19,47)
            for j in range(q.randint(6,11)):
                c = q.choice([(52,89,65),(66,93,60),(66,107,77),(71,94,67)])
                blade(px,py,j*2.4+v(-.4,.4),length*v(.58,1.1),v(3,8),v(-6,6),c,116,True)
            if q.random()<.16:
                for j in range(q.randint(2,5)):
                    a,b = px+q.randint(-14,14),py+q.randint(-14,14)
                    for k in range(6):
                        rx,ry = round(a+3*cos(k*tau/6)),round(b+3*sin(k*tau/6))
                        draw.ellipse((rx-2,ry-2,rx+2,ry+2),(177,185,161,151))
                    draw.ellipse((a-2,b-2,a+2,b+2),(167,139,53,152))
            return
        root = layer==0 and wet<-.85 and q.random()<.41
        for j in range(16 if not root else 5):
            a = flow+v(-1.2,1.2) if layer else v(0,tau)
            ln = v(31,88) if layer else v(13,57)
            color = q.choice([(81,112,73),(54,90,61),(66,100,69),(62,90,59)])
            if straw or q.random()<.09:
                color = (134,119,76)
            if root:
                color = (99,77,55)
            strength = v(.55,1.16) if layer else v(.45,.88)
            blade(px+v(-9,9),py+v(-9,9),a,ln,v(.76,2.1),v(-.19,.19)*ln,
                  [c*strength for c in color],q.randint(32,75)+layer*27)

    for layer, count in enumerate((3950,2370,444)):
        for i in range(count):
            a,b = r.randrange(n),r.randrange(n)
            if u(0,1)<bare[b,a]*(.48 if not layer else .94):
                continue
            for px in (a,a+n if a<124 else a-n):
                for py in (b,b+n if b<124 else b-n):
                    if -124<=px<n+124 and -124<=py<n+124:
                        tile(px,py,i+layer*10000,layer)

    paint = np.array(canvas,dtype='f')
    relief = paint[:,:,3]*.046 + 1.9*chips+.49*silt+3*moisture
    fine = gaussian_filter(relief,.82,mode='wrap')
    dy,dx = [(np.roll(fine,-1,axis)-np.roll(fine,1,axis))*n/8000. for axis in (0,1)]
    normal = np.stack((-dx,dy,np.ones_like(dx)),axis=-1)
    normal /= np.linalg.norm(normal,axis=-1,keepdims=True)
    alb = gaussian_filter(paint[:,:,:3],(.52,.52,0),mode='wrap')
    alb += (5*grain+6*chips+4*silt+6*moisture)[...,None]
    alb += np.array([59,79,61])-alb.mean(axis=(0,1),dtype=np.float64)
    for name,m in [('BaseColor',alb),('Normal',(1+normal)*127.5)]:
        pixels = m.round().clip(0,255).astype('u1')
        Image.fromarray(pixels).save(dest/f'T_Sward_{name}.png',compress_level=3)
        print(name,pixels.mean((0,1)),pixels.std((0,1)))


if __name__=='__main__':
    bake()
