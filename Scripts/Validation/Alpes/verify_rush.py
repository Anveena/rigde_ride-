"""Check the TRLB obstacle layout on the exact baked TRLA riding surface."""
from verify_field import base,read
from verify_summit import GRID, VALLEY, ORIGIN, STEP
import numpy as np
from scipy.spatial import cKDTree

def check():
    old=read("Traverse",b"TRLA",23)
    new=read("Rush",b"TRLB",23)
    def objects(a):
        return np.frombuffer(a["items and forks"],'<i4',a["counts"][1]*6).reshape(-1,6)
    before,after=objects(old),objects(new)
    guide=np.frombuffer(new["ground"],"<i4",4166,16+8*(GRID+VALLEY)).reshape(-1,2)*.01
    m=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(guide,axis=0),axis=1))]
    s=np.linspace(0.,m[-1],int(m[-1]*8)+2)
    centre=np.stack([np.interp(s,m,d) for d in guide.T],axis=1)
    tree=cKDTree(centre)
    side=np.gradient(centre,axis=0)[:,::-1]*[-1.,1.]
    side/=np.linalg.norm(side,axis=1,keepdims=True)
    start=next(i for i,o in enumerate(after) if o[0]==5 and abs(s[tree.query(o[3:5]*.01)[1]]-7761)<4)-1
    for key in ("ground","tiles","surface","height"):
        if old[key]!=new[key]:
            raise ValueError("Terrain changed: "+key)
    n,items,forks=new["counts"]
    if (n,forks)!=(3552,12) or set(after[:,0])!=set(range(1,12)):
        raise ValueError("Missing terrain, forks or obstacle types")
    if (base/"Traverse/Forks.json").read_bytes()!=(base/"Rush/Forks.json").read_bytes():
        raise ValueError("Fork metadata changed")
    if old["items and forks"][-8*forks:]!=new["items and forks"][-8*forks:]:
        raise ValueError("Fork endpoints changed")
    if not np.array_equal(before[before[:,0]<=2],after[:97]):
        raise ValueError("Tape or practice box changed")
    if not np.array_equal(before[-len(after[start:]):],after[start:]):
        raise ValueError("Spawn or free-ride timber changed")
    end=24+n*(4+289*23)
    data=(base/"Rush/Alpes.trails").read_bytes()
    if data[24:end]!=(base/"Traverse/Alpes.trails").read_bytes()[24:end]:
        raise ValueError("Terrain weights or seams changed")
    print("Identical terrain, surface weights and fork layouts",new["counts"])
    print("Preserved practice crate, 96 gate segments and",len(after)-start,"timber entries")
    lengths=np.linalg.norm(after[:,1:3]-after[:,3:5],axis=1)
    if lengths.min()<1 or lengths.max()>850 or after[:,5].min()<1 or after[:,5].max()>400:
        raise ValueError("Feature exceeds loader limits")
    tiles=np.frombuffer(new["tiles"],"<u2").reshape(-1,2)
    table=np.full((756,1008),-1,dtype=int)
    table[tiles[:,1],tiles[:,0]]=np.arange(n)
    terrain=np.frombuffer(new["height"],"<i4").reshape(-1,17,17)*.01
    line=np.linspace(after[:,1:3],after[:,3:5],81)*.01
    u,v=((ORIGIN-line.reshape(-1,2))/STEP).T
    i,j=u.astype(int),v.astype(int)
    lookup=table[j//16,i//16]
    if np.any(lookup<0): raise ValueError("Missing ground under span")
    x,y=u-i,v-j
    i,j=i%16,j%16
    a,b,c,d=[terrain[lookup,j+dy,i+dx] for dx,dy in ((0,0),(1,0),(0,1),(1,1))]
    z=np.where(x+y<=1,a+(b-a)*x+(c-a)*y,d+(c-d)*(1-x)+(b-d)*(1-y)).reshape(81,items)
    error=abs(z-np.linspace(z[0],z[-1],81)).max(axis=0)
    print("Max deviation from straight support in cm, new / preserved forest",
          (error[97:start].max()*100).round(2),(error[start:].max()*100).round(2))
    if error[97:start].max()>.15: raise ValueError("Poor span fit")
    for name,arr in [("10",before),("11",after)]:
        hard=arr[np.isin(arr[:,0],[4,6,7,10,11])]
        dist,_=tree.query((hard[:,1:3]+hard[:,3:5])*.005)
        tall=hard[np.isin(hard[:,0],[4,10])]
        print(name,"rock and ice pillars",len(tall),"max height cm",tall[:,5].max(),
              "nearest solid centre m",dist.min().round(2))
    if dist.min()<3.5 or tall[:,5].max()>200: raise ValueError("Intrusive solid")
    # Project all spans of one slide together. Test the full clear strip
    # on either side against the narrowest section of the actual road.
    marks=after[96:start+2]
    spans=line[:,96:start+2,:]
    _,nearest=tree.query(spans)
    lateral=((spans-centre[nearest])*side[nearest]).sum(axis=2)
    station=s[nearest]
    order=np.argsort(station.mean(axis=0))
    groups=np.split(order,np.where(np.diff(station.mean(axis=0)[order])>20.)[0]+1)
    gaps=[]
    clear=[]
    last=None
    jumps=0
    fixed=None
    for ids in groups:
        begin=station[:,ids].min()
        if last is not None: gaps.append(begin-last)
        last=station[:,ids].max()
        # Conservative margin for both the capsule and the rider.
        margin=1.1
        low=lateral[:,ids].min()-margin
        high=lateral[:,ids].max()+margin
        interval=s[(s>=begin-1.1)&(s<=last+1.1)]
        width=(4.5+.46*np.sin(interval/39)+.32*np.cos(interval/17)).min()
        if np.any(ids>=start-96):
            fixed=width+max(low,-high)
        else:
            clear.append(width+max(low,-high))
        jumps+=int(any(marks[i,0] in (2,3,5,8,9) and
                        lateral[:,i].min()<.5 and lateral[:,i].max()>-.5 for i in ids))
    print("Groups / jump lines",len(groups),jumps,"gap min / median / max m",
          np.percentile(gaps,[0,50,100]).round(2),"min free width m",round(min(clear),2),
          "fixed timber bypass m",round(fixed,2))
    if min(gaps)<95 or min(clear)<1.9 or fixed<1.5 or jumps<10:
        raise ValueError("Poor approach, blocked bypass or lost jump opportunities")


if __name__=="__main__":
    check()
