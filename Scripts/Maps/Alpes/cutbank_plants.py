"""Drape the Glade plants on the Cutbank lattice and expose the eroded face."""
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

import road_banks as base
import cutbank as bank


SOURCE={'Glade':'N11 N14','Habitat':'N12 N13 N15 N31 N32 N33 N34',
        'Banks':'N21','Outcrop':'N22'}


def drape(rows,mask,key,extra=False):
    # The original planting heights use varying root depths. Move each by
    # the change in the rendered surface, keeping mature stems less tilted.
    xy=rows[:,:2].astype(float)*.01
    on_bank=base.centre_tree.query(xy,distance_upper_bound=4.1)[0]<4.1
    where=np.flatnonzero(on_bank)
    p=xy[where]
    h,valid,s,d,active,rise,soil,cover,forest=bank.surface(p,mask)
    if not valid.all():
        raise ValueError(key+' outside fine surface')
    if extra:
        rows[where,2]=h*100-(.38 if key=='N21' else .54)
    else:
        rows[where,2]+=(h-base.surface(p,mask)[0])*100
    # Leave a mix of exposed mineral face and sparse shoots below the sod.
    if not extra and key in ('N31','N32'):
        recovery=base.ease((soil-.06)/.65)
        health=.38+.78*recovery*(.57+.43*cover)
        rows[where,6:]*=health[:,None]
    # Approximate the support plane across this footprint rather than the
    # gradient of a single triangle. The UE rotator is roll, pitch, yaw.
    ids=np.flatnonzero(active>0)
    indices=where[ids]
    p=p[ids]
    yaw=np.deg2rad(rows[indices,5].astype(float))
    axis=np.column_stack((np.cos(yaw),np.sin(yaw)))
    length={'N31':.19,'N32':.15,'N33':.29,'N34':.22}.get(key,.32)

    def slope(direction,reach):
        offset=direction*reach[:,None]
        return (bank.surface(p+offset,mask)[0]-bank.surface(p-offset,mask)[0])/(2*reach)

    along=slope(axis,np.clip(length*rows[indices,6],.048,.44))
    across=slope(base.normal(axis),np.clip(.118*rows[indices,7],.044,.23))
    follow={'N12':.76,'N13':.76,'N14':.66}.get(key,1.)
    rows[indices,3]=-follow*np.degrees(np.arctan(across/np.sqrt(1+along**2)))
    rows[indices,4]=follow*np.degrees(np.arctan(along))


def ledges(rng):
    # Locate the steepest climb across each short transect on the actual
    # triangles. Sample turf and exposed inclusions on opposite sides of it.
    k=np.flatnonzero((base.station>5640)&(base.station<10225))
    k=np.repeat(k,2)
    side=np.tile([-1.,1.],len(k)//2)
    axis=base.direction[k]
    outward=base.normal(axis)*side[:,None]
    origin=base.centre[k]+axis*rng.uniform(-.24,.24,(len(k),1))
    spans=np.linspace(.58,1.62,17)
    xy=origin[:,None]+spans[None,:,None]*outward[:,None]
    z=bank.rise_at(xy.reshape(-1,2)).reshape(len(k),-1)
    grade=z[:,2:]-z[:,:-2]
    edge=1+np.argmax(grade,axis=1)
    # Modulate patches along the trail and decorrelate the two sides.
    s=base.station[k]
    patch=np.sin(.74*s+1.57*side)+.58*np.cos(1.83*s-1.3*side)
    valid=(z.max(axis=1)>.065)&(grade.max(axis=1)>.031)
    return (v[valid] for v in (origin+outward*spans[edge,None],axis,outward,patch))


def fringe(key,ledges,rows,mask,rng):
    face,axis,outward,patch=ledges
    stone=key=='N21'
    short=key=='N31'
    # Anchor each clump independently along the contour. N31's crushed
    # blades point along local +X, directed back over the exposed cut.
    count=rng.integers(1,4 if stone else 8,len(face))
    ids=np.repeat(np.arange(len(face)),count)
    a=axis[ids]
    b=outward[ids]
    distance=rng.normal(-.017 if stone else .153 if short else .289,
                        .062 if stone else .084,len(ids))
    p=face[ids]+a*rng.normal(0,.154,(len(ids),1))+b*distance[:,None]
    # Check the rounded XY used by the engine, particularly at protected gaps.
    p=(p*100).astype('<f4').astype(float)*.01
    _,valid,_,d,active,rise,soil,cover,_=bank.surface(p,mask)
    ok=valid&(d>.103)&(active>.48)&(rise>.046)
    if stone:
        ok&=(soil<.53)&(patch[ids]<.37)
        chance=.24+.57*(1-cover)
    else:
        ok&=(soil>(.42 if short else .65))&(patch[ids]>-.81)
        chance=.31+.69*cover
    ok&=rng.random(len(ids))<chance
    radius=.104 if short else .163 if stone else .19
    ok&=cKDTree(rows[:,:2]*.01).query(p,distance_upper_bound=radius)[0]>radius
    keep=np.flatnonzero(ok)
    pairs=cKDTree(p[keep]).query_pairs(radius,output_type='ndarray')
    ok[keep[pairs[:,1]]]=False
    n=int(ok.sum())
    new=np.zeros((n,9),dtype='<f4')
    new[:,:2]=p[ok]*100
    direction=-b[ok] if short else a[ok]
    yaw=np.arctan2(direction[:,1],direction[:,0])+rng.normal(0,.47,n)
    if not short:
        yaw+=np.pi*rng.integers(0,2,n)
    new[:,5]=np.degrees(yaw)
    if stone:
        new[:,6:]=rng.uniform([.076,.095,.20],[.208,.25,.51],(n,3))
    elif short:
        new[:,6:]=rng.uniform([.46,.76,1.05],[.94,1.35,2.18],(n,3))
    else:
        new[:,6:]=rng.uniform([.45,.46,.76],[.97,1.14,1.52],(n,3))
    drape(new,mask,key,extra=True)
    return new


def bake():
    rng=np.random.default_rng(210318)
    mask=np.asarray(Image.open(base.tex/'T_Shoulder_Masks.png'))
    lips=tuple(ledges(rng))
    for version,keys in SOURCE.items():
        for key in keys.split():
            folder = base.stage if version == 'Banks' else base.root/'Saved/Maps/Alpes/Placement'/version
            src = folder/(key+'.bin')
            rows=np.fromfile(src,'<f4').reshape(-1,9)
            original=len(rows)
            drape(rows,mask,key)
            if key in ('N21','N31','N32'):
                rows=np.vstack((rows,fringe(key,lips,rows,mask,rng)))
            if not np.isfinite(rows).all() or (rows[:,6:]<=0).any():
                raise ValueError(key+' transforms')
            if key.startswith('N3'):
                p=rows[:,:2].astype(float)*.01
                h,valid,_,d,active,*_=bank.surface(p,mask)
                depth=h*100-rows[:,2]
                if not valid.all() or d.min()<=.09 or active.min()<=.42 or depth.min()<0 or depth.max()>=1:
                    raise ValueError(key+' contact')
            rows.tofile(bank.stage/(key+'.bin'))
            print(key,len(rows),'new',len(rows)-original,flush=True)


if __name__=='__main__':
    bake()
