"""Compare Vista and Summit terrain and print road-to-horizon sight lines.
Positions in UE world metres. Altitude above sea level is world Z + 2000 m.
"""
import numpy as np
from verify_field import base, read

ORIGIN = np.array([7056., 5292.])
STEP = .875
GRID = 1009*757
VALLEY = 513*769


def triangles(grid, x, y):
    i, j = np.minimum(x.astype(int), grid.shape[1]-2), np.minimum(y.astype(int), grid.shape[0]-2)
    u, v = x-i, y-j
    a,b,c,d = grid[j,i],grid[j,i+1],grid[j+1,i],grid[j+1,i+1]
    return np.where(u+v<=1, a+u*(b-a)+v*(c-a), d+(1-u)*(c-d)+(1-v)*(b-d))


def check():
    old = read('Vista', b'TRL7', 23)
    new = read('Summit', b'TRL8', 23)
    for key in old:
        if old[key] != new[key]:
            raise ValueError(f'Base map or ride data changed: {key}')
    tiles = np.frombuffer(new['tiles'], '<u2').reshape(-1, 2).astype(int)
    table = np.full((756,1008), -1, dtype=int)
    table[tiles[:,1],tiles[:,0]] = np.arange(len(tiles))
    if np.count_nonzero(table>=0) != len(tiles):
        raise ValueError('Overlapping tile IDs')

    def grid(folder):
        return np.frombuffer((base/folder/'Alpes.trails').read_bytes(), 'u1',
                             len(tiles)*289*23, 24+len(tiles)*4).reshape(-1,17,17,23)

    nodes = grid('Summit')
    changes = np.count_nonzero(nodes != grid('Vista'), axis=(0,1,2))
    if set(np.flatnonzero(changes)) != {5,20,21}:
        raise ValueError(f'Unexpected differences in node bytes: {changes}')
    print('Unchanged physics', len(new['surface']), 'nodes and counts', new['counts'])
    print('Changed Light/Duff/Worn', changes[[5,20,21]])
    seams = 0
    for axis in (0,1):
        left = table[:-1] if not axis else table[:,:-1]
        right = table[1:] if not axis else table[:,1:]
        both = (left>=0)&(right>=0)
        first = np.take(nodes, -1, axis=axis+1)[left[both]]
        second = np.take(nodes, 0, axis=axis+1)[right[both]]
        if not np.array_equal(first,second):
            raise ValueError(f'Open tile edge on axis {axis}')
        seams += np.count_nonzero(both)
    print('Matching tile seams (all 23 bytes)',seams)

    ground = new['ground']
    xyz = np.frombuffer(ground,'<i4', (GRID+VALLEY)*2,16)[::2]*.01
    coarse = xyz[:GRID].reshape(757,1009)
    valley = xyz[GRID:].reshape(769,513)
    count = int.from_bytes(ground[4:8], 'little')
    guide = np.frombuffer(ground,'<i4', 2*count,16+(GRID+VALLEY)*8).reshape(-1,2)*.01
    distance = np.r_[0,np.cumsum(np.linalg.norm(np.diff(guide,axis=0),axis=1))]
    heights = nodes[...,:4].view('<i4')[...,0]*.01

    def raw(p):
        u,v = np.clip((ORIGIN-p)/14, [0,0], [1008,756]).T
        z = triangles(coarse,u,v)
        mask = (u>=144)&(u<=272)&(v>=392)&(v<=584)
        z[mask] = triangles(valley,(u[mask]-144)*4,(v[mask]-392)*4)
        return z

    def sample(p, channel):
        u,v = ((ORIGIN-p)/STEP).T
        i,j = u.astype(int),v.astype(int)
        t = table[j//16,i//16]
        if np.any(t<0):
            raise ValueError('Missing rideable grid at '+str(p[t<0][:3]))
        x,y = u-i,v-j
        i,j = i%16,j%16
        a,b,c,d = [channel[t,j+dv,i+du].astype(float) for du,dv in [(0,0),(1,0),(0,1),(1,1)]]
        return np.where(x+y<=1,a+(b-a)*x+(c-a)*y,d+(c-d)*(1-x)+(b-d)*(1-y))

    # Ride coverage every quarter metre, including tape departures, using the
    # geometry convention in Scripts/Maps/Alpes/trails.py.
    s = np.linspace(0,distance[-1],int(distance[-1]*4)+2)
    centre = np.stack([np.interp(s,distance,q) for q in guide.T], axis=1)
    verge = nodes[...,22]
    if sample(centre,verge).min() < 254:
        raise ValueError('Main line loses detail coverage')
    street = (s>=6933)&(s<=7069)
    if sample(centre[street],nodes[...,16]).min() < 254:
        raise ValueError('Broken street mask')
    *_, forks = new['counts']
    pairs = np.frombuffer(new['items and forks'][-8*forks:],'<i4').reshape(-1,2)
    for number,(a,b) in enumerate(pairs):
        branch = np.linspace(*guide[[a,b]], 160)
        if number == 0:
            axis = guide[b]-guide[a]
            cross = axis[::-1]*[-1,1]/np.linalg.norm(axis)
            branch += np.sin(np.linspace(0,np.pi,len(branch)))[:,None]*cross*19
        d = np.r_[0,np.cumsum(np.linalg.norm(np.diff(branch,axis=0),axis=1))]
        t = np.linspace(0,d[-1],int(d[-1]*4)+2)
        xy = np.stack([np.interp(t,d,q) for q in branch.T], axis=1)
        if sample(xy,verge).min() < 254:
            raise ValueError(f'Broken detail coverage on branch {number}')
    print('Continuous detail coverage',len(s),'main samples and',forks,'branches')
    # The visible wheel line can wander by 70 cm either side of the guide.
    mark = (s>=6140)&(s<6870) | (s>=7470)
    tangent = np.gradient(centre,axis=0)
    right = tangent[:,::-1]*[-1,1]/np.linalg.norm(tangent,axis=1,keepdims=True)
    wear = np.maximum.reduce([sample(centre[mark]+delta*right[mark],nodes[...,21])
                              for delta in np.linspace(-1.5,1.5,13)])
    print('Peak worn weight across central 3 m, percentiles',np.percentile(wear,[0,5,50,95,100]).round(1))
    if np.any(wear < 32):
        raise ValueError('Missing visible wear on meadow or forest trail')

    print('Spawn / ground world XYZ m / forward yaw / DEM edge XYZ m / distance / skyline deg')
    for name,k in [('Glacier',0),('Ice',380),('Melt',650),('Scree',946),('Ridge',1105),
                   ('Upper',1255),('Meadow',1351),('Village',1395),
                   ('Forest',np.flatnonzero(guide[:,0]>=3110)[0]),
                   ('Lower',1780),('Wild',None),('Finish',2082)]:
        if k is None:
            p = np.array([3994.13,-1999.90])
            z = raw(p[None])[0]
            yaw = -63.
        else:
            p = guide[k]
            z = sample(p[None],heights)[0]
            delta = guide[k+6]-p if k+6<count else p-guide[k-6]
            yaw = np.rad2deg(np.arctan2(delta[1],delta[0]))
        direction = np.array([np.cos(np.radians(yaw)),np.sin(np.radians(yaw))])
        along = np.divide(np.sign(direction)*ORIGIN-p,direction,
                          where=np.abs(direction)>1.e-8,out=np.full(2,np.inf))
        reach = along.min()
        edge = p+direction*reach
        ray = np.linspace(250.,reach,1000)
        skyline = np.rad2deg(np.arctan2(raw(p+ray[:,None]*direction)-z-2.,ray)).max()
        print(f'{name:8} {p[0]:6.0f} {p[1]:6.0f} {z:6.0f} | {yaw:+6.1f} | '
              f'{edge[0]:6.0f} {edge[1]:6.0f} {raw(edge[None])[0]:6.0f} | {reach:6.0f} | {skyline:+5.1f}')
    print('DEM edge world Z min/median/max (m)')
    for side,row in [('+X',coarse[:,0]),('-X',coarse[:,-1]),('+Y',coarse[0]),('-Y',coarse[-1])]:
        print(side,np.percentile(row,[0,50,100]).round(1))


if __name__ == '__main__':
    check()
