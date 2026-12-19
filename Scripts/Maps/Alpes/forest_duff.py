"""Four metres of Alpine forest floor. Distances in texels, relief in mm."""
from pathlib import Path
from math import cos, sin, tau

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, zoom


N = 2048
OUT = Path(__file__).resolve().parents[3]/'Assets/Maps/Alpes/Traverse/Textures'


def blur(field, width):
    return gaussian_filter(field, width, mode='wrap')


def bake():
    rng = np.random.default_rng(14150)
    u = rng.uniform

    def noise(period):
        grid = rng.standard_normal((N//period,)*2, dtype='f')
        return zoom(grid, period, order=1, grid_mode=True, mode='grid-wrap')

    bank, humus, clods, grit, dust = map(noise, (256, 64, 16, 4, 1))
    pockets = np.clip(.6*humus+.32*bank+.25*clods, -1, 1)
    damp = np.clip(-pockets-.23*grit, 0, 1)
    elevation = 6.*bank+3.*humus+1.4*clods+.95*grit+.42*dust
    soil = 7*bank+7*humus+8*clods+11*grit+8*dust-9*damp
    colour = np.array([112,89,73], dtype='f')+soil[...,None]
    colour[:,:,0] += 6*pockets
    colour[:,:,2] -= 4*pockets

    def patch(x,y,radius):
        j,k = int(y),int(x)
        local = np.arange(-radius,radius+1)
        idx = np.ix_((j+local)%N,(k+local)%N)
        return idx, local[None,:]+k-x, local[:,None]+j-y

    # Thin exposed roots fork, taper and disappear under deposits of duff.
    # Combine overlapping cross sections by their maximum, including forks.
    roots = np.zeros_like(bank)
    def grow(x,y,angle,length,radius,depth):
        bend = 0.
        step = max(1.,radius*.33)
        fork = int(length*u(.23,.64)/step)
        for index in range(int(length/step)):
            t = index*step/length
            size = radius*(1-.79*t)*(.97+.06*sin(18*t))
            if depth and index==fork:
                grow(x,y,angle+rng.choice([-1,1])*u(.42,1.1),length*.56,size*.56,depth-1)
            idx,dx,dy = patch(x,y,int(size)+2)
            cover = np.clip(.86-.46*pockets[idx]-.14*grit[idx],.08,1)
            shape = np.maximum(0.,1.-(dx*dx+dy*dy)/(size*size))**.68
            fade = min(1.,.26+t*13.,(1.-t)*10.)
            roots[idx] = np.maximum(roots[idx],shape*size*cover*fade)
            bend = .88*bend+u(-.042,.042)
            angle += bend
            x += step*cos(angle)
            y += step*sin(angle)

    for _ in range(25):
        grow(*u(0,N,2),u(0,tau),u(160,572),u(3.,12.),2)
    elevation += 1.13*roots
    root_tone = np.clip(roots*.57,0,1)
    colour += root_tone[...,None]*(np.array([139,108,81])+
                                  (9*clods+10*dust+6*grit)[...,None]-colour)

    # Accumulations follow hollows, with drier leaves and curled shards above.
    for kind,count in [('stone',4850),('chip',3150),('leaf',420),('needle',22900)]:
        for _ in range(count):
            x,y = rng.integers(0,N,2)
            if u(0,1)>.73-.45*pockets[y,x] or roots[y,x]>3:
                continue
            angle = u(0,tau)
            if kind=='needle':
                length,width = u(4.,16.),u(.46,1.1)
                tint = (143,97,51)
            elif kind=='stone':
                length = min(16.,1.65+2.25*rng.pareto(1.85))
                width = length*u(.44,.92)
                tint = (131,120,106)
            elif kind=='leaf':
                length = u(11.,30.)
                width = length*u(.36,.67)
                tint = [(129,83,42),(148,109,53),(101,90,50)][rng.integers(3)]
            else:
                length = min(36.,2.6+5.*rng.pareto(1.95))
                width = length*u(.11,.43)
                tint = (134,99,67)
            idx,dx,dy = patch(x,y,int(length)+2)
            s = (dx*cos(angle)+dy*sin(angle))/length
            v = (dy*cos(angle)-dx*sin(angle))/width
            if kind=='needle':
                v += u(-1.35,1.35)*s*s
                dist = np.maximum(abs(s),abs(v)+.31*s*s)
                relief = .99
                tone = s*14.
            elif kind=='stone':
                dist = np.hypot(s,v)*(1.+.15*np.cos(3*np.arctan2(v,s)+angle))
                relief = min(8.,width*.98)
                tone = 13*s+8*v
            elif kind=='leaf':
                v += .25*s*s-.12*s
                dist = np.abs(v)+abs(s)**1.72+.075*np.sin(24*s+angle)
                vein = np.maximum(1.-np.abs(v)*13.,0.)
                ribs = (np.cos(17*s-6*abs(v))*.5+.5)**5
                tone = 25*vein+17*ribs+8*v+10*s
                relief = 1.3+.8*vein+1.7*abs(v)
            else:
                dist = np.maximum(abs(s+v*.18),abs(v)+.25*s+.13*np.sin(8*s))
                tone = 12*np.cos(v*9)+12*s
                relief = min(width*1.4,5.)
            opacity = np.clip((1.-dist)*min(width,5.)+.18,0.,1.)
            body = np.maximum(0.,1.-.56*dist)*opacity
            elevation[idx] += relief*body
            hue = np.array(tint)+u(-38,47)
            rgb = colour[idx]
            rgb += opacity[...,None]*(hue+(tone+6*dust[idx])[...,None]-rgb)
            colour[idx] = rgb

    # No directional light in albedo. A narrow contact rim follows the relief.
    pits = np.maximum(blur(elevation,2.3)-elevation,0.)
    colour -= np.minimum(pits*13.,29.)[...,None]
    colour += np.array([114,90,73])-colour.mean((0,1),dtype='d')
    h = blur(elevation,.69)
    dy,dx = [(np.roll(h,-1,i)-np.roll(h,1,i))*N/8000. for i in (0,1)]
    normal = np.stack([-dx,dy,np.ones_like(h)],axis=-1)
    normal /= np.linalg.norm(normal,axis=-1,keepdims=True)
    OUT.mkdir(parents=True,exist_ok=True)
    for suffix,data in [('BaseColor',colour),('Normal',(normal+1)*127.5)]:
        pix = np.clip(np.rint(data),0,255).astype('u1')
        for line in (pix,pix.swapaxes(0,1)):
            seam = np.abs(line[0].astype('f')-line[-1]).mean()
            step = np.abs(line[1::8].astype('f')-line[::8]).mean()
            print(suffix,'seam ratio',round(float(seam/step),3))
            assert seam < 1.45*step
        print(suffix,'mean',pix.mean((0,1)),'std',pix.std((0,1)))
        Image.fromarray(pix).save(OUT/f'T_Duff_{suffix}.png',compress_level=3)


if __name__ == '__main__':
    bake()
