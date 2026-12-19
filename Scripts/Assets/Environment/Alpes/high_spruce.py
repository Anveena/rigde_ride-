"""H03 high canopy spruce above windfalls. Authoring units are centimetres."""
from math import sin, pi
from random import Random
from canopy_trees import UP, axis, wood, spray, save, atlas


def stem(z):
    return UP*z + axis(1.09)[0]*((max(z-230,0)/1470)**1.45*49) + axis(2.4)[0]*(5*sin(z/226))


def geometry(part, lod):
    rng = Random(1403)
    u = rng.uniform
    # Thickened asymmetric root collar, with tapered, partly buried buttresses.
    levels = [(-53,29),(15,22),(410,16),(810,13),(1300,8),(1700,.8)]
    if not lod:
        levels = [(-53,31),(0,26),(21,22),(72,19),(190,17.6),(410,16),
                  (632,15),(810,13),(1085,11),(1300,8),(1540,4.8),(1700,.8)]
    wood(part,[stem(z) for z,_ in levels],[r for _,r in levels],5 if lod else 12)
    if not lod:
        for i in range(7):
            x,y = axis(i*2.4+u(-.25,.25))
            a = u(56,102)
            knee = x*34 + y*u(-8,8)+UP*5
            foot = x*.73*a + y*u(-14,14)-UP*3
            wood(part,[x*11+UP*u(36,61),x*19+UP*18,knee,foot,x*a-UP*24],
                 [6,11,8.6,5.5,1.8],5,.99,.74)
            if i%2:
                wood(part,[knee,foot+y*19,foot+y*34+x*18-UP*19],[5,3,.7],4,.96,.82)
        for i in range(23):
            x,y = axis(i*2.4+u(-.31,.31))
            z = 228+i*17.6+u(-13,13)
            start = stem(z)
            length = u(12,27) if z<400 else u(32,94)
            end = start+x*length + UP*u(-27,6)
            wood(part,[start,end],[3.2,.9],4,.97,.84)
            if length>47:
                wood(part,[.38*start+.62*end,end+y*19-UP*17],[1.8,.4],3,.86,.83)
    # Retain the same branch origins and gaps across both distances.
    for i in range(72):
        r = Random(17500+i)
        t = i/71
        z = 677+933*t+r.uniform(-16,16)
        x,y = axis(i*2.39996+r.uniform(-.39,.39))
        reach = (207*(1-t**1.6)+20)*r.uniform(.69,1.21)
        reach *= 1+.13*sin(i*2.4+.8)
        start = stem(z)
        vec = x*reach + y*r.uniform(-27,27)+UP*(109*t*t-29+r.uniform(-10,12))
        sag = -UP*(5+reach*.137)
        tile = r.choice([0,2,3] if t<.48 else [0,1,3])
        width = reach*.22+17
        if lod:
            if i%5==1:
                continue
            spray(part,start,vec,y*width*1.58,sag,tile,2,UP*29)
            if i%3:
                spray(part,start,vec-UP*12,UP*width*.85,sag,tile,1,y*19)
            continue
        if i%2==0:
            wood(part,[start,start+vec*.5+sag,start+vec*.88+sag*.42],
                 [3.6,2,.5],3,.84,.59)
        spray(part,start,vec,y*width,sag,tile,3,UP*r.uniform(-42,42))
        for side in (-1,1):
            for j in range(2 if i%3 else 3):
                f = .12+.235*j+r.uniform(0,.07)
                base = start+vec*f+sag*sin(pi*f)
                tip = vec*(.39-j*.044)+side*y*width*r.uniform(.64,1.3)-UP*width*r.uniform(.53,1.12)
                wing = (x*.39+y*side*.55+UP*.39)*width
                spray(part,base,tip,wing,-UP*11,(tile+j)%4,1 if j else 2,y*13)


if __name__ == '__main__':
    image = atlas(False)
    for level in (0,1):
        save('H03',False,level,image,version='V02',geometry=geometry)
