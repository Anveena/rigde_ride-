"""Tileable 6.4 m patches of split clay, frost cracks and gritty road shoulders."""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, map_coordinates

dest=Path(__file__).resolve().parents[3]/'Assets/Maps/Alpes/Traverse/Textures'
rng=np.random.default_rng(17031)
n=2048
y,x=np.indices((n,n),dtype='f')


def noise(h,w):
    return map_coordinates(rng.normal(size=(h,w)).astype('f'),(y*(h/n),x*(w/n)),order=1,mode='grid-wrap')


def blur(data,r):
    return gaussian_filter(data,r,mode='wrap')


def bake():
    mask=Image.new('L',(n,n))
    draw=ImageDraw.Draw(mask)

    def tile(points,width,ink):
        # Reproduce the parts outside one tile on the opposite border.
        low=np.ceil(-points.max(0)/n-width/n).astype(int)
        high=np.floor(1-points.min(0)/n+width/n).astype(int)
        for i in range(low[0],high[0]+1):
            for j in range(low[1],high[1]+1):
                xy=(points+[n*i,n*j]).ravel().tolist()
                if width:
                    draw.line(xy,ink,width)
                else:
                    draw.polygon(xy,ink)

    def split(p,a,length,width,depth):
        direction=a
        left=length
        while left>0:
            a=.66*a+.34*direction+rng.normal(0,.44)
            run=rng.uniform(5.,19.)
            q=p+run*np.array([np.cos(a),np.sin(a)])
            mid=(p+q)*.5+rng.normal(0,1.45,2)
            t=left/length
            tile(np.array([p,mid,q]),max(1,round(width*t**.45)),int(92+152*t**.34))
            if depth and rng.random()<.15:
                split(q,a+rng.choice([-1.,1.])*rng.uniform(.66,1.35),left*rng.uniform(.16,.59),width*.62,depth-1)
            p=q
            left-=run

    for _ in range(54):
        p=rng.uniform(0,n,2)
        angle=rng.uniform(-np.pi,np.pi)
        size=rng.lognormal(4.95,.61)
        for j in range(rng.integers(2,4)):
            split(p,angle+j*2.49,size*rng.uniform(.52,1.1),rng.uniform(1.,5.4),2)
    fracture=np.array(mask,dtype='f')/255.
    mask.paste(0,(0,0,n,n))
    # Windrows of angular gravel mixed with an irregular, much finer population.
    for _ in range(190):
        centre=rng.uniform(0,n,2)
        drift=rng.normal(size=(2,2))*[51,22]
        for j in range(rng.integers(24,115)):
            p=centre+rng.standard_normal(2)@drift
            r=min(20,rng.lognormal(1.05,.77))
            a=np.arange(6)*np.pi/3+rng.random()*np.pi
            points=p+np.stack((np.cos(a),np.sin(a)),1)*(rng.uniform(.66,1.3,(6,1))*r)
            tile(points,0,int(rng.integers(60,255)))
    clast=blur(np.array(mask,dtype='f')/255.,.61)
    sand=rng.standard_normal((n,n),dtype='f')
    clay=noise(11,9)*.6+noise(47,53)*.25+noise(245,283)*.18
    broken=np.clip(.82+.5*clay+.18*noise(82,79),0,1.)
    seam=blur(fracture,.55)*broken
    edge=blur(seam,3.2)
    chip=clast-blur(clast,3.8)
    pits=np.minimum(0.,sand+1.3)
    relief=1.35*clay+.38*sand+1.0*pits+4.7*clast+3.8*blur(clast,2.2)-10.8*seam-4.3*edge
    relief=blur(relief,.71)
    slope=[(np.roll(relief,-1,i)-np.roll(relief,1,i))*n/12800 for i in (1,0)]
    normal=np.stack((-slope[0],slope[1],np.ones_like(sand)),2)
    normal/=np.linalg.norm(normal,axis=2,keepdims=True)
    mineral=.5+.11*clay+.11*sand+.13*pits+.37*chip+.19*clast
    packed=np.stack((seam+.89*edge,mineral,.48+.21*clay+.48*clast-.18*seam),2)
    # Neutral midtone variations are multiplied into each existing soil colour.
    for name,data in (('Masks',packed),('Normal',.5+.5*normal)):
        pixels=np.rint(255*np.clip(data,0,1)).astype('u1')
        Image.fromarray(pixels).save(dest/f'T_Fissure_{name}.png',compress_level=3)
        print(name,pixels.std((0,1)))
    print('fractured fraction',np.mean(seam>.12))


if __name__=='__main__':
    bake()
