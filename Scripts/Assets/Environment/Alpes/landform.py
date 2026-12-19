"""Bake a continuous macro tint from local slope, basin depth and treeline.
Only the existing elevation grid is sampled. This texture has no camera data.
"""
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates

root = Path(__file__).resolve().parents[4]
target = root/'Assets/Environment/Work/K05/V01/Textures'
target.mkdir(parents=True, exist_ok=True)
z = np.fromfile(root/'Saved/Maps/Alpes/Relief/Alpes.bin', '<i4', count=1009*757*2, offset=16)
z = z[::2].reshape(757,1009).astype('f')*.01
north,east = np.gradient(z/14.)
slope = np.hypot(north,east)
# Local horizon approximation at three physical scales.
basin = sum(np.clip((gaussian_filter(z,s)-z)/(14.*s),-.25,.4) for s in (1.4,5.,13.))
rng = np.random.default_rng(7723)
size = 4096
layers = [(rng.standard_normal((3*n,4*n),dtype='f'),gain) for n,gain in
          [(13,.65),(41,.52),(117,.32),(219,.22),(547,.17),(1117,.13)]]
pixels = np.empty((size,size,3),'u1')

def sat(a):
    return np.clip(a,0.,1.)

for row in range(0,size,96):
    y,x = (np.mgrid[row:min(size,row+96),0:size].astype('f')+.5)/size
    def grid(a):
        return map_coordinates(a,[y*756,x*1008],order=1,mode='nearest')
    h, steep, hollow = map(grid,(z,slope,basin))
    def sample(layer):
        return map_coordinates(layer,[y*layer.shape[0],x*layer.shape[1]],order=1,mode='reflect')
    rough = sum(sample(layer)*gain for layer,gain in layers)
    grove = sat((120.-h+rough*75.)/240.)*sat((1.26-steep)*2.1)*sat(1.06+rough)
    ledge = sat((steep-.34+rough*.18)*1.9)
    moraine = sat((h-142+rough*102)/192.)*sat((787.-h)/215.)
    lichen = sat((h+160.)/200.)*sat((382-h+rough*112)/168.)*(1-ledge)
    strata = np.sin(.221*h+rough*1.8+44.*x-77.*y)
    value = (1.-.52*hollow+.115*rough-.19*ledge+.121*strata*ledge-.10*moraine)
    value *= 1.-.30*grove
    for i,(forest,alpine,stone) in enumerate(((.61,.78,.91),(1.12,1.06,.94),(.90,.86,1.09))):
        tint = (1+(forest-1)*grove)*(1+(alpine-1)*lichen)*(1+(stone-1)*moraine)
        pixels[row:row+len(x),:,i]=np.round(255*sat(value*tint/2.1)**(1/2.2))
Image.fromarray(pixels).save(target/'TerrainTint_BaseColor.png')
print(target,pixels.mean(axis=(0,1)),pixels.std(axis=(0,1)))
