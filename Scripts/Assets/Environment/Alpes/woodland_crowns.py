"""K01 fir and K02 birch. Run from Sports in the Alpes asset environment."""
from io import BytesIO
from math import sin, cos, pi
from random import Random

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

from woodland import UP, axis, bark, base_trunk, branch, foliage, save, tint, leaf


def paint(kind):
    atlas = Image.new('RGBA',(2048,2048))
    atlas.paste(bark(kind),(0,0))
    pine = kind == 1
    for tile in range(4):
        r = Random(5170+tile+kind*24)
        u = r.uniform
        image = Image.new('RGBA',(640,1024))
        ink = ImageDraw.Draw(image)
        hues = ([(56,83,65),(70,96,69),(58,83,71),(91,107,63)] if pine else
                [(89,115,67),(85,110,72),(105,125,67),(118,131,64)])
        def stem(t):
            return np.array([320+24*sin(t*6+tile),1017-t*948])
        for i in range(24):
            ink.line([tuple(stem(i/24)),tuple(stem((i+1)/24))],(83,68,48),max(2,17-i))
        count = 23 if pine else 16
        for i in range(count):
            sign = (-1)**i
            t = .06+.91*(i+u(-.24,.24))/count
            spread = (.96-.71*t*t if pine else .32+.68*sin(t*pi))
            length = u(169,248)*spread*(.55 if (tile+2*i)%9==0 else 1.)
            base = stem(t)
            end = base+[sign*length,-min(948*(1.-t),u(58,224))]
            ink.line([tuple(base),tuple(end)],(80,74,51),6)
            tone = tint(hues[tile],(.7+.43*t)*u(.79,1.18))
            for k in range(9):
                a = base+(end-base)*((k+1)/9)
                angle = -.63+(-1)**k*u(.23,.92)
                b = np.clip(a+np.array([sign*cos(angle),sin(angle)])*u(71,143),[56,55],[583,953])
                ink.line([tuple(a),tuple(b)],(63,74,48),5)
                if pine:
                    # Layer a dark rachis with paired ranks of sunlit needle tips.
                    ink.line([tuple(a),tuple(b)],tint(tone,.81),12)
                    for n in range(45):
                        p = a+(b-a)*(n/45)
                        phi = angle+(-1)**n*u(.64,1.42)
                        q = p+np.array([sign*cos(phi),sin(phi)])*u(15,37)
                        ink.line([tuple(p),tuple(q)],tint(tone,u(.60,1.23)+n*.004),r.randint(3,6))
                else:
                    for n in range(4):
                        p = a+(b-a)*((n+1)/4)
                        phi = angle+(-1)**n*u(.33,1.64)
                        ln = u(45,89)
                        q = p+np.array([sign*cos(phi),sin(phi)])*ln
                        leaf(ink,p,q,ln*u(.29,.41),tone,r)
        px = np.array(image)
        px[:10,:,3]=px[-6:,:,3]=px[:,:9,3]=px[:,-9:,3]=0
        idx = distance_transform_edt(px[:,:,3]==0,return_distances=False,return_indices=True)
        px[:,:,:3] = px[tuple(idx)][:,:,:3]
        atlas.paste(Image.fromarray(px),(768+640*(tile%2),1024*(tile//2)))
        print(kind,tile,round(float(px[:,:,3].mean()/255),3))
    stream = BytesIO()
    atlas.save(stream,format='PNG')
    return stream.getvalue()


def fir(part,r,far):
    u = r.uniform
    def core(z):
        t = max(0,(z-401)/1490)
        return np.array([95*t*t-19*sin(t*5),21*sin(t*7)-43*t,z])
    if far:
        branch(part,[core(z) for z in (-55,72,401,854,1420,1891)],[29,19,15,13,8,.9],5)
    else:
        base_trunk(part,Random(730),True)
        branch(part,[core(z) for z in (401,508,615,796,950,1132,1350,1510,1660,1810,1891)],
               [15,14.8,14.2,13.8,12.8,11,9,7.6,5.3,2.7,.9],12)
        dead = Random(551)
        for j in range(26):
            x,y = axis(j*2.39996)
            p = core(253+15*j+dead.uniform(-8,8))
            q = p+x*dead.uniform(19,38+2.64*j)-UP*dead.uniform(2,27)
            elbow = p*.48+q*.52+5*y-7*UP
            branch(part,[p,elbow,q],[3.3,2.,.67],4,span=.061)
            if j%2:
                branch(part,[elbow,q-6*x+17*y+7*UP],[1.91,.57],3,span=.047)
    # Sparse, uneven lower whorls and a wind-pruned sector on one side.
    for layer,count in enumerate((3,4,4,5,6,5,5,6,5,5,4,4,2)):
        t = layer/12
        for j in range(count):
            angle = 2*pi*j/count+layer*2.4+u(-.32,.32)
            x,y = axis(angle)
            p = core(628+1182*t+u(-23,23))
            span = (22+185*(1-t**1.89))*u(.77,1.20)*(1.-.28*max(0,cos(angle+.5)))
            if layer==0: span *= .73
            q = p+x*span+y*u(-22,22)+UP*(-48+110*t+u(-21,15))
            dip = UP*(-43+32*t)+y*u(-22,22)
            elbow = p*.51+q*.49+dip
            tile = r.choice((0,1,2,3) if t>.56 else (0,1,2))
            half = 12+.216*span
            if far:
                foliage(part,p,q,y*half*1.42+UP*18,dip,x*19,tile,2)
                if layer<9:
                    foliage(part,p*.37+elbow*.63,q+UP*(-68+46*t),UP*half+y*half*.81,dip*.43,x*8,tile,1)
                continue
            branch(part,[p,p*.76+q*.24+dip*.68,elbow,q],[3.8-1.8*t,2.6-t,1.6,.45],3,span=.054)
            foliage(part,p,q,y*half,dip,UP*28,tile,3)
            for side in (-1,1):
                for k in range(3):
                    # Pendulous combs of trailing secondary branches.
                    f = .23+.24*k
                    a = p*(1-f)+q*f+dip*sin(pi*f)
                    b = a+(q-p)*.25+side*y*half*(1.24-.23*k)+UP*(-80+69*t+11*k)
                    foliage(part,a,b,(x*.65+side*y*.15)*half,y*side*10-UP*9,UP*24,(tile+k)%4,2)
    # Interleave the shorter shoots growing around the leader. At distance
    # spend the upper whorls' vertical cards on a continuous central crown.
    for j in range(16 if far else 48):
        f = j/(15 if far else 47)
        x,y = axis(j*2.4+.47)
        z = 1270+469*f
        p = core(z)
        q = core(z+136)+x*(19+64*(1-f))+y*(8*sin(j))
        width = (49-23*f)*(1.53 if far else 1.)
        foliage(part,p,q,y*width,x*13,x*17,j%3,1 if far else 2)
    assert len(part.tris) <= (400 if far else 5200)


def birch(part,r,far):
    u = r.uniform
    fork = np.array([7.,3.,401.])
    if far:
        branch(part,[UP*-55,UP*48,fork],[30,19,15],6)
    else:
        base_trunk(part,Random(864),False)
    for i,point in enumerate(((53,-57,1087),(-153,79,935),(27,203,869),(193,27,703),(-51,-182,774))):
        x,y = axis(np.arctan2(point[1],point[0]))
        delta = point-fork
        knots = [fork,fork+.22*delta-18*x+19*y,fork+.54*delta+11*x+21*y,
                 fork+.79*delta+16*x-y*11,np.array(point)]
        if far:
            branch(part,knots[::2],[12,6,.85],4)
        else:
            branch(part,knots,[12 if i==0 else 9.,8.,6.,3.7,.92],8,span=.243)
        for j in range(7):
            node = 1+int(j/3)
            p = knots[node]+(knots[node+1]-knots[node])*(j%3+.22)/3
            a = (-1)**j*u(.27,1.5)
            d = x*cos(a)+y*sin(a)
            w = y*cos(a)-x*sin(a)
            q = p+d*u(73,148)+UP*u(31,119)
            elbow = p*.49+q*.51+w*u(-17,16)-UP*19
            if not far:
                branch(part,[p,elbow,q],[4.4,2.9,.77],4,span=.091)
            for n in range(4):
                tile = (j+n+i)%4
                side = (-1)**n
                root = elbow+(q-elbow)*(.17+.25*n)
                bud = root+w*u(25,72)*side+d*u(23,57)+UP*u(12,63)
                end = bud+d*u(32,77)+w*side*u(13,50)-UP*u(36,126)
                half = u(31,56)
                if far:
                    foliage(part,p,end,(w+UP*side*.79)*half*1.62,UP*44,d*24,tile,1)
                    continue
                branch(part,[root,bud,bud*.42+end*.58+UP*19],[2.11,1.48,.44],3,span=.049)
                foliage(part,root,bud+UP*22,w*half,UP*7,d*21,tile,2)
                foliage(part,bud,end,w*half,UP*28,UP*31,(tile+1)%4,2)
                foliage(part,bud,end-d*42+w*side*21,d*half*.85,w*19,UP*35,(tile+2)%4,2)
    assert len(part.tris) <= (400 if far else 5200)


if __name__=='__main__':
    for key,kind,tree in (('K01',1,fir),('K02',2,birch)):
        for distant in (False,True):
            save(key,kind,lambda part,r: tree(part,r,distant),far=distant,version='V02',painter=paint)

