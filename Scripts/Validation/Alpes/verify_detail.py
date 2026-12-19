"""Protect existing ride surfaces when sculpting the 06 outer banks."""
import numpy as np
from verify_field import read

old = read('Field', b'TRL5', 19)
new = read('Detail', b'TRL6', 23)
for key in ('ground', 'counts', 'tiles', 'surface', 'items and forks'):
    if old[key] != new[key]:
        raise ValueError(key)
z = np.frombuffer(new['height'], '<i4')
delta = z - np.frombuffer(old['height'], '<i4')
surface = np.frombuffer(new['surface'], 'u1')
if np.any(delta[surface != 0]):
    raise ValueError("Terrain changed on a ride line")
if not np.any(delta) or delta.min() < -45 or delta.max() > 170:
    raise ValueError("Unexpected embankment range")
tiles = np.frombuffer(new['tiles'], '<u2').reshape(-1, 2)
ids = (tiles[:, 1].astype(int) * 1008 + tiles[:, 0]).reshape(-1, 1, 1)
grid = z.reshape(-1, 17, 17)
idx = {int(v): i for i,v in enumerate(ids.flatten())}
for v,i in idx.items():
    if v+1 in idx and not np.array_equal(grid[i,:,-1], grid[idx[v+1],:,0]):
        raise ValueError('Open east/west edge')
    if v+1008 in idx and not np.array_equal(grid[i,-1,:],grid[idx[v+1008],0,:]):
        raise ValueError('Open north/south edge')
print('Changed natural terrain', np.count_nonzero(delta), 'samples, cm range', delta.min(),delta.max())
print('Unchanged line samples', np.count_nonzero(surface), 'tile edges match, placements and forks unchanged')
