"""Check TRL7 presentation against TRL6 and measure the village on the actual mesh."""
import numpy as np
from verify_field import base, read


def dem_at(ground, tiles, indices):
    """Interpolate the two original DEM grids before bank sculpting."""
    block, row, col = indices
    uv = tiles[block] + np.stack([col, row], axis=1)/16.
    valley = np.all((uv >= [144,392]) & (uv <= [272,584]), axis=1)
    z = np.empty(len(block))
    for select, points, width, height, offset in (
        (~valley, uv, 1009, 757, 16),
        (valley, (uv-[144,392])*4, 513, 769, 16+1009*757*8)
    ):
        grid = np.frombuffer(ground, '<i4', width*height*2, offset)[::2].reshape(height, width)*.01
        u, v = points[select].T
        i, j = np.minimum(u.astype(int), width-2), np.minimum(v.astype(int), height-2)
        x, y = u-i, v-j
        a, b, c, d = grid[j,i], grid[j,i+1], grid[j+1,i], grid[j+1,i+1]
        z[select] = np.where(x+y<=1, a+(b-a)*x+(c-a)*y, d+(c-d)*(1-x)+(b-d)*(1-y))
    return z+2000


def check():
    prior = read('Detail', b'TRL6', 23)
    vista = read('Vista', b'TRL7', 23)
    for key, data in prior.items():
        if vista[key] != data:
            raise ValueError(f'Physics changed: {key}')
    tiles = np.frombuffer(vista['tiles'], '<u2').astype(int).reshape(-1, 2)
    nodes = np.frombuffer((base/'Vista/Alpes.trails').read_bytes(), 'u1',
                          len(tiles)*289*23, 24+len(tiles)*4).reshape(-1, 17, 17, 23)
    lookup = {tuple(xy): i for i, xy in enumerate(tiles)}
    if len(lookup) != len(tiles):
        raise ValueError('Duplicate tile')
    seams = 0
    for (u, v), i in lookup.items():
        for neighbor, a, b in (((u+1,v), (slice(None),-1), (slice(None),0)),
                               ((u,v+1), (-1,slice(None)), (0,slice(None)))):
            if neighbor in lookup:
                if not np.array_equal(nodes[i][a], nodes[lookup[neighbor]][b]):
                    raise ValueError(f'Seam at {u}, {v} to {neighbor}')
                seams += 1
    print('Identical ground and samples:', len(vista['surface']), 'counts', vista['counts'], 'edges', seams)
    height = nodes[..., :4].view('<i4')[..., 0]*.01 + 2000
    station = nodes[..., 11:15].view('<i4')[..., 0]*.01
    lateral = nodes[..., 9:11].view('<i2')[..., 0]*.01
    mask = nodes[..., 16]
    # Grooming shares this channel above the raw DEM cutoff. Verify that
    # any residual on sculpted banks is identical to the old snow weight.
    village = (station >= 6920) & (station <= 7085) & (abs(lateral) <= 4.82)
    low = (height < 2400) & (mask > 0)
    residual = low & ~village
    old = np.frombuffer((base/'Detail/Alpes.trails').read_bytes(), 'u1',
                        len(tiles)*289*23, 24+len(tiles)*4).reshape(nodes.shape)
    if np.any(residual):
        raw = dem_at(vista['ground'], tiles, np.where(residual))
        print('Residual grooming station, byte, raw and sculpted elevations:',
              station[residual], mask[residual], raw, height[residual])
        if np.any(mask[residual] != old[..., 16][residual]) or np.any(raw < 2400):
            raise ValueError('Stray pavement outside the village')
    paved = low & village
    def extent(x):
        return np.round([x.min(), x.max()], 3)
    print('Pavement vertex station, offsets, altitude:', extent(station[paved]),
          extent(lateral[paved]), extent(height[paved]))
    guide = np.frombuffer(vista['ground'], '<i4', 2083*2,
                          16 + (1009*757+513*769)*8).reshape(-1, 2)*.01
    distance = np.r_[0, np.cumsum(np.linalg.norm(np.diff(guide, axis=0), axis=1))]
    origin = [7056, 5292]
    step = 14/16

    def section(s, offsets):
        xy = np.stack([np.interp(s, distance, axis) for axis in guide.T], axis=1)
        tangent = np.gradient(xy, axis=0)
        right = tangent[:, ::-1]*[-1, 1]/np.linalg.norm(tangent, axis=1, keepdims=True)
        grid = (origin-(xy[:,None,:]+offsets[None,:,None]*right[:,None,:]))/step
        cell = np.floor(grid).astype(int)
        u, v = (cell//16).transpose(2, 0, 1)
        i, j = (cell%16).transpose(2, 0, 1)
        index = np.full((756, 1008), -1, dtype=int)
        index[tiles[:,1], tiles[:,0]] = np.arange(len(tiles))
        tile = index[v,u]
        if np.any(tile < 0):
            raise ValueError('Missing village grid')
        x, y = (grid-cell).transpose(2, 0, 1)
        a, b = mask[tile,j,i].astype(float), mask[tile,j,i+1].astype(float)
        c, d = mask[tile,j+1,i].astype(float), mask[tile,j+1,i+1].astype(float)
        return np.where(x+y<=1, a+(b-a)*x+(c-a)*y, d+(c-d)*(1-x)+(b-d)*(1-y))

    s = np.arange(6918., 7087., .125)
    offsets = np.arange(-6., 6.001, .025)
    weight = section(s, offsets)
    centre = weight[:, len(offsets)//2]
    for threshold in (1, 127.5, 254):
        observed = s[centre >= threshold]
        print('Centre mask >=', threshold, 'station', extent(observed), 'length', np.ptp(observed))
        if np.any(np.diff(observed) > .125):
            raise ValueError('Gap along centre line')
    if np.any(centre[(s >= 6933) & (s <= 7069)] < 254):
        raise ValueError('Weak pavement in the interior')
    body = weight[(s >= 6933) & (s <= 7069)] >= 127.5
    widths = body.sum(axis=1)*.025
    print('Half-strength widths (m): min/median/max', np.percentile(widths, [0,50,100]))
    if np.any((widths < 8.) | (widths > 9.6)) or np.any(np.count_nonzero(np.diff(body), axis=1) != 2):
        raise ValueError('Unexpected cross-section')
    # Guide points 1391 to 1418 lie on an east-west straight. Include all
    # sampled shortcut surfaces, not only branches with endpoints here.
    t, j, i = np.where(nodes[..., 4] == 4)
    trail = origin-(tiles[t]*16+np.stack([i,j], axis=1))*step
    street = guide[1391:1419]
    if np.ptp(street[:,1]) > .01:
        raise ValueError('Recheck village alignment')
    dx = np.maximum(0., np.maximum(street[:,0].min()-trail[:,0], trail[:,0]-street[:,0].max()))
    dy = trail[:,1]-street[0,1]
    near = np.hypot(dx, dy)
    print('Guide 1391..1418 station', distance[[1391,1418]], 'nearest trail vertex', near.min(), 'm')
    for sign in (-1, 1):
        count = np.count_nonzero((dx == 0) & (sign*dy >= 10) & (sign*dy <= 15))
        print('Side', sign, 'shortcut vertices 10..15 m:', count)
        if count:
            raise ValueError('Village overlaps a shortcut')


if __name__ == '__main__':
    check()
