"""Seeded periodic surface fields for the Alpes first articles. Run from Sports/."""
from pathlib import Path
import json
import struct
import numpy as np
import cv2
from PIL import Image

WORK = Path("Assets/Environment/Work")
rng = np.random.default_rng(27299)
TAU = 2*np.pi


def grid(size):
    global n, x, y
    n = size
    y, x = np.indices((n, n), dtype=np.float32)/n


def noise(w, h=None):
    h = h or w
    a = rng.standard_normal((h, w), dtype=np.float32)
    return cv2.remap(a, x*w, y*h, cv2.INTER_CUBIC, borderMode=cv2.BORDER_WRAP)


def cells(u, v, w, h):
    # First and second nearest distances in a wrapping jittered lattice.
    seeds = rng.uniform(.08, .92, (h, w, 2)).astype('f')
    a, b = u*w, v*h
    i, j = np.floor(a).astype('i'), np.floor(b).astype('i')
    near = np.full_like(a, 12)
    far = near.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            p, q = i+dx, j+dy
            s = seeds[q % h, p % w]
            d = (a-p.astype('f')-s[..., 0])**2+(b-q.astype('f')-s[..., 1])**2
            far = np.minimum(far, np.maximum(near, d))
            near = np.minimum(near, d)
    return np.sqrt(far)-np.sqrt(near)


def sat(a):
    return np.clip(a, 0, 1)


def rgb(base, light, tint=(1, 1, 1)):
    return np.array(base, 'f')+light[..., None]*np.array(tint, 'f')


def folder(key):
    p = WORK/key/'V01'/'Textures'
    p.mkdir(exist_ok=True, parents=True)
    return p


def surface(key, name, color, relief, rough, ao, width, length):
    # relief in millimetres, width and length in metres. UV origin at top left.
    def save(channel, a):
        Image.fromarray(np.clip(a, 0, 255).astype('uint8')).save(folder(key)/f'{name}_{channel}.png')
    save('BaseColor', color)
    save('ORM', np.stack([ao, rough, x*0], axis=2))
    def slope(axis, m):
        return (np.roll(relief, 1, axis)-np.roll(relief, -1, axis))*n/(2000*m)
    normal = np.stack([slope(1, width), -slope(0, length), 1+x*0], axis=2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    save('Normal', (normal+1)*127.5)
    if key == 'E01':
        lo, hi = float(relief.min()), float(relief.max())
        save('Height', (relief-lo)*255/(hi-lo))
        limits[name] = [lo, hi]


def forest():
    grid(2048)
    dust = noise(n)
    warp = .013*noise(5, 4)+.004*noise(20, 15)+.001*noise(66, 48)
    u, v = x+.008*noise(13, 22), y+warp
    crack = np.exp(-cells(u, v, 14, 48)*12)
    flake = np.exp(-cells(u, v, 32, 92)*8)
    grain = cv2.remap(noise(54, 567), x*n, v*n, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
    plate = noise(16, 68)*.66+noise(51, 110)*.43+noise(190, 315)*.32
    torn = sat((noise(7, 14)+.4*plate+.1*grain-1.35)*5)
    light = 13*grain+16*plate+9*dust+12*noise(6)-49*crack-24*flake
    bark = rgb([100, 74, 56], light, (1, .92, .83))+rgb([0]*3, torn, (65, 41, 20))
    surface('A01', 'Bark', bark, .41*grain+.82*plate-3.9*crack-1.4*flake-2*torn+.14*dust,
            207+8*grain-23*torn, 250-76*crack-33*flake, 3, 2)
    u, v = x-.48, y-.53
    r = np.hypot(u, v)+.006*noise(9)+.001*noise(71)
    t = np.arctan2(v, u)
    ring = (.5+.5*np.cos(560*r+4*np.sin(45*r)))**5
    split = 0
    for angle in rng.uniform(-np.pi, np.pi, 16):
        split += sat(1-np.abs(t-angle+.022*noise(26))*58)*sat((r-rng.uniform(.12, .43))*24)
    light = 10*dust-40*ring-95*split+10*noise(22)+30*sat(15*(r-.32))-60*sat(50*(r-.43))
    surface('A01', 'Break', rgb([178, 123, 74], light), .15*dust-.42*ring-3*split,
            195+dust*9, 254-102*split, .87, .87)
    soil = .9*noise(12)+noise(49)+.55*noise(188)+.28*noise(709)
    grit = sat((noise(74)+.3*noise(244)-1.22)*4)
    surface('A02', 'Loam', rgb([66, 47, 34], 10*soil+9*dust+33*grit),
            1.95*soil+.21*dust+2*grit, 145+22*soil+44*grit, 219+19*soil, 2, 2)
    data = Path('Assets/Environment/Vegetation/Foliage01/Export/Foliage01.glb').read_bytes()
    end = 20+struct.unpack_from('<I', data, 12)[0]
    doc = json.loads(data[20:end])
    view = doc['bufferViews'][doc['images'][0]['bufferView']]
    start = end+8+view.get('byteOffset', 0)
    (folder('B01')/'Sprays_BaseColor.png').write_bytes(data[start:start+view['byteLength']])


def glacier():
    grid(2048)
    veil = noise(5)+.4*noise(21)+.2*noise(96)
    fine = noise(n)
    u = x+.009*noise(13)+.001*noise(70)
    v = y+.015*veil+.001*noise(95)
    line = np.exp(-cells(u, v, 5, 4)*84)
    shards = np.exp(-cells(u, v, 13, 10)*49)*sat(veil+.5)
    fog = sat(.55+.31*veil+.13*noise(6, 70)+.06*fine)
    bubbles = sat((fine-1.72)*3)
    blue = rgb([63, 151, 188], fog, (149, 79, 54))
    white = line+.65*shards+.29*bubbles
    surface('C01', 'Serac', blue+rgb([0]*3, white, (97, 66, 53)), .33*veil+.1*fine-1.6*line-.9*shards,
            60+116*fog+50*white, 253-32*line, 2.3, 3)


def race():
    grid(512)
    fiber = np.cos(TAU*101*x)*np.sin(TAU*137*y)
    red = (x < .5).astype('f')
    surface('D01', 'Ribbon', rgb([247, 242, 232], red, (-23, -212, -206))+5*fiber[..., None],
            .046*fiber, 124+8*fiber, 253+fiber, 1, .18)
    grid(1024)
    # UV runs from top to foot of a 178 cm pole.
    d = y*178
    red = ((d < 33) | ((d > 38) & (d < 44)) | ((d > 49) & (d < 52))).astype('f')
    black = ((d > 138) | (abs(d-76) < 4) | (d < 2)).astype('f')
    scuff = noise(225, 52)+noise(n)
    paint = rgb([230, 224, 206], red, (-10, -194, -182))
    surface('D02', 'Marker', paint*(1-.88*black[..., None])+4*scuff[..., None],
            .04*scuff, 118+42*black+10*scuff, 250+scuff, .41, 1.78)


limits = {}


def snow():
    grid(2048)
    for name in ('Packed', 'Powder', 'Groom', 'Rut'):
        narrow = name in ('Groom', 'Rut')
        w = 1 if narrow else 4
        grains = noise(502*w, 2001)
        crust = noise(93*w, 384)+.46*noise(177*w, 711)
        drift = noise(4*w, 11)+.47*noise(12*w, 26)+.2*noise(35*w, 85)
        lip = np.tanh(3*drift)
        h = .18*grains+.34*crust+.77*drift+.53*lip
        if name == 'Powder':
            h = h*1.8+3*drift+1.3*lip
        elif name == 'Groom':
            h = .56*h+2.7*np.tanh(1.6*np.sin(TAU*(x*22+.024*drift)))
        elif name == 'Rut':
            t = x-.5+.033*np.sin(TAU*y)+.005*drift
            tread = sat(2*np.cos(TAU*(y*61+5*abs(t))))*sat(2*np.cos(TAU*22*t))
            h += 4*np.exp(-((abs(t)-.072)/.021)**2)-(9+1.6*tread)*np.exp(-(t/.049)**4)
        tone = 3*grains+2*crust+2*lip+np.minimum(h, 0)*1.5
        surface('E01', name, rgb([215, 226, 235], tone, (1.2, 1, .79)),
                h, (213 if name == 'Powder' else 169)+11*grains+7*crust, 248+np.minimum(h*2, 0), w, 4)
    (folder('E01')/'height_mm.json').write_text(json.dumps(limits, indent=2))


if __name__ == '__main__':
    forest()
    glacier()
    race()
    snow()
