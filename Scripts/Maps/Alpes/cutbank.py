"""Eroded uphill verge, short scree toes and broken turf on the lower trail."""
from functools import lru_cache
import numpy as np
from PIL import Image
import road_banks as base
from road_banks import ease, tex, ground, step, normal

stage=base.stage.parent/'AlpesCutbank'
sub=9
pitch=step/sub
stride=131072


def profile(p):
    s,d,active,_,_,cover,forest=base.profile(p)
    _,l,k=base.coords(p)
    x,y=p.T
    side=np.sign(l)
    # Follow the natural cross-slope, with a slower component describing
    # staggered terraces on the flatter valley floor. Preserve low exits.
    cross=np.tanh(6.5*base.grade[k])
    bias=.53*np.sin(s*.092)+.32*np.cos(s*.193+.51)+.15*np.sin(s*.337)
    high=ease(.50+side*(.62*cross+.49*bias))
    bank=.46*np.sin(.48*s+.92*side)+.32*np.cos(.83*s+2.4*side)+.22*np.sin(.25*s+.44*l)
    clod=.41*np.sin(x*5.68-y*3.75)+.32*np.cos(x*3.91+y*7.8)+.27*np.sin(x*14.5+y*4.26)
    # Dendritic runnels breach the lip and taper into the backslope.
    flow=.55*np.sin(s*.62+.58*side+.46*d)+.31*np.sin(.219*s-1.8*side)+.14*clod
    gully=ease((flow-.36)/.38)
    breach=ease((.42*np.cos(.181*s+1.5*side)+.58*bank-.24)/.43)
    # Stagger the lips along the road. The lower side recedes into a broad
    # apron, so a cross-slope section need not look like a drainage trench.
    scallop=.5+.3*np.sin(.91*s-.62*side)+.20*np.cos(2.51*s+.83*side)
    toe=.038+.115*bank+.062*clod+.19*gully+.22*scallop*(1-.62*high)
    run=.235+.24*(1-high)+.072*bank+.042*clod+.17*gully
    front=ease((d-toe)/run)
    # Separately vary the mineral face, the grass overhang and the long
    # wedge of colluvium behind it. Do not form a continuous paired berm.
    crest=toe+run
    shoulder=1-ease((d-crest)/(.93+high*1.47+.32*bank+.26*cover))
    crown=np.exp(-((d-crest-.095)/.24)**2)
    amplitude=(.12+.22*high+.046*forest+.046*bank+.032*clod)
    cut=front*shoulder*(amplitude*(1-.71*gully)*(1-.71*breach)+.042*crown*(.55+cover))
    # A shallow toe of detached material at the base of the bank.
    debris=ease((d+.085)/.17)*(1-ease((d-.14)/.31))*(.037+.026*clod+.018*bank)
    # Fade away before junctions, timber and structures, and keep the
    # entire central metre clear. Existing triangle displacement is retained.
    safe=ease((np.abs(l)-.54)/.16)*(1-ease((np.abs(l)-3.18)/.43))
    ramp=ease((.62-high)*1.56)
    wear=ease((.53*bank+.29*np.cos(.29*s+.86*side)+.18*clod+.36)/.69)
    extra=(cut+debris)*active*safe*(1.-ramp*(.98-.34*wear))*(1.-.62*gully)
    rise=np.clip(extra-.026,-.026,.455)
    soil=ease((d-crest+.115+.082*clod+.065*cover+.16*ramp)/.24)
    cover=ease(.12+.66*cover+.20*clod+.19*soil-.25*gully)
    return s,d,active,rise,soil,cover,forest


def vertices(p,mask):
    valid,h,*_=ground(p)
    s,d,active,rise,soil,cover,forest=profile(p)
    return h+base.depression(p,mask)+np.maximum(0,rise),valid,s,d,active,rise,soil,cover,forest


@lru_cache(maxsize=1)
def lattice():
    with np.load(stage/'bank_lattice.npz') as file:
        return file['keys'],file['offsets']


def rise_at(p):
    # Interpolate on the very triangles written to the GLBs, including
    # partly buried triangles along the cut. Analytic heights diverge on
    # sharp edges and would leave roots floating above the actual mesh.
    keys,offsets=lattice()
    grid=([7056.,5292.]-p)/pitch
    i,j=np.floor(grid).astype(np.int64).T
    x,y=grid.T-[i,j]
    first=x+y<=1
    address=i*stride+j
    def read(ids):
        ix=np.minimum(np.searchsorted(keys,ids),len(keys)-1)
        return np.where(keys[ix]==ids,offsets[ix],-.026)
    a=read(address+np.where(first,0,stride+1))
    b=read(address+stride)
    c=read(address+1)
    return a+(b-a)*np.where(first,x,1-y)+(c-a)*np.where(first,y,1-x)


def surface(p,mask):
    valid,h,*_=ground(p)
    s,d,active,_,soil,cover,forest=profile(p)
    rise=rise_at(p)
    return h+base.depression(p,mask)+np.maximum(0,rise),valid,s,d,active,rise,soil,cover,forest


def bake():
    stage.mkdir(parents=True,exist_ok=True)
    mask=np.asarray(Image.open(tex/'T_Shoulder_Masks.png'))
    parts=[]
    def record(keys,rise):
        parts.append((keys,rise.astype('<f4')))
    base.mesh(mask,output=stage,sub=sub,sample=vertices,record=record)
    ids,values=[np.concatenate(arrays) for arrays in zip(*parts)]
    keys,ix=np.unique(ids,return_index=True)
    if not np.allclose(values[ix[np.searchsorted(keys,ids)]],values,atol=.00001):
        raise ValueError('Seam height mismatch')
    np.savez(stage/'bank_lattice.npz',keys=keys,offsets=values[ix])
    lattice.cache_clear()
    print('Cutbank nodes',len(keys),'shared locations',len(ids)-len(keys))


if __name__=='__main__':
    bake()
