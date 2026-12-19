"""Bake cosmetic habitat clusters from actual Rush triangles, centimetre positions."""
from pathlib import Path
import struct
import numpy as np
from scipy.spatial import cKDTree
from trails import bed

root=Path(__file__).resolve().parents[3]
src=root/'Saved/Maps/Alpes/Rush'
dest=root/'Saved/Maps/Alpes/Placement/Outcrop'
rng=np.random.default_rng(171014)
data=(src/'Alpes.bin').read_bytes()
tag,n,nt,crc=struct.unpack_from('<4sIII',data)
points=np.frombuffer(data,'<i4',offset=16+8*(757*1009+513*769)).reshape(-1,2)*.01
guide=points[:n]
dem=np.frombuffer(data,'<i4',offset=16,count=2*757*1009)[::2].reshape(757,1009)*.01
trees=cKDTree(points[n:])
dist=np.r_[0,np.cumsum(np.linalg.norm(np.diff(guide,axis=0),axis=1))]
buf=(src/'Alpes.trails').read_bytes()
v,code,count,objects,forks,check=struct.unpack_from('<4s5I',buf)
if tag!=b'ALP1' or len(points)!=n+nt or code!=crc or v!=b'TRLB':
    raise ValueError('Expected matching Rush base and trail grids')
table=np.full((756,1008),-1,dtype=int)
tiles=np.frombuffer(buf,'<u2',offset=24,count=count*2).reshape(-1,2)
table[tiles[:,1],tiles[:,0]]=np.arange(count)
off=24+count*4
nodes=np.frombuffer(buf,'u1',offset=off,count=count*289*23).reshape(count,17,17,23)
z=nodes[:,:,:,:4].copy().view('<i4')[...,0]*.01
records=np.frombuffer(buf,'<i4',offset=off+count*289*23,count=objects*6).reshape(-1,6)
segments=[]
for _,x1,y1,x2,y2,_ in records:
    length=np.hypot(x2-x1,y2-y1)*.01
    segments.append(np.linspace([x1,y1],[x2,y2],int(length*2)+2)*.01)
features=cKDTree(np.concatenate(segments))
shortcut=cKDTree([7056,5292]-(tiles[(t:=np.nonzero(nodes[:,:,:,4]==4))[0]]*16+np.stack((t[2],t[1]),1))*.875)


def ground(xy):
    # Match FTrails::Sample, including the diagonal shared by both triangles.
    grid=([7056,5292]-xy)/14
    u,v=grid.astype(int).T
    tile=table[v,u]
    q=(grid-grid.astype(int))*16
    i,j=q.astype(int).T
    fx,fy=(q-q.astype(int)).T
    a,b,c,d=z[tile,j,i],z[tile,j,i+1],z[tile,j+1,i],z[tile,j+1,i+1]
    first=fx+fy<=1.
    h=np.where(first,a+(b-a)*fx+(c-a)*fy,d+(c-d)*(1-fx)+(b-d)*(1-fy))
    dx=np.where(first,a-b,c-d)/.875
    dy=np.where(first,a-c,b-d)/.875
    pix=nodes[tile,np.rint(q[:,1]).astype(int),np.rint(q[:,0]).astype(int)]
    return tile>=0,h,dx,dy,pix


def cluster(key,start,end,rate,near,far,spread,group,scale,depth,bank=False):
    # Long, broken drifts following one side at a time. Centroids can fall
    # outside the fine tiles. Upper fans continue on the coarse DEM.
    k=int(rate*(end-start))
    centres=rng.uniform(start,end,k)
    signs=rng.choice([-1.,1.],k)
    across=near+(far-near)*rng.random(k)**1.6
    repeats=rng.integers(1,2*group,k)
    s=np.repeat(centres,repeats)+rng.normal(0,spread*2.2,repeats.sum())
    lateral=np.repeat(signs*across,repeats)+rng.normal(0,spread,len(s))
    base=np.stack([np.interp(s,dist,col) for col in guide.T],axis=1)
    ix=np.clip(np.searchsorted(dist,s),1,n-2)
    tangent=guide[ix+1]-guide[ix-1]
    tangent/=np.linalg.norm(tangent,axis=1)[:,None]
    normal=np.stack((-tangent[:,1],tangent[:,0]),axis=1)
    xy=base+lateral[:,None]*normal
    ok,h,dx,dy,pix=ground(xy)
    talus=key in ('N23','N24')
    if talus:
        # Beyond the race patches these two high-altitude bands never reach
        # the inset valley grid. Sample the same diagonal on the 14 m mesh.
        u,v=(([7056,5292]-xy[~ok])/14).T
        if ((u>=144)&(u<=272)&(v>=392)&(v<=584)).any():
            raise ValueError('Talus inside valley inset')
        h[~ok]=bed(dem,u,v)
        dx[~ok]=(bed(dem,u-.01,v)-bed(dem,u+.01,v))/.28
        dy[~ok]=(bed(dem,u,v-.01)-bed(dem,u,v+.01))/.28
        pix[~ok]=0
        ok[:]=True
    size=rng.uniform(*scale,len(s))
    is_tree=key.startswith('N0')
    large=key in ('N23','N24','N25') or is_tree
    avoid=6.6 if large else 2.65 if key=='N22' else 1.58 if key!='N21' else .79
    # Use nearest point on the guide as well as the intended offset at bends.
    along=np.linspace(0,dist[-1],int(dist[-1]*2))
    line=cKDTree(np.stack([np.interp(along,dist,col) for col in guide.T],axis=1))
    centre_distance=line.query(xy)[0]
    ok&=(centre_distance>avoid)&(shortcut.query(xy)[0]>(3.5 if large else 1.1))
    ok&=(features.query(xy)[0]>(3.6 if large else .58))
    ok&=(s<6870)|(s>7160)|((centre_distance>5.12)&(centre_distance<6.3)&(key=='N11'))
    ok&=(pix[:,21]<(14 if large else 200 if key=='N21' else 91))
    ok&=(np.hypot(dx,dy)<(.69 if is_tree else 1.08))
    if large:
        ok&=(pix[:,4]==0)
    if is_tree:
        ok&=trees.query(xy)[0]>2.6
        ok&=h<170
    if key.startswith('N1'):
        ok&=(pix[:,18]<75)&(h<350)
    if bank:
        ok&=((dx*normal[:,0]+dy*normal[:,1])*np.sign(lateral)>-.07)|(rng.random(len(s))<.27)
    if talus:
        # Outcrops emerge on one side of a gully, with long gaps between
        # exposures. Break up the aligned row at the edge of the ride tiles.
        fan=np.sin(s*.027+lateral*.084)+.59*np.cos(s*.065-lateral*.038)
        ok&=(fan>-.45)&((centre_distance>13.)|(fan>.61))
    # Blue-noise thinning within a species keeps common plants from stacking.
    keep=np.flatnonzero(ok)
    radius=3.3 if is_tree else 1.72 if large else .43 if key=='N22' else .33
    pairs=cKDTree(xy[keep]).query_pairs(radius,output_type='ndarray')
    ok[keep[pairs[:,1]]]=False
    angle=np.arctan2(tangent[:,1],tangent[:,0])+rng.normal(0,.47,len(s)) if key.startswith('N2') else rng.uniform(-np.pi,np.pi,len(s))
    phi=np.cos(angle)*dx+np.sin(angle)*dy
    cross=-np.sin(angle)*dx+np.cos(angle)*dy
    follow=.07 if is_tree else .81 if key in ('N12','N13','N14') else 1.
    pitch=np.arctan(phi)*follow
    roll=-np.arctan(cross/np.sqrt(1+phi**2))*follow
    sizes=size[:,None]*rng.uniform([.94,.83,.82],[1.10,1.13,1.22],(len(s),3))
    if talus:
        sizes[:,2]*=.71+.17*np.cos(lateral*.83+s*.42)
        sizes[:,0]*=1.24
    transforms=np.column_stack((xy*100,(h-depth*size)*100,np.degrees(roll),np.degrees(pitch),np.degrees(angle),sizes))[ok]
    if not len(transforms) or not np.isfinite(transforms).all():
        raise ValueError(key)
    print(key,len(transforms),'minimum clearance',round(centre_distance[ok].min(),2))
    return transforms.astype('<f4')


def bake():
    dest.mkdir(parents=True,exist_ok=True)
    rows={}
    def scatter(key,*args):
        rows.setdefault(key,[]).append(cluster(key,*args))
    scatter('N01',6170,10230,.44,7.7,23,2.7,3,(.76,1.31),.23,True)
    scatter('N02',6330,10220,.52,7.4,18,2.9,3,(.61,1.25),.18)
    scatter('N03',7410,10200,.084,7.8,22,3.,2,(.72,1.32),.17)
    scatter('N11',5680,10280,1.14,1.57,9.1,.98,7,(.54,1.43),.013)
    scatter('N12',5870,7480,.78,1.9,10.4,1.27,6,(.55,1.24),.018)
    scatter('N13',7180,10230,.79,2.1,10.9,1.32,5,(.66,1.21),.025)
    scatter('N14',6320,10230,.46,3.4,14.,1.74,4,(.60,1.42),.038)
    scatter('N15',7210,10220,.77,2.1,13.,1.2,3,(.58,1.22),.007)
    scatter('N21',1770,6040,.74,1.4,9.,.88,5,(.56,1.28),.004)
    scatter('N21',5960,10250,.22,1.1,3.8,.61,3,(.36,.78),.003)
    scatter('N22',1850,6020,.52,3.1,12.,1.4,4,(.57,1.23),.025,True)
    scatter('N23',2310,5890,.37,9.,96.,5.4,4,(.66,2.04),.44,True)
    scatter('N24',120,3170,.33,9.,64.,4.6,4,(.72,1.94),.17,True)
    scatter('N25',6100,10140,.19,7.2,14.,1.86,3,(.61,1.36),.07)
    for key,parts in rows.items():
        np.concatenate(parts).tofile(dest/(key+'.bin'))


if __name__=='__main__':
    bake()
