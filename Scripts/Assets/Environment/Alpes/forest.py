"""L272 uprooted spruce and a standing race tree derived from Foliage01."""
from math import pi, sin, cos
from random import Random
import numpy as np
from mesh import Part, export, site, unit

TAU = pi*2
A, B = site(272)
length = np.linalg.norm((B-A)[:2])
dz = B[2]-A[2]
RA, RB = site(271)
axis = unit((RB-RA)[:2])
delta = A-(RA+RB)*.5
socket = np.array([axis@delta[:2], axis[1]*delta[0]-axis[0]*delta[1], delta[2]])


def log(lod):
    bark, wood = Part('A01', 'Bark'), Part('A01', 'Break')
    sides, steps = [(44, 84), (28, 42), (14, 14)][lod]
    rows = []
    centers = []
    for j in range(steps+1):
        t = j/steps
        r = 37*(1-.27*t)
        center = np.array([length*t, 3*sin(t*TAU), t*dz+r])
        centers.append(center)
        row = []
        for i in range(sides+1):
            a = i*TAU/sides
            furrow = .025*sin(9*a+t*6)+.022*sin(5*a+.3)+.011*cos(19*a+t*9)
            split = (sin(7*a)+.7*cos(13*a)+.45*cos(17*a))*1.42
            p = center+[split*(t**55-(1-t)**55), r*cos(a)*(1+furrow), r*sin(a)*(1+.59*furrow)]
            row.append((p, (t*1.65, i/sides)))
        rows.append(row)
    bark.grid(rows, True)
    for j in [0, -1]:
        wood.cap([v[0] for v in rows[j][:-1]], centers[j], j == 0)
    for i, (t, a, size) in enumerate([(.36, .39, 12), (.72, 3.25, 16), (.91, .22, 8),
                                       (.55, 2.85, 11), (.25, -.32, 9), (.62, .05, 7), (.84, 2.81, 6)]):
        if i >= [7, 5, 2][lod]:
            break
        r = 37*(1-.27*t)
        start = [length*t, 3*sin(t*TAU), t*dz+r]
        path = [start+np.array([size*k*.52, cos(a)*(r+size*k), sin(a)*(r+size*k)]) for k in (-.8, 0, .49, 1)]
        bark.tube(path, [size*f for f in (.95,.57,.36,.29)], [12,8,4][lod], wood, .13)
    # Torn cambium tongues along the broken tip.
    for i in range([12, 5, 1][lod]):
        a = .16+i*2.41
        path = [centers[-1]+np.array([k, cos(a)*24, sin(a)*24]) for k in (-10, 0, 4+i%5)]
        wood.tube(path, [2.6, 1.8, .18], [6,4,3][lod], wood, .18)
    export('A01', 'Bark', lod, [bark, wood], dict(Ground_A=[0,0,0], Ground_B=[length,0,dz],
           Cut_A=centers[0], Cut_B=centers[-1]), feature=272, pair='L272')


def roots(lod):
    mud, bark = Part('A02','Loam'), Part('A01','Bark')
    sides, steps = [(54, 36), (32, 21), (16, 9)][lod]
    rows = []
    for j in range(steps+1):
        t = j/steps
        lat = (t-.5)*3.06
        row = []
        for i in range(sides+1):
            a = i*TAU/sides
            d = .07*sin(7*a+2*lat)+.052*cos(11*a-7*lat)+.058*sin(17*a+21*lat)*sin(9*a-13*lat)
            z = 110+134*sin(lat)
            rx = (88-37*t)*min(1, 1.3*cos(lat))
            p = [-21*t+rx*cos(a)*(1+d), 94*sin(a)*cos(lat)**.72*(1+d), z+cos(lat)*d*44]
            row.append((p, (2*i/sides, 1-t)))
        rows.append(row)
    mud.grid(rows, True)
    for j in (0,-1):
        mud.cap([v[0] for v in rows[j][:-1]], [-21 if j else 0,0,245 if j else -24], j == 0)
    rng = Random(271)
    for i in range([28, 20, 11][lod]):
        a = i*2.39996
        back = i%3 == 1
        start = rng.uniform(9, 21)
        tip = rng.uniform(119, 146)
        bends = [rng.uniform(-1, 1) for _ in range(12)]
        path, radii = [], []
        for j in range(10):
            t = j/9
            b = a+.19*sin(t*7+i)+.065*bends[j]
            r = tip*t
            x = (-1 if back else 1)*(78-36*t*t+12*bends[j])-12*t
            z = (110 if back else 49+69*t)+r*sin(b)*.92-18*t**5
            path.append(np.array([x, r*cos(b), max(-23, min(241, z))]))
            radii.append(start*(1-t)**1.7+1)
        path[0] = np.array([-37,0,108]) if back else socket+[0,0,37]
        ids = [list(range(10)), [0,2,4,5,7,9], [0,3,6,9]][lod]
        bark.tube([path[k] for k in ids], [radii[k] for k in ids], [8,7,4][lod], bark, .62)
        if lod < 2:
            for j in ([4,6,8] if lod == 0 else [6]):
                branch = [path[j]+np.array([8*sin(k*3), k*25*sin(a), -k*min(25+14*cos(a),path[j][2]+26)]) for k in (0,.32,.63,1)]
                bark.tube(branch, [4.1,3,1.9,.39], 5, bark, .22)
    export('A02','Loam',lod,[mud,bark],dict(Base=[0]*3,Top=[0,0,245], LogGround=socket, LogCenter=socket+[0,0,37]),
           pair='L272', feature=271, logYawRelativeDeg=.019)


def spruce(lod):
    # Original Foliage01 four-quadrant spray UVs and spiral tier distribution.
    wood = Part('A01', 'Bark')
    foliage = Part('B01','Sprays', True, True)
    rng = Random(47289)
    up = np.array([0.,0.,1.])
    wood.tube([up*z for z in (-65,0,260,650,880,1080,1210,1260)],
              [18,18,18,18,12,8,4,1], [14,9,5][lod], wood, 4.4)
    tiers = [22, 21, 10][lod]
    for level in range(tiers):
        t = level/(tiers-1)
        z = 174+1057*t
        count = [6,4,4][lod]
        for i in range(count):
            a = 2.39996*level+TAU*(i+rng.uniform(-.17,.17))/count
            ray = np.array([cos(a),sin(a),0])
            side = np.cross(up,ray)
            span = (181*(1-t)**.81+14)*rng.uniform(.77,1.12)
            origin = up*(z+rng.uniform(-11,11)*(1-t))
            rise = span*rng.uniform(-.21,.14)+24*t
            def stem(k):
                return origin+ray*(span*k)+up*(rise*k-.38*span*k*(1-k))
            if lod < 2:
                thickness = .022*span+.3
                wood.tube([stem(k) for k in ([0,.46,1] if not lod else [0,1])],
                          [thickness,thickness*.55,.27] if not lod else [thickness,.27], 4 if not lod else 3, wood, .4)
            pairs = [5,2,1][lod]
            for j in range(pairs+1):
                for sign in ([1,-1] if j < pairs else [0]):
                    k = (.57 if not sign else .06+.72*j/pairs) if lod < 2 else 0
                    root = stem(k)
                    scale = span*(1-.42*k)
                    tip = stem(1)+up*4 if not sign else root+scale*((.39+.31*lod)*ray+sign*side*rng.uniform(.32,.54)-up*rng.uniform(.08,.33))
                    width = (.225 if sign else .18)*scale*(1+1.17*lod)
                    across = unit(np.cross(up,tip-root))
                    for twist in ([0,1.16] if lod==0 and j%2==0 else [rng.uniform(-.61,.61) if not lod else (-1)**(i+j+level)*.83]):
                        w = width*(across*cos(twist)+up*sin(twist))
                        u,v = rng.randrange(2)*.5, rng.randrange(2)*.5
                        shade = rng.uniform(.63,.98)
                        foliage.grid([[(p+w*s, (u+.005+.49*f,v+.25+.243*s), [shade]*3)
                                      for s in (-1,1)] for f,p in enumerate((root,tip))])
    export('B01','Race',lod,[wood,foliage],dict(Base=[0]*3,Top=[0,0,1260]), source='Foliage01')


if __name__ == '__main__':
    for level in range(3):
        log(level)
        roots(level)
        if level < 2:
            spruce(level)
