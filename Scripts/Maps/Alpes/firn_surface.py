"""Bake visual alpine relief and a tile of traffic-worn, granular spring snow."""
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates, distance_transform_edt

root = Path(__file__).resolve().parents[3]
dest = root / "Assets/Maps/Alpes/Traverse/Textures"
dem = root / "Saved/Maps/Alpes/Rush/Alpes.bin"


def ease(x):
    t = np.clip(x, 0, 1)
    return t*t*(3-2*t)


def write(name, rgb):
    pixels = np.uint8(np.clip(np.rint(rgb), 0, 255))
    Image.fromarray(pixels).save(dest / (name + ".png"))
    print(name, pixels.shape, "mean", pixels.mean(axis=(0, 1)).round(2),
          "sigma", pixels.std(axis=(0, 1)).round(2))


def firn():
    # One 4 m square. A periodic lattice carries the ridges of compressed
    # snow. Broken tracks cut through the ridges and cast small contact shadows.
    n = 2048
    rng = np.random.default_rng(3047)
    y, x = np.indices((n, n), dtype=np.float32)/n

    def noise(rows, cols, u=x, v=y):
        grid = rng.standard_normal((rows, cols), dtype=np.float32)
        return map_coordinates(grid, [v*rows, u*cols], mode='grid-wrap', order=3)

    wind = noise(9, 4)
    crust = noise(17, 13)
    flecks = noise(154, 131)
    crystals = noise(486, 480)
    gouge = np.zeros_like(x)
    lip = np.zeros_like(x)
    for _ in range(13):
        centre = rng.random() + rng.uniform(.003, .024)*np.sin(
            y*2*np.pi + rng.random()*6.28) + .0007*flecks
        d = np.abs((x-centre+.5) % 1.-.5)/rng.uniform(.0045, .010)
        stamp = ease(.72+.48*np.cos(2*np.pi*(y*int(rng.integers(1,4))+rng.random()))
                     +.24*wind+.19*crust)
        gouge += stamp*ease((1.-d)*2.3)
        lip += stamp*np.exp(-((d-1.03)/.29)**2)
    cord = np.sin(2*np.pi*(x*105+.16*wind+.08*crust+.04*flecks))
    chunks = noise(67, 84, x+.001*crystals, y+.001*flecks)
    debris = ease(.63+.4*crust-.25*wind)
    grains = flecks*.29 + crystals*.24 + chunks*.46
    # Millimetres. The normals match the terrain's tangent-space Y convention.
    z = (3*wind+3.4*crust+2.1*cord*(1.-debris)+grains*(1.2+4.5*debris)
         -10*gouge+4.3*lip)
    smooth = gaussian_filter(z, .86, mode='wrap')
    gy, gx = [(np.roll(smooth, -1, axis)-np.roll(smooth, 1, axis))*(n/8000.)
              for axis in (0, 1)]
    normal = np.stack([-gx, gy, np.ones_like(gx)], axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    write('T_Firn_Normal', normal*127.5+127.5)
    pits = gaussian_filter(z, 6., mode='wrap')-z
    a = (202+7*wind+5*crust+13*grains+6*cord*(1.-debris)
         -np.maximum(pits, 0)*4.1-29*gouge+7*lip)
    write('T_Firn_BaseColor', np.stack([a, .88*a+35, .73*a+76], -1))


def relief():
    # Georeferenced RGB data. Red encodes signed, far-only vertical offset.
    # Green exposes rock on wind-scoured slopes. Blue is the shadow of a
    # snow lip in an eroded hollow. All world-space masks share the DEM frame.
    rows, cols = 757, 1009
    count = rows*cols
    elevation = np.fromfile(dem, '<i4', count=2*count, offset=16)[::2]
    z = elevation.reshape(rows, cols).astype('f')*.01
    count_line = int(np.fromfile(dem, '<u4', count=1, offset=4)[0])
    line = np.fromfile(dem, '<i4', count=2*count_line,
                       offset=16+8*(count+513*769)).reshape(-1, 2)
    assert len(line) == 2083 and max(abs(line[0]*.01-[-3136.2,-784])) < 5
    u, v = np.rint(([705600,529200]-line)/1400.).astype(int).T
    route = np.ones_like(z, dtype=bool)
    route[v, u] = False
    separation = distance_transform_edt(route)*14
    gy, gx = np.gradient(z, 14.)
    steep = np.hypot(gx, gy)
    spine = (z-gaussian_filter(z, 1.25))*.12+(z-gaussian_filter(z, 4.5))*.024
    rng = np.random.default_rng(23302)
    grain = gaussian_filter(rng.standard_normal(z.shape, dtype='f'), .74)*2.4
    stony = ease((steep-.19)/.47)*ease((z-45)/280.)*ease((separation-65.)/110.)
    offset = np.tanh(spine+.34*grain)*stony
    exposure = ease((steep-.19+.13*grain+.08*spine-.13*gy)/.41)
    bare = exposure*ease((separation-14.)/39.)*ease((z-520)/125.)
    shade = ease(.27-.6*spine+.15*grain)*ease((z-440.)/120.)
    assert np.max(np.abs(offset[separation<65])) == 0
    print("Relief vertices", np.count_nonzero(stony), "bare ice/scree", np.count_nonzero(bare>.3))
    # One texel per grid vertex. The shader addresses texel centres.
    write("T_RidgeShape_Masks", np.stack([128.+123.*offset, bare*255., shade*255.], -1))


if __name__ == "__main__":
    dest.mkdir(exist_ok=True, parents=True)
    relief()
    firn()
