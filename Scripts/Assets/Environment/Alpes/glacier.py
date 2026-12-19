"""Ice, event equipment and snow material coupons for Alpes."""
from math import pi, sin, cos, atan2, degrees
from random import Random
import numpy as np
from mesh import Part, export, site


def ice(lod, high):
    key, name, idx = ('C02','Pinnacle',96) if high else ('C01','Shelf',99)
    ice = Part('C01','Serac')
    a, b = site(idx)
    length = np.linalg.norm((b-a)[:2])
    dz = b[2]-a[2]
    h = 336 if high else 72
    # Interlocking fractured planes. Each station is (x, y, width, depth, height, x shear, y shear).
    pieces = ([(0,0,138,142,336,26,7),(-40,11,100,118,249,-19,3),
               (37,8,93,116,207,21,12),(14,-45,95,68,176,-20,-9),(-39,-36,74,62,121,-31,-8),
               (-23,45,69,75,154,-20,10),(50,-28,62,55,87,16,-17)] if high else
              [(77,0,144,117,72,1,0),(32,4,79,93,63,-1,6),(123,2,86,105,68,3,5),
               (58,-32,73,58,51,-5,-4),(139,-28,57,52,41,1,-3),(86,39,59,51,45,7,1)])
    rng = Random(idx)
    for i in range(10 if high else 8):
        t = i*2.39996
        pieces.append((72*cos(t)+(0 if high else 84), (68 if high else 48)*sin(t),
                       rng.uniform(20,38),rng.uniform(16,28),rng.uniform(29,84) if high else rng.uniform(14,34),
                       6*cos(t),7*sin(t)))
    sides, levels, limit = ([(18,8,17),(12,6,11),(6,4,6)] if high else
                            [(14,7,13),(10,5,8),(5,4,4)])[lod]
    for j,(cx,cy,w,d,peak,sx,sy) in enumerate(pieces[:limit]):
        rows=[]
        angle=j*1.763
        for k in range(levels+1):
            t = k/levels
            q = (1-.66*t**1.75 if high else 1-.28*t**3)*(1-.18*t**12)
            row=[]
            for m in range(sides+1):
                a=m*2*pi/sides
                r = q*(1+.082*cos(5*a+angle)+.038*sin(9*a+angle+t*4)+.033*cos(6*a-7*t))
                def facet(value):
                    return np.sign(value)*abs(value)**.73
                x = cx+t*sx+w*.5*facet(cos(a))*r
                y = cy+t*sy+d*.5*facet(sin(a))*r
                if not high:
                    x = max(-.5,min(length+.5,x))
                cut = (1-cos(a+angle))*.5
                z = -23+(peak+23)*t-peak*(.17 if high else .13)*cut*t**3
                if not high:
                    z += dz*x/length
                shade = .72+.27*min(1,t*1.6)+.01*cos(a*3)
                row.append(([x,y,z], (m/sides+j*.16, 1-t*peak/230), (shade**2,shade,1)))
            rows.append(row)
        ice.grid(rows, True)
        for k in (0,-1):
            center = [cx,cy,-23] if not k else [cx+sx,cy+sy,peak]
            if not high:
                center[2]+=dz*center[0]/length
            ice.cap([v[0] for v in rows[k][:-1]], center, k==0, .16)
    anchors = dict(Base=[0]*3,Top=[0,0,h]) if high else dict(Ground_A=[0]*3,Ground_B=[length,0,dz])
    export(key,name,lod,[ice],anchors,feature=idx)


def tape(lod):
    ribbon = Part('D01','Ribbon',both=True)
    steps = [40,20,2][lod]
    ribbon.grid([[([100*t, .48*sin(2*pi*t)*sin(pi*t), h-1.65*sin(pi*t)], (t,v))
                  for v,h in enumerate([79,61])] for t in np.linspace(0,1,steps+1)])
    origin, first = site(0)
    axis = first-origin
    yaw = atan2(axis[1],axis[0])
    def local(p):
        x,y,z = p-origin
        return [x*cos(yaw)+y*sin(yaw), y*cos(yaw)-x*sin(yaw), z]
    segments = []
    for j in range(8):
        a,b = site(j)
        x,y,z = b-a
        segments.append(dict(feature=j,start=local(a),end=local(b),yaw=degrees(atan2(y,x)-yaw),
                             rise=z,span=np.hypot(x,y)))
    export('D01','Ribbon',lod,[ribbon],dict(Ground_A=[0]*3,Ground_B=[100,0,0],Tie_A=[0,0,70],Tie_B=[100,0,70]),
           T01=segments,originUE=origin.tolist(),yaw_deg=degrees(yaw))
    post = Part('D02','Marker')
    profile = [(-32,5.9),(-30,6.5),(4,6.5),(7,6.2),(65,6.2),(66,6.5),(68,6.5),
               (69,6.1),(71,6.1),(72,6.5),(74,6.5),(75,6.2),(111,6.2),(113,6.5),(144,6.5),(146,5.4)]
    indices = [list(range(16)),[0,2,4,5,10,11,13,14,15],[0,3,14,15]][lod]
    n = [18,11,6][lod]
    rows=[]
    for i in indices:
        z,r = profile[i]
        rows.append([([r*cos(t*2*pi),r*sin(t*2*pi),z],(t,(146-z)/178)) for t in np.linspace(0,1,n+1)])
    post.grid(rows, True)
    for i in [0,-1]:
        post.cap([v[0] for v in rows[i][:-1]], [0,0,profile[i][0]], i==0,.003,(.5,.995 if i==0 else .005))
    export('D02','Flex',lod,[post],dict(Base=[0]*3,Top=[0,0,146],Tie=[0,0,70],Foot=[0,0,-32]))


def snow():
    for name in ['Packed','Powder','Groom','Rut']:
        w = 200 if name in ['Packed','Powder'] else 50
        plane=Part('E01',name)
        plane.grid([[([x,y,0],(i,1-j)) for i,x in enumerate((-w,w))] for j,y in enumerate((-200,200))])
        export('E01',name,0,[plane],dict(Base=[0]*3,SouthWest=[-w,200,0],NorthEast=[w,-200,0]))


if __name__ == '__main__':
    for level in range(3):
        ice(level,False)
        ice(level,True)
        tape(level)
    snow()
