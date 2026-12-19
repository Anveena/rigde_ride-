"""J01 wind-combed tussocks and J02 flower-bearing scrub. Centimetres."""
from io import BytesIO
from random import Random
from math import sin, cos
import numpy as np
from PIL import Image, ImageDraw
from wild_groundcover import UP, axis, spray, grass_tile, thicket_tile, wood
from understory import pad, write, Part


def atlas(key, original):
    img=Image.new('RGBA',(2048,2048))
    r=Random(6331)
    for i in range(4):
        im=Image.new('RGBA',(1024,1024))
        (grass_tile if key=='J01' or i==3 else thicket_tile)(im,i,r)
        if (key,i) in [('J01',3),('J02',2)]:
            d=ImageDraw.Draw(im)
            for cx,cy in [(381,174),(651,266),(520,117)]:
                d.line([(472,906),(cx-21,cy+205),(cx,cy)],(97,117,73),8)
                for j in range(12):
                    x,y=cx+r.randint(-97,97),cy+r.randint(-50,61)
                    d.line([(cx,cy+40),(x,y)],(130,133,76),4)
                    for k in range(5):
                        a=k*1.2566+j
                        v,w=x+11*cos(a),y+11*sin(a)
                        d.ellipse((v-10,w-9,v+10,w+9),r.choice([(227,224,197),(242,241,221),(171,177,164)]))
                    d.ellipse((x-6,y-6,x+6,y+6),(195,158,67))
        im=pad(im)
        if key=='J02' and i==0:
            im.paste(Image.open(BytesIO(original)).crop((0,0,42,512)).resize((84,1024)),(0,0))
        img.paste(im,(1024*(i%2),1024*(i//2)))
    buf=BytesIO()
    img.save(buf,format='PNG')
    return buf.getvalue()


def meadow(far):
    m=Part('J01','J01Mat',True,True)
    for i in range(33):
        u=Random(410+i).uniform
        d,w=axis(i*2.4)
        t=(i/33)**.65
        p=d*t*[116,77,0]-UP*8
        height=u(33,69)*(1-.43*t)
        for j in range(6):
            x,y=axis(j*2.4+i)
            a=p+x*u(3,17)
            tile=3 if j==1 and i%7==1 else (i+j)%3
            b=a+UP*height*u(.78,1.18)+x*u(4,17)+[7.,-2.,0.]
            span=y*u(12,19)
            if far and j>=3: continue
            spray(m,a,b,span*(1.48 if far else 1.),UP*4-x*7,UP*5-x*4,tile,2 if far else 3)
    return m


def scrub(far):
    m=Part('J02','J02Mat',True,True)
    for i in range(13):
        u=Random(246+i).uniform
        x,y=axis(i*2.4)
        a=x*u(8,38)-UP*10
        b=a+x*u(24,54)+UP*u(54,111)
        c=(a+b)*.5+y*u(-14,14)
        wood(m,[a,b] if far else [a,c,b],[1.65,.45] if far else [1.65,.94,.45],3 if far else 5)
        for j in range(6):
            d,w=axis(i*2.4+j*1.7)
            root=c+(b-c)*(j/6)
            end=root+d*u(23,49)+UP*u(15,41)
            width=u(14,25)
            if far and j%2: continue
            if not far and j%2: wood(m,[root,end],[.64,.09],3)
            spray(m,root,end,(w+UP*.4)*width*(1.55 if far else 1.),UP*8,-UP*12,
                  2 if j==4 and i%3 else (i+j)%2,2 if far else 3)
        for j in range(3 if not far else 1):
            root=a+x*(j*12)
            spray(m,root,root+UP*u(33,69)+x*14,y*(32 if far else 22),UP*7,-x*6,3,2)
    return m


if __name__=='__main__':
    write('J01',meadow,painter=atlas)
    write('J02',scrub,painter=atlas)
