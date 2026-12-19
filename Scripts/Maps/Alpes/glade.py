"""Vary herb height on the lower slope and feather out the windthrow clearings."""
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
import habitat
from habitat import terrain, tex, height, ease, station, centre_tree, surface, sample

dest=habitat.dest.parent/'Glade'


def previous(key):
    return np.fromfile(habitat.dest/(key+'.bin'),'<f4').reshape(-1,9)


def inclined(p):
    valid,h,dx,dy,pix=terrain.ground(p)
    q=p[~valid]
    h[~valid]=height(q)
    dx[~valid]=(height(q+[.07,0])-height(q-[.07,0]))/.14
    dy[~valid]=(height(q+[0,.07])-height(q-[0,.07]))/.14
    return valid,h,dx,dy,pix


def runners(p,rng,grass):
    # Short runs across the fall line and around existing brush, separated
    # by open soil. These are never seeded from a camera or race waypoint.
    _,h,dx,dy,_=inclined(p)
    slope=np.hypot(dx,dy)
    lower=ease((106-h)/164)
    fallen=terrain.records[terrain.records[:,0]==5,1:3]*.01
    opening=1-ease((cKDTree(fallen).query(p)[0]-12)/78)
    chance=lower*(.08+.58*opening+.12*ease((slope-.34)/.38))
    chosen=np.flatnonzero(rng.random(len(p))<chance)
    n=len(chosen)
    count=rng.integers(1,5 if grass else 4,n)
    ix=np.repeat(chosen,count)
    angle=np.arctan2(-dx[ix],dy[ix])+np.repeat(rng.normal(0,.96,n),count)
    across=np.column_stack((np.cos(angle),np.sin(angle)))
    order=np.arange(len(ix))-np.repeat(np.cumsum(count)-count,count)
    along=(.37+order*.35 if grass else .61+order*.58)*rng.uniform(.83,1.22,len(ix))
    along*=np.repeat(rng.choice([-1.,1.],n),count)
    return p[ix]+across*along[:,None]+rng.normal(0,.33 if grass else .38,(len(ix),2))


def bake(key,atlas,bank,trunks):
    rng=np.random.default_rng(200412+int(key[1:]))
    grass=key=='N11'
    old=previous(key)
    parent=old[:,:2].astype(float)*.01
    young=runners(parent,rng,grass)
    if grass:
        # The edges of bilberry and bracken patches shelter short fine shoots.
        scrub=np.vstack([previous(k)[:,:2] for k in ('N13','N14')]).astype(float)*.01
        scrub=scrub[rng.random(len(scrub))<.26]
        young=np.vstack((young,scrub+rng.normal(0,.68,scrub.shape)))
    else:
        # Low woody shoots shelter between grass clumps beside openings.
        # Break up the long rows of grass that form on concave banks.
        herbs=previous('N11')
        herbs=herbs[herbs[:,2]<6200,:2].astype(float)*.01
        fern,field,crown=sample(atlas,herbs)
        gaps=herbs[rng.random(len(herbs))<(.055+.11*fern+.068*crown)*(1-.6*field)]
        offshoot=np.repeat(gaps,rng.integers(1,4,len(gaps)),axis=0)
        young=np.vstack((young,offshoot+rng.normal(0,.88,offshoot.shape)))
    p=np.vstack((parent,young))
    valid,h,dx,dy,pix=inclined(p)
    distance,k=centre_tree.query(p)
    s=station[k]
    ok=(np.hypot(dx,dy)<1.04)&(h<345)&(~valid|(pix[:,18]<75))
    ok&=(s<6850)|(s>7180)|(distance>46)
    ok&=(s<10195)|(distance>22)
    ok&=distance>(1.62 if grass else 2.60)
    ok&=terrain.shortcut.query(p,distance_upper_bound=2.)[0]>1.18
    ok&=terrain.features.query(p,distance_upper_bound=2.)[0]>.73
    ok&=trunks.query(p,distance_upper_bound=1.)[0]>.36
    keep=np.flatnonzero(ok)
    pairs=cKDTree(p[keep]).query_pairs(.228 if grass else .49,output_type='ndarray')
    ok[keep[pairs[:,1]]]=False
    seedling=np.flatnonzero(ok)>=len(old)
    p,h,dx,dy,distance=p[ok],h[ok],dx[ok],dy[ok],distance[ok]
    near=(distance<3.7)&valid[ok]
    h[near]=surface(p[near],bank)[0]
    fern,field,crown=sample(atlas,p)
    forest=ease((158-h)/212)
    # Spatially coherent changes in habit instead of scaling entire clumps
    # uniformly. The tallest blades occur in crowded, sheltered colonies.
    x,y=p.T
    wind=.44*np.sin(.54*x+.68*y)+.3*np.sin(1.23*y-.96*x)+.26*np.cos(2.01*x+1.18*y)
    crowded=1-ease((cKDTree(p).query(p,k=3)[0][:,2]-.6)/1.38)
    height_factor=ease(.24+.45*field+.21*crowded-.18*crown+.46*wind)
    age=np.ones(len(p))
    age[~seedling]=old[ok[:len(old)],6:8].mean(1)
    age[seedling]=rng.uniform(.35,.78,seedling.sum())
    age*=np.where(seedling,.57+.43*ease((distance-1.52)/2.16),1.)
    # Favour contours on steep ground, but do not line up adjacent groups.
    blend=forest*ease(np.hypot(dx,dy)/.6)
    yaw=np.arctan2(-dx,dy)+rng.normal(0,.92,len(p))+(1-blend)*rng.uniform(-np.pi,np.pi,len(p))
    yaw+=np.pi*rng.integers(0,2,len(p))
    if grass:
        length=age*rng.uniform(.73,1.29,len(p))
        width=age*rng.uniform(.60,1.08,len(p))*(1.-.09*forest)
        tall=age*rng.uniform(.67,1.28,len(p))*(.61+.53*height_factor)*(1.-.44*forest)
        tall*=np.where(seedling,.85,1.)
        tall*=1.+.21*forest*wind
        sink=.008+.008*age
        follow=1.
    else:
        length=age*rng.uniform(.73,1.29,len(p))
        width=age*rng.uniform(.58,1.20,len(p))
        tall=age*rng.uniform(.71,1.22,len(p))*(.58+.49*fern+.23*wind+.18*crowded)
        sink=.013+.032*age
        follow=.66
    along=dx*np.cos(yaw)+dy*np.sin(yaw)
    cross=dy*np.cos(yaw)-dx*np.sin(yaw)
    pitch=follow*np.arctan(along)
    roll=-follow*np.arctan(cross/np.sqrt(1+along**2))
    rows=np.column_stack((p*100,(h-sink)*100,np.degrees(roll),np.degrees(pitch),
                          np.degrees(yaw),length,width,tall)).astype('<f4')
    if not np.isfinite(rows).all() or (rows[:,6:]<=0).any():
        raise ValueError(key)
    rows.tofile(dest/(key+'.bin'))
    print(key,len(rows),'young',sum(seedling),'min clearance',round(distance.min(),2))
    for zone,m in [('meadow',h>120),('forest',h<0)]:
        print(zone,'median scale',np.median(rows[m,6:],axis=0).round(2))


if __name__=='__main__':
    dest.mkdir(parents=True,exist_ok=True)
    fields=np.asarray(Image.open(tex/'T_Habitat_Masks.png'))
    bank=np.asarray(Image.open(tex/'T_Shoulder_Masks.png'))
    wood=cKDTree(np.vstack([terrain.trees.data]+[previous(k)[:,:2]*.01 for k in ('N01','N02','N03')]))
    sources={'N11':dest,'N14':dest}
    for key in sources:
        bake(key,fields,bank,wood)
    habitat.imprint(fields,sources,'T_Glade_Masks.png')
