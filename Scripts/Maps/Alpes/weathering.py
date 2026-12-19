"""Bake tileable surface breakup, damp ground and wind-crusted firn on a 16 m grid."""
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates, gaussian_filter


def bake():
    folder = Path(__file__).resolve().parents[3]/'Assets/Maps/Alpes/Traverse/Textures'
    folder.mkdir(parents=True,exist_ok=True)
    n = 2048
    rng = np.random.default_rng(16215)
    y,x = np.indices((n,n),dtype='f')/n

    def fb(rows,columns):
        return map_coordinates(rng.standard_normal((rows,columns),dtype='f'),
                               (y*rows,x*columns),mode='grid-wrap',order=1)

    broad = fb(6,8)
    crumb = fb(96,73)
    flake = fb(395,487)
    sand = rng.standard_normal(x.shape,dtype='f')
    pocket = .64*fb(12,15)+.42*fb(49,20)+.26*crumb+.14*flake
    water = np.clip(.12-.31*broad-.46*pocket+.12*sand,0.,1.)
    # Coalescing ridges in the lee of the wind. Keep the metre-scale variation
    # in albedo and solve for centimetre-scale normals from the same surface.
    drift = fb(9,37)*.8+fb(42,205)*.42+fb(100,630)*.24
    wind = np.sin(2*np.pi*(31*x+6*y)+2.3*broad+2.*drift)
    seam = np.clip((np.abs(wind)-.76)*4.16,0.,1.)**2
    icy = .29*drift+.26*crumb+.18*flake+.16*sand-.38*seam
    # Broken shale, aggregate, small fissures. A changing orientation at
    # each scale avoids long regular bands across the roadway.
    strata = np.abs(.62*fb(19,25)+.44*fb(80,46)+.08*flake)
    cracks = np.exp(-np.square(strata*14))
    mineral = .5+.112*pocket+.12*crumb+.088*flake+.062*sand-.19*cracks
    relief = gaussian_filter(4.6*drift+3.6*crumb+2.8*flake+1.68*sand-4.5*seam-3.8*cracks,
                             .78,mode='wrap')
    dy,dx = [(np.roll(relief,-1,i)-np.roll(relief,1,i))*n/32000 for i in (0,1)]
    normal = np.stack((-dx,dy,np.ones_like(x)),axis=-1)
    normal /= np.linalg.norm(normal,axis=-1,keepdims=True)
    for label,layer in [('Masks',np.stack((mineral,water,.53+.41*icy),-1)),('Normal',.5+.5*normal)]:
        values = np.rint(255*np.clip(layer,0,1)).astype('u1')
        Image.fromarray(values).save(folder/f'T_Weather_{label}.png',compress_level=3)
        print(label,values.mean((0,1)),values.std((0,1)))


if __name__ == '__main__':
    bake()
