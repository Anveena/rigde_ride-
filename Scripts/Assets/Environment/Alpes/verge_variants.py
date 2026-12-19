"""Original Alpes roadside plant patches. Work in RH Z-up cm and export Y-up metres."""
from math import cos, pi, sin, sqrt
from random import Random
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter

from mesh import Part, WORK, export
from wild_groundcover import grass_tile, floor_tile, leaf, tint
from understory import frond, pad
from canopy_trees import UP, axis


SPECIES = {
    'N11': ('长叶禾草', '草甸和林缘的低矮草丛', 'grass_medium_01'),
    'N12': ('白花草甸', '湿润路肩上的白花、伴生宽叶草与禾草', 'shrub_01'),
    'N13': ('林下蕨丛', '树荫中的幼蕨和成熟下垂叶', 'fern_02'),
    'N14': ('越橘矮灌丛', '林缘的新梢、分叉老茎与越橘果', 'shrub_01'),
    'N15': ('林床枯枝堆', '倒木周边的断枝、枯叶和针叶层', None),
}


def umbel(im, r):
    # Viewed from above. Compound umbels carry little open, five-petalled
    # florets and tightly packed cream buds, with space between the heads.
    d = ImageDraw.Draw(im)
    u = r.uniform
    for i in range(17):
        a = 2.39996*i
        f = 367*sqrt(i/17)
        x,y = 512+f*cos(a),512+f*sin(a)
        d.line([(512,512),(x,y)],(116,128,70),11)
        for j in range(24):
            theta = 2.39996*j
            px = x+107*sqrt(j/24)*cos(theta)
            py = y+107*sqrt(j/24)*sin(theta)
            tone = tint((229,224,201),u(.72,1.07))
            if j>4:
                for k in range(5):
                    ang = k*2*pi/5+theta
                    cx,cy = px+14*cos(ang),py+14*sin(ang)
                    radius = u(9,17)
                    d.ellipse([cx-radius,cy-radius,cx+radius,cy+radius],tint(tone,u(.85,1.08)))
            d.ellipse([px-10,py-10,px+10,py+10],tint((215,195,112),u(.8,1.12)))


def shoot(im, r, fruit=False):
    d = ImageDraw.Draw(im)
    u = r.uniform
    def stem(t):
        return np.array([512+34*sin(t*4),1030-917*t])
    for i in range(10):
        d.line([tuple(stem(i/10)),tuple(stem((i+1)/10))],(99,110,58),19-i)
    for i in range(11):
        sign = (-1)**i
        t = i*.08+.09
        p = stem(t)
        q = p+[sign*u(185,365)*(1.21-.55*t),-u(103,169)]
        d.line([tuple(p),tuple(q)],(107,119,54),10)
        for j in range(4):
            f = .22+j*.22
            start = p+(q-p)*f
            tip = start+[sign*u(83,142),(-1)**j*u(62,135)-28]
            tip = np.clip(tip,[60,31],[961,968])
            tone = (74,112,51) if fruit else (71,112,73)
            leaf(d,start,tip,u(33,54),tint(tone,.74+.33*t+u(-.1,.16)),r)
        if fruit and i in (2,3,6,8):
            for j in range(3):
                cx,cy = p+(q-p)*.47+[j*28,u(-28,43)]
                for k,(col,rad) in enumerate([((26,26,46),31),((53,58,89),26),((92,108,142),12)]):
                    d.ellipse([cx-rad-5*k,cy-rad-5*k,cx+rad-5*k,cy+rad-5*k],col)
                d.ellipse([cx+5,cy-5,cx+19,cy+8],(29,24,27))


def atlas(key):
    im = Image.new('RGBA',(2048,2048))
    rng = np.random.default_rng(int(key[1:])+945)
    r = Random(int(key[1:])+73)
    for tile in range(4):
        patch = Image.new('RGBA',(1024,1024))
        if key=='N15':
            floor_tile(patch,tile,r,rng)
        elif key=='N13':
            patch = frond(43*tile+81,tile==3).resize(patch.size,Image.Resampling.LANCZOS)
        elif key=='N12' and tile==3:
            umbel(patch,r)
        elif key=='N14' or (key=='N12' and tile==2):
            shoot(patch,r,key=='N14' and tile==2)
        else:
            grass_tile(patch,(0,2,3,1)[tile],r)
        if key in ('N11','N12','N14') and tile==0:
            # Opaque ribbon dedicated to the real geometry stems.
            d = ImageDraw.Draw(patch)
            for x in range(92):
                tone = (110,86,59) if key=='N14' else (136,151,80)
                d.line([(x,0),(x,1023)],tint(tone,r.uniform(.82,1.1)),1)
        a = np.array(patch)
        if key!='N15':
            detail = rng.normal(size=(1024,1024)).astype('f')
            grain = detail*.033+gaussian_filter(detail,4)*.54+gaussian_filter(detail,13)*1.84
            falloff = np.interp(np.arange(1024),[0,330,850,1023],[1.15,1.04,.79,.6])
            value = 1. if key=='N12' and tile==3 else falloff[:,None]
            a[:,:,:3] = np.clip(a[:,:,:3]*(value+grain)[:,:,None],0,255)
        im.paste(pad(Image.fromarray(a)),(tile%2*1024,tile//2*1024))
    return im


def fan(part,tile,p,end,side,bow,twist,cuts,crease=0):
    # A full length camber and a shallow fold across the central vein.
    rows = []
    left = .103 if tile==0 and part.name not in ('N13','N15') else .012
    for j in range(cuts+1):
        t = j/cuts
        center = p+(end-p)*t+bow*sin(t*pi)
        row = []
        for s in ([-1,0,1] if crease else [-1,1]):
            u = .5*(1-s)*left+.5*(1+s)*.988
            pos = center+s*(side+t*twist)+UP*abs(s)*crease*sin(pi*t)
            row.append((pos,((tile%2+u)*.5,(tile//2+.988-.976*t)*.5)))
        rows.append(row)
    part.grid(rows,flip=True)


def stem(part,path,width,sides=3,pale=False):
    start = len(part.verts)
    part.tube(path,width,sides)
    for i in range(start,len(part.verts)):
        p,(u,v),*rest = part.verts[i]
        if part.name=='N15':
            part.verts[i] = (p,((.017 if pale else .27)+u*.19,.48-.46*v))
        else:
            part.verts[i] = (p,(.007+u*.031,.48-.46*v))


def meadow(part,far,flowers):
    r = Random(3397 if flowers else 4241)
    u = r.uniform
    count = 69 if flowers else 96
    for i in range(count):
        a = i*2.39996
        f = sqrt(i/count)
        radial,side = axis(a+u(-.27,.27))
        p = np.array([cos(a)*56,sin(a)*37,0])*f-UP*u(3,7)
        tile = r.choice((0,0,1,1) if flowers else (0,1,2,2,3))
        h = (54 if flowers else 42)*u(.74,1.25)*(1-.51*f*f)
        tip = p+UP*h+radial*u(4,16)+[5.,-5.,0.]
        wing = side*u(8,15)
        twist = radial*u(-7,7)+UP*u(-3,3)
        if not far or i%3!=2:
            fan(part,tile,p,tip,wing*(1.2 if far else 1.),UP*5-radial*5,twist,1 if far else 3)
    if not flowers:
        # Individual fine, twisted blades emerge above the mass of smaller stems.
        if far:
            return
        for i in range(156):
            a = i*2.39996
            radial,side = axis(a)
            p = np.array([u(-51,51),u(-31,31),-2.])
            length = u(14,38)
            lean = u(.23,.86)
            rows = []
            for j in range(5):
                t = j/4
                q = p+radial*(length*lean*t*t)+UP*length*(t-.62*lean*t**3)
                width = (.51-.48*t**2)*(side*cos(t)+radial*sin(t))
                rows.append([(q-width,(.009,.47-.45*t)),(q+width,(.034,.47-.45*t))])
            part.grid(rows,flip=True)
        return
    for i in range(15):
        a = i*2.39996
        radial,side = axis(a)
        base = np.array([cos(a)*41,sin(a)*25,0])*sqrt(i/15)-5*UP
        top = base+radial*u(5,16)+UP*(84-22*(i/15)+u(-8,6))
        elbow = base*.42+top*.58+side*u(-5,5)
        if not far or i%3!=2:
            stem(part,[base,top] if far else [base,elbow,top],[.45,.28] if far else [.38,.31,.19])
            for j in range(1 if far else 4):
                out,left = axis(a+j*2.39996)
                center = base+(elbow-base)*(.35+.24*j)
                fan(part,2,center,center+out*17+UP*19,left*11,UP*4,left*2,1 if far else 3)
            for j in range(1 if far else 3):
                out,left = axis(a+j*2.39996)
                center = top if j==0 else top+out*9-UP*(j*5)
                if j:
                    stem(part,[top-UP*17,center],[.24,.12])
                radius = 10 if far else 6.3-j*.67
                fan(part,3,center-out*radius-UP*3,center+out*radius-UP*3,left*radius,
                    UP*3,UP*(j-1),2 if far else 4,-2 if not far else 0)


def ferns(part,far):
    for j,(x,y,size) in enumerate([(0,0,1.),(-28,18,.59),(33,-13,.46)]):
        for i in range(24 if j==0 else 14):
            r = Random(612+i+47*j)
            u = r.uniform
            a = i*2.39996+j
            out,side = axis(a)
            f = (i+.5)/(24 if j==0 else 14)
            if far and i%3==1:
                continue
            p = np.array([x,y,-5])+out*(6*f)
            span = (17+35*f)*size
            end = p+out*span+UP*((81-65*f)*size)+side*u(-12,12)
            fan(part,i%4,p,end,side*size*u(13,19),
                size*(UP*(9+21*f)-out*6),size*(UP*u(-9,9)+out*u(-6,6)),
                4 if far else 9,0 if far else u(3,7))


def bilberry(part,far):
    for i in range(15):
        r = Random(888+i)
        u = r.uniform
        a = 2.39996*i
        out,side = axis(a)
        p = np.array([u(-23,23),u(-18,18),-7.])
        end = p+out*u(13,32)+UP*u(41,72)
        knee = p*.53+end*.47+side*u(-9,8)
        if far and i%3==2:
            continue
        stem(part,[p,knee,end],[1.17,.72,.32],3 if far else 5)
        for j in range(6):
            radial,left = axis(a+j*2.39996)
            center = knee+(end-knee)*(.2*j)
            tip = center+radial*u(16,29)+UP*u(7,21)
            wing = left*u(11,18)+UP*u(-7,7)
            if far and j%2==0:
                continue
            if not far:
                stem(part,[center,tip],[.47,.15])
            fan(part,(i+j)%4,center,tip,wing*(1.28 if far else 1),UP*4,radial*4,
                2 if far else 4,0 if far else 3.)


def windfall(part,far):
    # Half-buried weathered wood with broken side branches and papery bark.
    for i in range(5):
        r = Random(9532+i)
        u = r.uniform
        out,side = axis(u(-.62,.48))
        p = np.array([u(-62,-39),u(-21,14),-2.])
        end = p+out*u(84,132)+UP*(11 if i==0 else 1)
        mid = .46*end+.54*p+side*u(-9,9)+UP*u(6,11)
        stem(part,[p,mid,end],[u(3,5),3.3,1.6],4 if far else 9,i==3)
        for j in range(4):
            root = mid+(end-mid)*(.216*j)
            tip = root+out*u(7,19)+side*(-1)**j*u(8,23)+UP*u(-6,12)
            if not far:
                stem(part,[root,tip],[1.38,.64],5)
                stem(part,[tip,tip+out*5+UP*2],[.58,.12],3,True)
    for i in range(54):
        r = Random(473+i)
        out,side = axis(i*2.39996)
        p = np.array([r.uniform(-60,60),r.uniform(-34,34),.6])
        radius = r.uniform(13,23)
        fan(part,1+i%3,p-out*radius-UP*3,p+out*radius-UP*3,side*radius,
            UP*r.uniform(4,7),UP*2,2 if far else 4,0 if far else -3)


def build(key):
    directory = WORK/key/'V01'
    textures = directory/'Textures'
    textures.mkdir(parents=True,exist_ok=True)
    atlas(key).save(textures/f'{key}_BaseColor.png',compress_level=3)
    for lod in range(2):
        part = Part(key,key,mask=True,both=True)
        if key in ('N11','N12'):
            meadow(part,lod,key=='N12')
        else:
            {'N13':ferns,'N14':bilberry,'N15':windfall}[key](part,lod)
        export(key,'Verge',lod,[part],{'Root':[0,0,0]})
        folder = directory/'Export'
        path = folder/f'SM_{key}_Verge_LOD{lod}.glb'
        final = folder/(key+('_LOD1' if lod else '')+'.glb')
        path.replace(final)


if __name__=='__main__':
    for code in sys.argv[1:] or SPECIES:
        build(code)
