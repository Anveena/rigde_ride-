"""K07–09 V02 alpine skyline. Dimensions in metres, from the local IGN swaths."""
from io import BytesIO
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from horizon import BOTTOM, GROUPS, load_region, group, terrain, smooth
from relief_outcrops import write


def erode(code, region):
    width, depth, peak = GROUPS[code]
    # Preserve the curved DEM transect and sea of overlapping mountain skirts.
    base, _ = terrain(code, region)
    h, w = base.shape
    v, u = np.indices(base.shape, dtype='f')
    v /= h-1
    u /= w-1
    rng = np.random.default_rng(5400 + int(code[1:]))

    def field(nx, ny, x=u, y=v):
        noise = rng.standard_normal((ny,nx), dtype='f')
        return map_coordinates(noise, (y*(ny-1),x*(nx-1)), order=1, mode='reflect')

    # Broad concavities from the surveyed valleys. Curving, oblique fractures
    # cut their exposed shoulders. Ridge crests taper toward the saddles.
    shoulder = base - gaussian_filter(base, 41)
    spur = base - gaussian_filter(base, 11)
    crown = smooth((base+540)/(peak+540))
    fissure = u + .115*(v-.5) + .021*field(6,4) + .005*field(24,8)
    tilted = v + .19*u + .037*field(7,4)
    def fracture(nx, ny):
        joint = np.abs(field(nx,ny,fissure,tilted))
        return .62 - np.minimum(joint,1.95)
    bulk = 102*fracture(21,7) + 53*fracture(39,11) + 26*fracture(78,16)
    split = 12*fracture(136,35) + 5*fracture(237,82)
    lip = np.tanh(shoulder/83)*94 + 24*np.tanh(spur/21)
    z = base + smooth((base-BOTTOM)/870)*(
        lip + (bulk+split)*(.57+.58*crown) + 86*field(16,6)*crown)
    z = BOTTOM+(z-BOTTOM)*((peak-BOTTOM)/(z.max()-BOTTOM))
    z = np.clip(z,BOTTOM,peak)

    # Deposits along the curved gullies. Evaluate undulations in local height,
    # keeping the rock grain continuous over the entire mesh UV chart.
    contour = z/1830 + .66*u + .18*v + .065*field(13,6) + .019*field(46,19)
    shale = field(112,93,fissure,contour)*.64 + field(225,189,fissure,contour)*.3
    grit = field(633,368)
    fleck = field(1346,821)
    grade_y, grade_x = np.gradient(gaussian_filter(z,1.13),depth/(h-1),width/(w-1))
    grade = np.hypot(grade_x,grade_y)
    basin = np.tanh((gaussian_filter(z,26)-z)/58)
    chute = np.tanh((gaussian_filter(z,5)-z)/12)
    cavity = np.tanh((gaussian_filter(z,1.1)-z)/3.)
    warm = field(15,9)
    # No baked azimuth. UE rotates the individual masses independently.
    micro = 16*shale + 7*grit + 3*fleck
    occlusion = 21*basin + 16*chute + 10*cavity
    grey = 118 + micro - occlusion - 15*smooth((grade-.55)/1.2)
    rock = np.stack((grey+9*warm,grey-3+4*warm,grey-7-5*warm),axis=2)
    # Blend the lower faces gradually into patches of darker, wooded spurs.
    treeline = smooth((105-z + 75*warm+62*grit+40*fleck)/216)
    moss = smooth((1.31-grade+.19*shale)/.68)*smooth((550-z+81*warm)/430.)
    green = 110 + 11*warm + .79*micro - .62*occlusion
    pasture = np.stack((green-4-54*treeline,green+1-39*treeline,green-27-23*treeline),axis=2)
    rock += (pasture-rock)*moss[...,None]
    # Snow tongues descend along concave gullies, breaking up on steep faces.
    line = {'K07':855,'K08':990,'K09':1300}[code]
    bank = z-line+278*basin+177*chute+45*shale+42*warm+22*grit
    snow = smooth(.55+bank/120)*smooth((1.89-grade+.27*chute+.2*shale)/.79)
    snow *= smooth((z-460)/272.)
    ice = np.array([191,199,208],dtype='f') + (
        3*grit+5*shale+2*fleck-.61*occlusion)[...,None]
    rock += (ice-rock)*snow[...,None]
    buf = BytesIO()
    Image.fromarray(rock.clip(19,235).astype('uint8')).save(buf, format='PNG', compress_level=2)
    print(code, 'snow fraction', round(float(snow[z>0].mean()),4), flush=True)
    return z,buf.getvalue()


if __name__ == '__main__':
    region = load_region()
    for key in sys.argv[1:] or GROUPS:
        write(key, group(key,region,sculpt=erode,grid_size=(312,156)), version='V02')
