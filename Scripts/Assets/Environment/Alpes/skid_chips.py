"""Low scattered, fractured schist. Run from project root with NumPy/SciPy/Pillow."""
from io import BytesIO

import numpy as np
from PIL import Image
from scipy.ndimage import zoom
from scipy.spatial import ConvexHull
from mesh import gltf, unit
from relief_outcrops import write


def surface(rng):
    """Oxidised flakes, silvery quartz and matte grit. Each quadrant has its own tint."""
    n=512
    y,x=np.indices((n,n),dtype='f')/n

    def noise(a,b):
        return zoom(rng.standard_normal((b,a)),(n/b,n/a),order=1)

    rust=noise(9,10)
    grit=noise(267,249)
    fine=noise(512,512)
    joint=noise(17,42)+.43*noise(40,98)
    veins=np.exp(-np.square((noise(8,14)+.053*joint)/.066))
    lamina=np.sin(191*y+24*x+3*noise(17,42)+.6*grit)
    value=8*noise(29,14)+5*lamina+9*grit+6*fine+25*veins+6*joint
    palette=np.array([[[154,148,135],[174,166,149]],[[139,139,135],[158,151,144]]])
    paint=palette[(y*2).astype(int),(x*2).astype(int)]+value[...,None]+rust[...,None]*[7,3,-5]
    buffer=BytesIO()
    Image.fromarray(paint.clip(80,233).astype('uint8')).save(buffer,format='PNG')
    return buffer.getvalue()


def chip(rng, size, height, sides, top):
    """A skewed rim, a tilted upper facet and a deep, hidden ground anchor."""
    a=2*np.pi*(np.arange(sides)+rng.uniform(-.17,.17,sides))/sides
    ring=np.stack([np.cos(a),np.sin(a)],axis=-1)
    ring*=rng.uniform(.76,1.12,(sides,1))
    bottom=-rng.uniform(.071,.107)
    # Place the rim slightly below the surface. Even a single visible chip
    # must cross the contact plane on its own, without relying on its neighbours.
    rim=np.column_stack([ring,rng.uniform(-.022,.013,sides)])
    offset=rng.uniform(-.21,.21,2)
    if top>1:
        cap=ring[np.floor(np.arange(top)*sides/top).astype(int)]*.73+offset
        lift=cap@rng.uniform(-.025,.025,2)
        crown=np.column_stack([cap,height+lift-lift.max()])
    else:
        # One tilted upper plane rather than a pointed pyramid on the tiny flakes.
        rim[:,2]=height*np.array([1.,rng.uniform(.53,.95),rng.uniform(-.49,.48),rng.uniform(.34,.95)])
        crown=np.empty((0,3))
    points=np.vstack((rim,crown,[0,0,bottom]))
    points[:,:2]*=[size/2,size*rng.uniform(.48,.89)/2]
    angle=rng.uniform(-np.pi,np.pi)
    c,s=np.cos(angle),np.sin(angle)
    points[:,:2]=points[:,:2]@np.array([[c,s],[-s,c]])
    hull=ConvexHull(points)
    tri=points[hull.simplices]
    a,b,c=tri.transpose(1,0,2)
    flip=(np.cross(b-a,c-a)*hull.equations[:,:3]).sum(1)<0
    tri[flip]=tri[flip,::-1]
    return tri


def make():
    rng=np.random.default_rng(4057)
    pieces=[]
    centres=[]
    # Four shallow discrete fans surround a broken central scatter.
    fans=[(-.47,.19),(.43,-.18),(-.87,-.31),(.84,.43)]
    for i in range(69):
        if i<9:
            size=rng.uniform(.202,.31)
            height=.109 if i==0 else rng.uniform(.069,.099)
            sides,top=5,4
        elif i<30:
            size=rng.uniform(.119,.20)
            height=rng.uniform(.036,.066)
            sides,top=4,2
        else:
            size=rng.uniform(.058,.132)
            height=rng.uniform(.018,.038)
            sides,top=4,0
        for attempt in range(60):
            if i<32 or (i%2 and attempt<6):
                x,y=np.asarray(fans[i%4])+rng.normal(0,[.179,.127])
            else:
                x,y=rng.uniform([-1.2,-.701],[1.2,.701])
            if abs(x)>1.17 or abs(y)>.69:
                continue
            if all((x-cx)**2+(y-cy)**2 > (.292*(size+d))**2 for cx,cy,d in centres):
                break
        centres.append((x,y,size))
        pieces.append(chip(rng,size,height,sides,top)+[x,y,0])
    bounds=np.array([(p[:,:,2].min(),p[:,:,2].max()) for p in pieces])
    assert bounds[:,0].max()<-.07 and bounds[:,1].min()>.017
    assert .03<bounds[:,1].mean()<.07 and bounds[:,1].max()<=.11
    print('Pieces, minimum burial, mean / max exposure (m):',
          len(pieces),-bounds[:,0].max(),bounds[:,1].mean(),bounds[:,1].max())
    tri=np.concatenate(pieces)
    assert len(tri)<=650
    points=tri.reshape(-1,3)
    points[:,:2]-=(points[:,:2].max(0)+points[:,:2].min(0))*.5
    points[:,:2]*=np.array([2.5,1.5])/np.ptp(points[:,:2],axis=0)
    a,b,c=tri.transpose(1,0,2)
    ns=unit(np.cross(b-a,c-a))
    axes=np.array([[1,2],[0,2],[0,1]])[np.abs(ns).argmax(axis=1)]
    uv=np.take_along_axis(tri,axes[:,None,:],axis=2)
    offset=0
    for piece in pieces:
        area=uv[offset:offset+len(piece)]
        area-=area.mean(axis=1,keepdims=True)
        area*=.209/np.abs(area).max()
        area+=rng.integers(0,2,2)*.5+.25
        offset+=len(piece)
    return (gltf(points),gltf(np.repeat(ns,3,axis=0)),uv.reshape(-1,2),
            np.arange(len(points)).reshape(-1,3),[surface(rng)])


if __name__=='__main__':
    write('K04',make())
