"""Alpes weathering from V01 atlases. RGB is sRGB albedo, A linear roughness."""
from io import BytesIO
from pathlib import Path
import json
import struct
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates

ROOT = Path(__file__).resolve().parents[4]/'Assets/Environment/Work'
IDS = 'A01 A02 C01 C02 D01 D02 G01 G02 G06 J09 K04'.split()


def clamp(x):
    return x.clip(0,1)


def resurface(key, name, image):
    rng = np.random.default_rng(587+sum((i+1)*ord(c) for i,c in enumerate(key+name)))
    rgb = np.array(image,dtype='f')
    h,w,_ = rgb.shape
    y,x = np.indices((h,w),dtype='f')
    y /= h
    x /= w

    def field(height,width=None):
        width = width or height
        a = rng.standard_normal((height,width),dtype='f')
        return map_coordinates(a,[y*height,x*width],order=1,mode='grid-wrap')

    def stain(weight,colour):
        rgb[:] += weight[...,None]*(np.array(colour,dtype='f')-rgb)

    base,patch,flake = field(6),field(26),field(131)
    grit = rng.standard_normal((h,w),dtype='f')
    grey = rgb.mean(2)
    if name=='Bark':
        # The dark seams remain open between plates. Lichen colonises raised scales.
        flecks = field(311)
        bleached = clamp(.8*base+.49*patch+.39*flake+.12*grit-.29)
        lichen = clamp((.66*base+patch+.64*flake+.32*flecks+.11*grit-1.2)*2.4)*clamp((grey-33)/45)
        stain(.45*bleached,(126,111,86))
        stain(.86*lichen,(110,120,76))
        rgb += (7*flecks+5*grit+6*base)[...,None]
        roughness = .81 + .08*lichen - .11*bleached+.05*flake
    elif name=='Break':
        radius = np.hypot(x-.5,y-.5)
        stain(clamp(.3+radius*.55+.09*base+.1*patch)*clamp((grey-38)/60),(133,116,92))
        rgb += (6*field(74,625)+9*patch+7*grit-12*clamp((radius-.39)*14))[...,None]
        roughness = .83+.064*patch+.03*flake
    elif name=='Loam':
        wet = clamp(.48+base*.37+patch*.2+flake*.14)
        stain(.17+.15*wet,(63,59,54))
        rgb *= np.array((.91,1.06,1.17),dtype='f')
        rgb += (9*base+5*flake+4*grit)[...,None]
        roughness = .94-.31*wet+.04*flake
    elif name=='Serac':
        # Accumulation lines and fine trapped bubbles inside the blue ice.
        bed = 2*np.pi*(18*y+4*x+.27*base+.09*patch)
        frost = clamp((grey-135)/105+.18*base+.12*patch+.08*flake)
        veins = clamp((.17-np.abs(np.sin(bed)))*5)*clamp(.6+.5*patch)
        bubble = clamp((grit-2.08)*2.)
        stain(.56*(1-frost),(51,99,129))
        stain(.45*frost+.29*veins+.18*bubble,(213,224,228))
        rgb += (6*flake+3*grit)[...,None]
        roughness = .25+.48*frost+.08*veins+.03*flake
    elif name in ('Ribbon','Marker','Waymark'):
        # Maintain graphic boundaries through the cutout-free race stripe.
        crease = field(39,8) if name=='Ribbon' else field(17,235)
        scuff = clamp((.45*base+.42*patch+.7*flake+.35*grit-1.38)*2.)
        white = clamp((rgb[:,:,1]-115)/80)
        stain(scuff*.58,(126,110,85))
        rgb *= (.92+.022*crease+.025*patch+.018*grit)[...,None]
        roughness = .48+.17*scuff+.08*crease+.041*flake-.09*white
    else:
        # Differential erosion in tilted beds, with thin mineral seams and oxidation.
        angle = {'G01':(3,-8),'G02':(4,13),'J09':(6,21),'K04':(-3,7)}[key]
        phase = 2*np.pi*(angle[0]*x+angle[1]*y+.23*base+.073*patch+.022*flake)
        split = np.exp(-np.square(np.sin(phase)*7.5))*clamp(.61+.44*patch)
        lip = np.exp(-np.square((np.sin(phase)-.34)*6.))*clamp(.65+.41*patch)
        rust = clamp(.49*base+.61*patch+.33*flake+.09*grit-.61)
        stain(.56*rust,(136,93,62))
        stain(.23*clamp(-patch-.18*flake-.7),(74,78,73))
        rgb += (9*base+7*patch+6*flake-38*split+18*lip+5*grit)[...,None]
        roughness = .81+.047*flake+.068*split-.12*lip+.035*grit
    result = np.empty((h,w,4),dtype='u1')
    result[:,:,:3]=rgb.round().clip(4,242)
    result[:,:,3]=(roughness.clip(.21,.98)*255).round()
    return result


def bake(key):
    source = sorted((ROOT/key/'V01/Export').glob('*.glb'))[0]
    raw = source.read_bytes()
    n, = struct.unpack_from('<I',raw,12)
    glb = json.loads(raw[20:20+n])
    folder = ROOT/key/'V02/Textures'
    folder.mkdir(exist_ok=True,parents=True)
    for material in glb['materials']:
        name = material['name']
        idx = material['pbrMetallicRoughness']['baseColorTexture']['index']
        image = glb['images'][glb['textures'][idx]['source']]
        view = glb['bufferViews'][image['bufferView']]
        start = 28+n+view.get('byteOffset',0)
        src = Image.open(BytesIO(raw[start:start+view['byteLength']])).convert('RGB')
        data = resurface(key,name,src)
        path = folder/f'T_{key}_{name}_Weather.png'
        Image.fromarray(data).save(path,compress_level=2)
        print(path.name,src.size,data.mean((0,1)).round(1),flush=True)


if __name__=='__main__':
    for code in sys.argv[1:] or IDS:
        bake(code)
