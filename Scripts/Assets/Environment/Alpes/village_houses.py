"""Original Alpes roadside buildings. Run from Sports/ with numpy, scipy and Pillow."""
from io import BytesIO
import json
from pathlib import Path
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import zoom
from mesh import tangent_frame, unit

STONE, LIME, BOARDS, SLATE, WALNUT, PINE, SHUTTER, COPPER, GLASS, CURTAIN, DOOR, BARN, \
    DECK, SCHIST, TRIM, IRON = range(16)
N = 512
ROOT = Path('Assets/Environment/Work')


def atlas(farm):
    rng = np.random.default_rng(16017 + farm)
    y, x = np.indices((N, N), dtype='f')
    x, y = x/N, y/N

    def noise(w, h):
        return zoom(rng.standard_normal((h, w)).astype('f'), (N/h, N/w), order=1)

    grain = noise(N, N)
    fine = noise(125, 125)
    cloud = noise(16, 16)
    macro = noise(5, 5)
    textures = np.empty((4*N, 4*N, 3), dtype='uint8')

    def put(k, base, tone, decor=None):
        rgb = np.clip(np.array(base) + tone[:, :, None], 0, 255).astype('uint8')
        if decor:
            im = Image.fromarray(rgb)
            decor(ImageDraw.Draw(im))
            rgb = np.asarray(im)
        u, v = k%4*N, k//4*N
        textures[v:v+N, u:u+N] = rgb

    # Irregular block courses. Widen, roughen and weather the mortar near the foundation.
    for key, rows, cols in ((STONE, 15, 21), (SCHIST, 8, 12)):
        yy = (y+.0045*noise(36, 25)+.0018*fine)*rows
        row = np.floor(yy).astype(int)
        xx = (x+.0045*noise(26, 32)+.0019*grain)*cols + rng.random(rows+3)[row]
        col = np.floor(xx).astype(int)
        tint = rng.normal(0, 14, (rows+3, cols+4))[row, col]
        variation = rng.normal(0, 1, (rows+3, cols+4))[row, col]
        dist = np.minimum(np.minimum(xx%1, 1-xx%1)*1.6, np.minimum(yy%1, 1-yy%1))
        facet = np.where(dist < .071, np.where(yy%1 < .5, 9, -24), 0)
        tone = np.where(dist < .036, -47., facet+tint) + cloud*5 + fine*8 + grain*7
        base = ([162, 151, 133] if farm else [141, 134, 124]) + variation[:, :, None]*[7, 0, -7]
        put(key, base, tone - 13*y)

    put(LIME, [222, 211, 187] if farm else [226, 220, 206],
        macro*4 + fine*2 + grain*4 - 32*np.exp(-12*y) - 16*np.exp(-15*(1-y))
        - 9*np.abs(noise(100, 6))*np.exp(-10*y))

    # Staggered slate courses, darkened overlaps and chipped edges.
    yy = (y+.0016*grain)*21
    xx = x*32 + .5*(np.floor(yy)%2) + .016*fine
    tiles = rng.normal(0, 11, (24, 36))[np.floor(yy).astype(int), np.floor(xx).astype(int)]
    seam = np.minimum(xx%1, 1-xx%1)
    shade = np.where((seam < .052) | (yy%1 < .095), -46,
                     np.where((yy%1 > .924) | (xx%1 > .916), 15, 0))
    put(SLATE, [96, 89, 79] if farm else [82, 86, 90],
        tiles + shade + 20*(yy%1-.5) + 6*fine + 5*grain + 5*macro)

    def shutter(d):
        for h in [85, 425]:
            d.rectangle((0, h, 511, h+11), (51, 45, 39))
            for c in [20, 457]:
                d.ellipse((c, h+2, c+10, h+9), (121, 107, 86))

    # All timber axes run vertically in the source. Rotate UVs for horizontal members.
    for key, count, base in [(WALNUT, 1, [88, 54, 33]), (PINE, 1, [142, 89, 49]),
                             (TRIM, 1, [184, 148, 102]), (DECK, 12, [118, 82, 56]),
                             (BOARDS, 32, [113, 75, 46] if farm else [138, 90, 52]),
                             (SHUTTER, 6, [72, 91, 73] if farm else [124, 57, 39]),
                             (BARN, 15, [114, 74, 44]), (DOOR, 9, [117, 77, 49])]:
        t = x*count
        profile = rng.normal(0, 8, count+1)[np.floor(t).astype(int)]
        rings = np.sin((x+.003*noise(17, 5))*470 + fine*.23)
        gaps = np.where(t%1 < .035, -39, np.where(t%1 > .96, 12, 0)) if count>1 else 0
        put(key, base, rings*5 + noise(182, 8)*8 + 5*grain + 3*cloud + gaps + profile
            - 18*np.exp(-14*y), shutter if key == SHUTTER else None)
    put(COPPER, [108, 86, 68], macro*6 + grain*4 + 7*noise(48, 4))
    put(IRON, [53, 53, 50], fine*4 + grain*4 + 5*macro)

    for k in [GLASS, CURTAIN]:
        def panes(d):
            frame = (158, 113, 75) if farm else (188, 159, 119)
            for offset, width, col in [(0, 22, (47, 33, 23)), (20, 19, frame), (40, 7, (52, 41, 34))]:
                d.rectangle((offset, offset, 511-offset, 511-offset), outline=col, width=width)
            d.rectangle((243, 19, 264, 491), frame)
            d.rectangle((22, 159, 490, 173), frame)
        tone = -29*y + 4*macro + grain*1.5 - 32*np.exp(-12*y)
        if k == CURTAIN:
            tone += np.clip((np.abs(x-.5)-.315+.06*np.cos(y*4.1))*35, 0, 1)*(58+13*np.sin(x*156))
        put(k, [63, 78, 89] if k == GLASS else [65, 70, 68], tone, panes)

    buf = BytesIO()
    Image.fromarray(textures).save(buf, format='JPEG', quality=92, subsampling=0)
    return buf.getvalue()


class House:
    def __init__(self, farm):
        self.farm = farm
        self.pos, self.norm, self.tex, self.tris = [], [], [], []
        self.wall = 0
        self.width, self.depth = (8.35, 6.44) if farm else (11.32, 8.1)
        self.eave, self.rise = (5.51, 2.45) if farm else (8.16, 2.14)

    def face(self, p, tile, rotate=False, uv=None):
        points = np.array(p, dtype=float)
        if self.wall in (1, 3):
            points[:, [0, 2]] = points[:, [2, 0]] * (1, -1)
        if self.wall >= 2:
            points[:, [0, 2]] *= -1
        n = unit(np.cross(points[1]-points[0], points[2]-points[0]))
        ix = len(self.pos)
        self.pos.extend(points)
        self.norm.extend([n]*len(p))
        for j in range(2, len(p)):
            self.tris.append((ix, ix+j-1, ix+j))
        if uv is None:
            uv = np.array([(0, 1), (1, 1), (1, 0), (0, 0)])[:len(p)]
        if rotate:
            uv = uv[:, ::-1]
        self.tex.extend((np.array([tile%4, tile//4]) + .009 + .982*uv)*.25)

    def box(self, x, y, z, w, h, d, mat, *, pitch=0, rake=0, cap=None, front=None):
        # Rectangular prism sheared vertically along X or Z, with upright fascia.
        def point(a,b,c):
            return x+a*w/2, y+(b*h + a*pitch*w + c*rake*d)/2, z+c*d/2
        a,b,c,e = (point(i,j,1) for i,j in ((-1,-1),(1,-1),(1,1),(-1,1)))
        f,g,k,l = (point(i,j,-1) for i,j in ((-1,-1),(1,-1),(1,1),(-1,1)))
        beam = mat in (WALNUT, PINE, TRIM)
        self.face([a,b,c,e], front if front is not None else mat, beam and w>h)
        self.face([g,f,l,k], mat, beam and w>h)
        self.face([f,a,e,l], mat, beam and d>h)
        self.face([b,g,k,c], mat, beam and d>h)
        self.face([e,c,k,l], mat if cap is None else cap, cap == SLATE or (beam and cap is None and w>d))
        self.face([f,g,b,a], mat, beam and w>d)

    def shell(self):
        b, w, d = self.box, self.width, self.depth
        farm, e = self.farm, self.eave
        base = 2.6 if farm else .79
        b(0, (base-2.8)/2, 0, w+.08, base+2.8, d+.08, STONE)
        b(0, (base+e)/2, 0, w, e-base, d, BOARDS if farm else LIME)
        b(0, base+.014, 0, w+.18, .148, d+.18, WALNUT if farm else SCHIST)
        if not farm:
            b(0, 5.52, 0, w+.09, .14, d+.09, PINE)
        for i in [-1,1]:
            for j in [-1,1]:
                b(i*(w/2-.046), (e+base)/2, j*(d/2-.046), .215, e-base, .215, WALNUT)
        # Gable faces share a ridge along Z on the farm, along X on the inn.
        for r in ([0,2] if farm else [1,3]):
            self.wall = r
            a, v = (w/2, d/2) if farm else (d/2, w/2)
            self.face([(-a,e,v),(a,e,v),(0,e+self.rise,v)], BOARDS,
                      uv=np.array([(0,1),(1,1),(.5,0)]))
            b(0,e-.04,v,2*a+.18,.22,.22,WALNUT)
            b(0,e+self.rise*.42,v,.16,self.rise*.87,.19,PINE)
            for side in [-1,1]:
                b(side*.74,e+.67,v+.012,.57,.74,.12,WALNUT,front=SHUTTER)

        self.wall = 0 if farm else 1
        slope = self.rise / a
        length = 2*v+1.33
        half = a+.61
        high = e+self.rise
        for side in [-1,1]:
            x = side*half/2
            pitch = -side*slope
            cy = high-slope*half/2
            b(x,cy,0,half,.23,length,WALNUT,pitch=pitch,cap=SLATE)
            for end in [-1,1]:
                b(x,cy-.026,end*length/2,half+.01,.29,.096,PINE,pitch=pitch)
                b(side*(a-.26),e-.19,end*(v+.33),.18,.25,.71,WALNUT)
            b(side*half,cy-slope*half/2-.06,0,.169,.18,length+.05,IRON)
            for z in np.linspace(-v-.43,v+.43,10 if farm else 13):
                b(side*(a+.225),e-.245-slope*.225,z,.727,.19,.132,PINE,pitch=pitch)
            for end in [-1,1]:
                b(side*(a+.106),(e-.31)/2,end*(v-.247),.096,e-.08,.094,COPPER)
        b(0,high+.083,0,.306,.164,length+.105,IRON)
        for offset in ([-2.01] if farm else [-3.51, 3.23]):
            x = 1.38 if offset<0 else -1.2
            b(x,high-.145,offset,.68,1.61,.744,SCHIST)
            b(x,high+.671,offset,.81,.102,.87,IRON)
            b(x,high+.856,offset,.53,.276,.51,IRON)
            b(x,high+1.01,offset,.82,.084,.89,SLATE)
        self.wall = 0

    def window(self, x, bottom, z, w=1.18, h=1.43, *, shutters=False, drapes=False):
        b = self.box
        y = bottom+h/2
        glazing = CURTAIN if drapes else GLASS
        b(x,y,z+.038,w,h,.182,WALNUT,front=glazing)
        b(x,bottom-.045,z+.109,w+.22,.093,.288,SCHIST if bottom < 2 else PINE)
        if shutters:
            for s in [-1,1]:
                b(x+s*(w*.736+.028),y,z+.065,w*.456,h-.012,.085,SHUTTER)
            b(x,y+h*.5+.052,z+.137,w+.18,.128,.296,WALNUT)

    def balcony(self, x, floor, z, length):
        b = self.box
        depth = 1.04 if self.farm else 1.23
        edge = z+depth-.074
        b(x,floor-.124,z+depth/2,length,.21,depth+.046,WALNUT,cap=DECK)
        b(x,floor-.117,edge+.069,length+.136,.234,.115,PINE)
        for dy in [.147,.967]:
            b(x,floor+dy,edge,length+.06,.109,.119,PINE)
        for s in [-1,1]:
            for dy in [.147,.967]:
                b(x+s*(length*.5-.064),floor+dy,z+depth*.5,.111,.104,depth,WALNUT)
            for i in range(1,4):
                b(x+s*(length*.5-.064),floor+.56,z+depth*i*.226,.061,.786,.169,PINE)
        spans = 3 if self.farm else 4
        for i in range(spans+1):
            p = x+(length-.172)*(i/spans-.5)
            b(p,floor+.476,edge,.138,1.051,.155,WALNUT)
            b(p,floor-.319,z+depth/2,.181,.21,depth+.144,WALNUT)
            b(p,floor-.617,z+.315,.156,.207,.668,PINE,rake=.831)
        bars = 6 if self.farm else 7
        for i in range(spans):
            for j in range(1,bars+1):
                p = x+(length-.172)*((i+j/(bars+1))/spans-.5)
                b(p,floor+.566,edge,.158 if self.farm else .155,.798,.076,
                  PINE if (j+i)%4 else WALNUT)

    def entrance(self, x, z):
        b = self.box
        b(x,1.111,z+.092,1.452,2.257,.229,WALNUT,front=DOOR)
        for s in [-1,1]:
            b(x+s*.764,1.137,z+.151,.143,2.263,.276,PINE)
        b(x,2.281,z+.14,1.797,.212,.324,PINE)
        b(x,1.632,z+.216,.739,.694,.085,WALNUT,front=GLASS)
        b(x+.497,1.049,z+.287,.159,.054,.139,IRON)
        for i in range(2):
            b(x,.042-.084*i,z+.217+i*.337,1.906,.132,.393,SCHIST)
        b(x,2.48,z+.461,2.183,.118,.952,WALNUT,rake=-.234,cap=SLATE)
        for s in [-1,1]:
            b(x+s*.766,2.225,z+.513,.108,.151,.635,PINE,rake=.358)

    def facade(self):
        b = self.box
        farm = self.farm
        for r in range(4):
            self.wall = r
            z = self.width/2 if r%2 else self.depth/2
            if farm:
                if r == 0:
                    self.entrance(-2.41,z)
                    b(1.344,1.186,z+.098,3.683,2.389,.153,WALNUT,front=BARN)
                    for dx in [-1,1]:
                        b(1.344+dx*.914,1.223,z+.233,1.779,.111,.092,TRIM,pitch=dx*.872)
                    for x in [-.51,1.344,3.201]:
                        b(x,1.18,z+.19,.087,2.379,.118,PINE)
                    for h in [.118,2.287]:
                        b(1.344,h,z+.194,3.82,.133,.139,PINE)
                    self.balcony(.62,2.844,z,6.064)
                    self.window(-2.999,3.523,z,1.03,1.213,shutters=True)
                    self.window(-.565,2.924,z,1.22,1.99,drapes=True)
                    self.window(2.248,3.417,z,1.17,1.442,shutters=True,drapes=True)
                elif r == 2:
                    for x in [-2.52,0,2.52]:
                        self.window(x,3.366,z,1.2,1.4,shutters=True,drapes=x<1)
                        self.window(x,1.067,z,.953,1.061)
                    b(0,2.636,z+.382,8.964,.153,.939,WALNUT,cap=SLATE,rake=-.297)
                else:
                    for x in [-1.542,1.463]:
                        self.window(x,3.335,z,1.204,1.316,shutters=True,drapes=x<0)
                        if x<0 and r==1:
                            self.entrance(x,z)
                        else:
                            self.window(x,.819,z,1.079,1.241,shutters=True)
                    for x in [-2.51,0,2.54]:
                        b(x,4.008,z+.048,.118,2.67,.106,WALNUT)
            elif r == 0:
                self.entrance(0,z)
                for x in [-4.33,-2.302,2.302,4.33]:
                    self.window(x,.892,z,1.321,1.446,drapes=x>0)
                for level in [2.825,5.55]:
                    self.balcony(0,level,z,10.196)
                    for x in [-3.89,-1.342,1.342,3.89]:
                        tall = abs(x)<2
                        self.window(x,level+(.07 if tall else .674),z,1.243,
                                    2.09 if tall else 1.456,shutters=not tall,drapes=(x<0)==(level<5))
            elif r == 2:
                for level in [0,2.825,5.55]:
                    for x in [-3.77,0,3.77]:
                        self.window(x,level+.723,z,1.246,1.395,shutters=level>1,drapes=x==0)
            else:
                for level in [0,2.825,5.55]:
                    for x in [-1.914,1.914]:
                        self.window(x,level+.765,z,1.159,1.35,shutters=level>2,drapes=x>0)
        self.wall=0


def build(code):
    farm = code == 'H02'
    house = House(farm)
    house.shell()
    house.facade()
    pos, norm, uv, idx = map(np.array, (house.pos, house.norm, house.tex, house.tris))
    tangents = tangent_frame(pos, uv, norm, idx, [])
    assert np.allclose(np.linalg.norm(norm, axis=1), 1)
    assert len(idx)<4000, len(idx)
    print(code, len(idx), 'triangles', pos.min(0), pos.max(0))
    data = bytearray()
    views, access = [], []

    def pack(buf, **kw):
        views.append(dict(buffer=0,byteOffset=len(data),byteLength=len(buf),**kw))
        data.extend(buf)
        data.extend(bytes(-len(data)%4))
        return len(views)-1

    for i, a in enumerate((pos, norm, tangents, uv, idx.ravel())):
        arr = a.astype('<u2' if i==4 else '<f4')
        assert np.isfinite(arr).all()
        access.append(dict(bufferView=pack(arr.tobytes(),target=34963 if i==4 else 34962),
                           count=len(arr),componentType=5123 if i==4 else 5126,
                           min=np.atleast_1d(arr.min(0)).tolist(),max=np.atleast_1d(arr.max(0)).tolist(),
                           type='SCALAR' if i==4 else f'VEC{arr.shape[1]}'))
    image = dict(name='T_'+code+'_BaseColor',bufferView=pack(atlas(farm)),mimeType='image/jpeg')
    pbr = dict(baseColorTexture=dict(index=0),roughnessFactor=.83,metallicFactor=0)
    prim = dict(attributes=dict(POSITION=0,NORMAL=1,TANGENT=2,TEXCOORD_0=3),indices=4,material=0)
    name = 'SM_'+code
    doc = dict(asset=dict(version='2.0', generator='Ridge Ride Village'),scene=0,
               scenes=[dict(nodes=[0])],nodes=[dict(name=name,mesh=0)],
               meshes=[dict(name=name,primitives=[prim])],materials=[dict(name='M_'+code,pbrMetallicRoughness=pbr)],
               textures=[dict(source=0)],images=[image],accessors=access,bufferViews=views,
               buffers=[dict(byteLength=len(data))])
    body=json.dumps(doc,separators=(',',':')).encode()
    body+=b' '*(-len(body)%4)
    out=ROOT/code/'V01'/'Export'
    out.mkdir(exist_ok=True, parents=True)
    (out/(name+'.glb')).write_bytes(struct.pack('<4sIII4s',b'glTF',2,28+len(body)+len(data),len(body),b'JSON')+
                                   body+struct.pack('<I4s',len(data),b'BIN')+data)


if __name__=='__main__':
    for code in (sys.argv[1:] or ('H01','H02')):
        if code not in ('H01','H02'):
            raise ValueError(code)
        build(code)
