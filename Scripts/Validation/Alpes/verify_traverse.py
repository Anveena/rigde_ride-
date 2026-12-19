"""Verify 10 traverse against 09 and report visual tread widths.
Run after trails.py --traverse and trail_guide.py --traverse. Units are metres
except for the serialized height differences, which are in centimetres.
"""
import numpy as np
from verify_field import base, read
from verify_summit import GRID, VALLEY, ORIGIN, STEP


def check():
    old = read('Relief', b'TRL9', 23)
    new = read('Traverse', b'TRLA', 23)
    for key, expected in old.items():
        if key != 'height' and new[key] != expected:
            raise ValueError('Unexpected change in '+key)
    if (base/'Relief/Forks.json').read_bytes() != (base/'Traverse/Forks.json').read_bytes():
        raise ValueError('Fork guide changed')
    tiles = np.frombuffer(new['tiles'], '<u2').reshape(-1, 2).astype(int)
    table = np.full((756, 1008), -1, dtype=int)
    table[tiles[:, 1], tiles[:, 0]] = np.arange(len(tiles))
    if np.count_nonzero(table >= 0) != len(tiles):
        raise ValueError('Duplicate tile')

    def load(folder):
        data = (base/folder/'Alpes.trails').read_bytes()
        return np.frombuffer(data, 'u1', len(tiles)*289*23, 24+4*len(tiles)).reshape(-1, 17, 17, 23)

    a, b = load('Relief'), load('Traverse')
    changes = np.count_nonzero(a != b, axis=(0, 1, 2))
    if not set(np.flatnonzero(changes)).issubset({0, 1, 2, 3, 5, 15, 16, 17, 18, 19, 20, 21}):
        raise ValueError('Only elevations, lighting and snow/ground blends can differ')
    seams = borders = 0
    for axis in (0, 1):
        coord = 1-axis
        for direction in (-1, 1):
            neighbour = tiles.copy()
            neighbour[:,coord] += direction
            lookup = table[neighbour[:, 1], neighbour[:, 0]]
            shared = lookup >= 0
            edge, other = (-1, 0) if direction == 1 else (0, -1)
            side = b.take(edge, axis=axis+1)
            if direction == 1:
                if not np.array_equal(side[shared], b.take(other, axis=axis+1)[lookup[shared]]):
                    raise ValueError('Open terrain seam')
                seams += shared.sum()
            if not np.array_equal(side[~shared], a.take(edge, axis=axis+1)[~shared]):
                raise ValueError('Road changed at an outer DEM edge')
            borders += (~shared).sum()
    print('Identical base, surfaces, features and forks', new['counts'],
          'matched seams', seams, 'unchanged outer edges', borders)
    dz = b[..., :4].view('<i4')[..., 0] - a[..., :4].view('<i4')[..., 0]
    station = b[..., 11:15].view('<i4')[..., 0]*.01
    if np.any(dz[station < 295]):
        raise ValueError('Opening grid height changed')
    below = a[..., :4].view('<i4')[..., 0] < 40000
    if np.any(a[..., 16][below] != b[..., 16][below]):
        raise ValueError('Asphalt weight changed')
    if np.any(b[..., 18] > a[..., 18]):
        raise ValueError('Unexpected snow gain')
    print('Changed powder, groom, tracks and exposed edges',changes[15:19])
    village = (station >= 6878) & (station <= 7155)
    if not np.array_equal(a[village], b[village]):
        raise ValueError('Village affected by sculpting')
    # The tapered snowbank can rise up to 40 cm. The ditch and summer
    # shoulders have a separate 36 cm limit below the final snow blend.
    if (dz.min() < -36 or dz.max() > 40 or np.any(dz[station >= 3381] > 36)
            or np.any(dz[b[..., 4] == 4])):
        raise ValueError('Unexpected shoulder height or side trail change')
    for region, mask in [('snow', station < 2360), ('scree', (station >= 2360) & (station < 5500)), ('meadow', (station >= 5500) & (station < 6878)),
                         ('woods', station > 7155)]:
        delta = dz[mask & (dz != 0)]
        print(region, 'changed', len(delta), 'min/median/max cm', np.percentile(delta, [0,50,100]))
    print('Changed elevation samples', np.count_nonzero(dz), 'in marked road',
          np.count_nonzero(dz[b[..., 4] != 0]), 'Light/Scree/Duff/Worn', changes[[5,19,20,21]])
    for axis in (1, 2):
        spacing = abs(np.diff(dz, axis=axis))
        print('Axis', axis, 'nonzero height step changes cm, p99 and max',
              np.percentile(spacing[spacing != 0], [99,100]))
        if spacing.max() > 30:
            raise ValueError('Shoulder discontinuity')

    # Use the same triangles as FTrails::Sample, not nearest-tile rounding.
    def sample(p, channel):
        u, v = ((ORIGIN-p)/STEP).T
        i, j = u.astype(int), v.astype(int)
        t = table[j//16, i//16]
        if np.any(t < 0):
            raise ValueError('Missing fine terrain under protected point')
        x, y = u-i, v-j
        i, j = i%16, j%16
        q, r, s, w = [channel[t,j+dj,i+di].astype(float)
                      for di, dj in [(0,0), (1,0), (0,1), (1,1)]]
        return np.where(x+y <= 1, q+(r-q)*x+(s-q)*y, w+(s-w)*(1-x)+(r-w)*(1-y))

    def dense(path):
        dist = np.r_[0., np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        along = np.linspace(0, dist[-1], int(dist[-1]*4)+2)
        return along, np.stack([np.interp(along, dist, axis) for axis in path.T], axis=1)

    count = int.from_bytes(new['ground'][4:8], 'little')
    guide = np.frombuffer(new['ground'], '<i4', 2*count, 16+(GRID+VALLEY)*8).reshape(-1,2)*.01
    length, centre = dense(guide)
    if np.any(sample(centre, dz)):
        raise ValueError('Main centreline height changed')
    _, objects, forks = new['counts']
    layout = new['items and forks']
    features = np.frombuffer(layout,'<i4',6*objects).reshape(-1,6)
    spans = np.linspace(features[:,1:3], features[:,3:5], 41).reshape(-1,2)*.01
    if np.any(sample(spans, dz)):
        raise ValueError('Height changed under an obstacle')
    paths = np.frombuffer(layout, '<i4', 2*forks, objects*24).reshape(-1,2)
    for num, (start, end) in enumerate(paths):
        path = np.linspace(*guide[[start, end]], 160)
        if num == 0:
            axis = guide[end]-guide[start]
            right = axis[::-1]*[-1,1]/np.linalg.norm(axis)
            path += np.sin(np.linspace(0,np.pi,len(path)))[:,None]*right*19
        _, xy = dense(path)
        if np.any(sample(xy, dz)) or sample(xy,b[...,22]).min() < 254:
            raise ValueError(f'Fork {num+1} lost coverage or changed height')
    print('Protected main samples', len(centre), 'obstacle samples', len(spans),
          'and complete centre lines for', forks, 'forks')
    tangent = np.gradient(centre, axis=0)
    right = tangent[:,::-1]*[-1,1]/np.linalg.norm(tangent,axis=1,keepdims=True)
    inner = np.stack([sample(centre+right*side,dz) for side in np.arange(-1.5,1.501,.25)])
    print('Max change within 1.5 m of main, cm', abs(inner).max().round(2))
    if abs(inner).max() > 5:
        raise ValueError('Centre corridor distorted')
    for name, first, last in [('meadow',6140,6785), ('woods',7338,10175)]:
        keep = (length>first)&(length<last)
        offsets = np.arange(-2.5, 2.501, .05)
        for version, grid in [('09',a), ('10',b)]:
            wear = np.stack([sample(centre[keep]+right[keep]*side,grid[...,21]) for side in offsets])
            if wear.max(axis=0).min() < 64:
                raise ValueError(f'Missing tread in {name}')
            width = (wear >= 127.5).sum(axis=0)*.05
            print(version, name, 'visual width at 50% wear, p10/50/90 m',
                  np.percentile(width,[10,50,90]).round(2))


if __name__ == '__main__':
    check()
