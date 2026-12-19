"""Bake both resolutions of the open mountain and a non-binding guide line."""
import json
import struct
import zlib

import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from build import OUT, LOCAL, fetch, rasters

START, TARGET = (728,434), (201,567)


def path(z, start, finish, step=14):
    # Least effort, with a high penalty for climbing or crossing cliff faces.
    h,w = z.shape
    a = np.arange(z.size).reshape(h,w)
    slopes = np.hypot(*np.gradient(z/step))
    edges = []
    for i,j in [(0,1),(1,0),(1,1),(1,-1)]:
        r,c = slice(i,None),slice(max(j,0),w+min(j,0))
        s,t = a[r,c].ravel(), a[:h-i,max(-j,0):w-max(j,0)].ravel()
        dist = step*np.hypot(i,j)
        for src,dst in ((s,t),(t,s)):
            grade = (z.ravel()[src]-z.ravel()[dst])/dist
            cost = 1+80*np.maximum(-grade,0)**1.4 + 24*np.maximum(grade-.49,0)**2
            cost += .7*slopes.ravel()[src]**2 + 10*np.maximum(0,slopes.ravel()[dst]-.77)**2
            if step<14:
                cost += 160*np.maximum(0,grade-.52)**2 + 20*np.maximum(0,slopes.ravel()[dst]-.8)**2
            edges.append((src,dst,dist*cost))
    rows,cols,values = [np.concatenate(x) for x in zip(*edges)]
    graph = csr_matrix((values,(rows,cols)),shape=(z.size,z.size))
    _, prev = dijkstra(graph,indices=start[1]*w+start[0],return_predecessors=True)
    chain = [finish[1]*w+finish[0]]
    while chain[-1]!=start[1]*w+start[0]:
        chain.append(prev[chain[-1]])
        if chain[-1]<0:
            raise ValueError("No connected path")
    uv = np.column_stack(np.unravel_index(chain[::-1],z.shape))[...,::-1].astype(float)
    uv[1:-1] = gaussian_filter1d(uv,2.4 if step==14 else 1.7,axis=0,mode='nearest')[1:-1]
    lengths = np.r_[0,np.cumsum(np.linalg.norm(np.diff(uv,axis=0),axis=1)*step)]
    return np.array([np.interp(np.linspace(0,lengths[-1],int(lengths[-1]/5)+1), lengths, k) for k in uv.T]).T


def read():
    region, local, photo, _ = rasters(True)
    via = [START, (697,434), (232,452), TARGET]
    route = np.vstack([path(region,p,q)[:-1] for p,q in zip(via,via[1:])] + [[TARGET]])
    route[1:-1] = gaussian_filter1d(route,4,axis=0,mode="nearest")[1:-1]
    return region, local, photo, route


def bake(z, local, photo, route):
    valley, source = fetch("valley.bil",LOCAL,513,769,(944958.25,6436709.25,946753.75,6439400.75),False)
    r,c = np.indices(valley.shape)
    u,v = 144+c/4,392+r/4
    w = np.clip(np.minimum.reduce([c,r,512-c,768-r])/14,0,1)
    valley = valley*w + map_coordinates(z,[v,u],order=1)*(1-w)
    # Blend the original metre-resolution sample near the entrance.
    a,b = (u*14+942944-945940), (6438152-6444887+v*14)
    w = np.clip(np.minimum.reduce([a,b,504-a,504-b])/24,0,1)
    valley += (map_coordinates(local,[b,a],order=1)-valley)*w
    # Re-route the final descent on the fine DEM so it sees cliff bands hidden
    # by the 14 m grid. Leave the actual cliffs available for off-route riding.
    anchor = (232,452)
    corner = np.array([144,392])
    lower = path(valley,(anchor-corner)*4,(TARGET-corner)*4,3.5)/4+corner
    join = np.argmin(np.linalg.norm(route-anchor,axis=1))
    route = np.vstack((route[:join],lower))
    route[join-6:-1] = gaussian_filter1d(route,1.95,axis=0,mode="nearest")[join-6:-1]
    rng = np.random.default_rng(812)
    rgb = np.asarray(photo.convert('RGB'),dtype=float)
    tree = cKDTree(route)
    # Local trail bench. Preserve off-line terrain and both DEM boundaries.
    dist,idx = tree.query(np.c_[u.ravel(),v.ravel()])
    dist,idx = dist.reshape(u.shape)*14,idx.reshape(u.shape)
    raw = map_coordinates(valley,((route-corner)*4).T[::-1],order=1,mode="nearest")
    target = gaussian_filter1d(raw,3.2,mode="nearest")
    weight = np.clip((12-dist)/8,0,1)*np.clip((idx-join+22)/18,0,1)*np.clip((len(route)-idx-3)/10,0,1)
    tangent = np.gradient(route,axis=0)
    num = (u-route[idx,0])*tangent[idx,0]+(v-route[idx,1])*tangent[idx,1]
    along = num / np.maximum(np.sum(tangent[idx]**2,axis=2),.001)
    bed = target[idx]+np.gradient(target)[idx]*along
    valley += weight**2*(3-2*weight)*(bed-valley)
    print("trail work footprint",np.sum(weight>0)*3.5**2, "m2")
    def paint(e,x,y,step):
        slope = np.hypot(*np.gradient(e/step))
        distance = tree.query(np.c_[x.ravel(),y.ravel()])[0].reshape(x.shape)*14
        ref = rgb[np.clip((y*2).astype(int),0,1511),np.clip((x*2).astype(int),0,2015)]
        def mix(m,lo,hi):
            t = np.clip(m,0,1)[...,None]
            return np.array(lo)*(1-t)+np.array(hi)*t
        grass = mix((e-1100)/1300,[75,112,63],[157,158,104])
        rock = mix((slope-.27)*1.9,[153,138,118],[103,103,108])
        col = mix(np.maximum((e-2140)/420,(slope-.45)*2.3),grass,rock)
        col = mix((e-2820)/320+(ref.mean(axis=2)-140)/240-(slope-.35)*1.5,col,[201,223,234])
        col = .79*col+.21*ref
        col *= rng.uniform(.94,1.06,e.shape)[...,None]
        col = mix(1-distance/(step*.85+2),col,[183,145,99])
        return np.clip(col,0,255).astype("u1")
    yy,xx = np.indices(z.shape)
    def pack(h, colors):
        out = np.empty(h.shape,dtype=[("z","<i4"),("rgb","u1",3),("a","u1")])
        out["z"] = np.rint((h-2000)*100)
        out["rgb"] = colors
        out["a"] = 255
        return out.tobytes()
    # Stratified irregular groves. The guide is clear but there are no lateral walls.
    tx,ty = np.mgrid[118:346:.34,348:586:.34].reshape(2,-1)
    tx += rng.uniform(-.145,.145,len(tx))
    ty += rng.uniform(-.145,.145,len(tx))
    elev = map_coordinates(z,[ty,tx],order=1)
    texture = rgb[(2*ty).astype(int),(2*tx).astype(int)]
    density = np.clip((158-texture.mean(axis=1))/142,.17,1)
    grove = gaussian_filter(rng.normal(size=(757,1009)),2.1)*7
    density *= np.clip(.56+.38*map_coordinates(grove,[ty,tx],order=1),.04,1)
    density *= np.clip((2110-elev)/300,0,1)*np.clip((elev-975)/130,0,1)
    # Fade the sampling edges into grassland and avoid sheer cliff faces.
    edge=np.minimum.reduce([tx-118,346-tx,ty-348,586-ty])
    density *= np.clip((edge-5+3*np.sin(ty*.19)+4*np.cos(tx*.13))/31,0,1)**2
    slope=map_coordinates(np.hypot(*np.gradient(z/14)),[ty,tx],order=1)
    density *= np.clip((1.38-slope)/.52,0,1)
    # Leave multiple crossing glades. Gaps drift laterally across the fall line.
    gaps = (np.cos(tx*.49+np.sin(ty*.18)*1.5+ty*.073)>.942)|(np.cos(ty*.32+tx*.18+np.sin(tx*.13))>.966)
    density[gaps] *= .075
    # Keep the resort shelf visible through the forest.
    density[(ty<452)&(tx>204)&(tx<258)] *= .12
    keep = rng.random(len(tx))<density
    t = np.c_[tx[keep],ty[keep]]
    dist = tree.query(t)[0]*14
    t = t[(dist>5.5)&(np.linalg.norm(t-TARGET,axis=1)>5)]
    def world(uv):
        return np.rint(([504,378]-uv)*1400).astype("<i4")
    data = pack(z,paint(z,xx,yy,14))+pack(valley,paint(valley,u,v,3.5))+world(route).tobytes()+world(t).tobytes()
    header = struct.pack("<4sIII",b"ALP1",len(route),len(t),zlib.crc32(data))
    (OUT/"Alpes.bin").write_bytes(header+data)
    np.savez_compressed(OUT/"Study.npz",z=z,route=route,trees=t,valley=valley)
    g = map_coordinates(z,route.T[::-1],order=1)
    fine = ((route[:,0]>=144)&(route[:,0]<=272)&(route[:,1]>=392)&(route[:,1]<=584))
    g[fine]=map_coordinates(valley,((route[fine]-[144,392])*4).T[::-1],order=1)
    km = np.r_[0,np.cumsum(np.linalg.norm(np.diff(route,axis=0),axis=1)*14)]
    np.savetxt(OUT/"Guide.csv",np.c_[km,942944+route[:,0]*14,6444887-route[:,1]*14,g],delimiter=",",header="distance_m,easting,northing,elevation_m",fmt="%.3f",comments="")
    print("guide",km[-1],"endpoints",g[0],g[-1],"ascent",np.maximum(0,np.diff(g)).sum(),"trees",len(t))
    manifest=json.loads((OUT/"Sources.json").read_text(encoding="utf8"))
    manifest["sources"].append(source)
    manifest["preview"]="Open mountain, synthetic guide and forest. IGN France."
    (OUT/"MountainSources.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    region, local, photo, route = read()
    bake(region,local,photo,route)
