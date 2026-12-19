"""Build a standalone ALP1 + TRL2 scene. No third party data or packages."""
from pathlib import Path
from math import sin, cos
from random import Random
from struct import Struct, pack
from zlib import crc32
from functools import lru_cache
import sys
import json

OUT = Path(sys.argv[1])
OUT.mkdir(exist_ok=True, parents=True)
rng = Random(1024)
# Each lip falls exactly on a fine-grid edge. A continuous grade transition
# before each lip avoids a second takeoff at the base of the ramp.
course = json.loads((Path(__file__).resolve().parents[3] / 'Assets/Maps/StylePark/World.json').read_text(encoding='utf8'))
LIPS = tuple(lip / 100 for _, lip in course['stations'])
FINISH = course['finishX'] / 100
FACES = course["stationGrades"]
if len(LIPS) != len(FACES):
    raise ValueError("Each station needs an approach grade and a landing grade")
DIVIDER = course["snowFromY"] / 100
RUNOUT = FINISH + 50
BRAKE = FINISH - 15

@lru_cache(maxsize=None)
def profile(x):
    z, start, grade = 0., 0., -.105
    if x < 0:
        return max(-9.,x)*grade
    for lip,(up,down) in zip(LIPS,FACES):
        floor = lip-14
        if x <= floor:
            return z + (x-start)*grade
        z += (floor-start)*grade
        d = min(10.5,x-floor)
        z += d*grade + .5*(up-grade)*d*d/10.5
        if x <= lip:
            return z + max(0.,x-lip+3.5)*up
        z += up*3.5
        start,grade = lip,down
    return z + (min(x,BRAKE)-start)*grade + max(0.,min(x,RUNOUT)-BRAKE)*.045

def ground(x,y):
    offset = max(0.,abs(y)-15.,-x-15.,x-RUNOUT)
    z = profile(x)
    if not offset:
        return z
    rough = sin(x*.021+y*.016)+.5*cos(y*.074-x*.018)+.23*sin(.13*x+.045*y)
    peak = .40 + .21*sin(.005*x+.002*y)+.12*cos(.009*y-.003*x)
    return z + min(1200,offset)*peak + min(1,offset/52)*rough*(4.+.08*min(800,offset))

def nature(x,y,z):
    lum = int(9*sin(.068*x+.073*y)+8*cos(y*.135-x*.082))
    if z>175+32*sin(x*.011):
        return (211+lum,224+lum,235+lum)
    if z>80:
        return (99+lum,108+lum,117+lum)
    return (52+lum,89+lum,71+lum)

def tile(x,y):
    z=ground(x,y)
    y -= DIVIDER
    if abs(y)>14 or x < -10 or x>FINISH+35:
        return (round(z*100),0,165,*nature(x,y,z))
    # Local colour controls use the natural TRL2 material. The riding lanes
    # share the exact same surface profile on the two sides.
    lum = 148+rng.randrange(23)
    rgb = (183,133,93) if y<0 else (208,229,243)
    if abs(y)==0 or abs(y)>=13:
        rgb = (28,49,62)
    if abs(y)==12.25 or abs(y)==.875:
        rgb = (251,191,69) if y<0 else (22,183,198)
    if abs(y)==10.5 and x%7==0:
        rgb=(249,245,214)
    for lip in LIPS:
        delta=lip-x
        if delta in (0,.875):
            rgb=(252,91,38)
        elif 2.6<delta<12 and (delta-abs(abs(y)-6.125)*.5)%3.5<.875 and 2<abs(y)<10.5:
            rgb=(255,228,129) if y<0 else (23,151,193)
        elif -40<delta<-4 and (-delta)%7==0 and 9<abs(y)<12:
            rgb=(40,61,77)
    if FINISH-.75<=x<FINISH+1.875:
        rgb=(242,241,232) if (int(x/.875)+int(y/.875))%2 else (14,22,33)
    # The shared mountain renderer leaves the guide shoulder clear on
    # trail nodes. Mark the post sockets so no guide sticks block the snow.
    mat=4 if y==5.25 and x>=0 and x%17.5==0 else 0
    return (round(z*100),mat,lum,*rgb)

def make():
    main=bytearray()
    node=Struct('<i4B').pack
    for w,h,d,x0,y0 in [(1009,757,14.,7056,5292),(513,769,3.5,5040,-196)]:
        for j in range(h):
            y=y0-d*j
            for i in range(w):
                x=x0-d*i
                z=ground(x,y)
                main.extend(node(round(z*100),*nature(x,y,z),255))
    line=[(i*250,0) for i in range(course["finishX"]//250 + 1)]
    trees=[]
    for side in (-1,1):
        for i in range(1300):
            x=rng.uniform(-90,545)
            y=side*(19+rng.random()**1.4*183)
            if ground(x,y)<116:
                trees.append((round(x*100),round(y*100)))
    for x,y in line+trees:
        main.extend(pack('<ii',x,y))
    crc=crc32(main)
    (OUT/'StylePark.bin').write_bytes(pack('<4sIII',b'ALP1',len(line),len(trees),crc)+main)

    tiles=[(i,j) for i in range(476,506) for j in range(375,381)]
    fine=bytearray()
    for i,j in tiles:
        fine.extend(pack('<HH',i,j))
    for i,j in tiles:
        for v in range(17):
            for u in range(17):
                x=7056-i*14-u*.875
                y=5292-j*14-v*.875
                z,mat,light,r,g,b=tile(x,y)
                # Give both adjacent tiles the same deterministic albedo.
                if u in (0,16) or v in (0,16):
                    light=158
                fine.extend(pack('<i5B',z,mat,light,r,g,b))
    (OUT/'StylePark.trails').write_bytes(pack('<4s5I',b'TRL2',crc,len(tiles),0,0,crc32(fine))+fine)
    print('ALP1 %08x TRL2 %08x'%(crc,crc32(fine)))

if __name__=='__main__':
    make()
