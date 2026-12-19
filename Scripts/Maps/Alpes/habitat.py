"""Bake the lower mountain's understory and matching world-space material mask."""
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

import outcrop_scatter as terrain
from road_banks import centre_tree, station, surface, origin, step, tex, ease, stage
from trails import bed

dest=terrain.dest.parent/'Habitat'
valley=np.frombuffer(terrain.data,'<i4',offset=16+8*757*1009,count=2*513*769)[::2].reshape(769,513)*.01


def height(p):
    u,v=(([7056,5292]-p)/14).T
    h=bed(terrain.dem,u,v)
    inset=(u>=144)&(u<=272)&(v>=392)&(v<=584)
    h[inset]=bed(valley,(u[inset]-144)*4,(v[inset]-392)*4)
    return h


def habitat():
    # One field for the whole inset, including the terrain between shortcuts.
    # Integrate broad drainage and aspect before adding local canopy openings.
    rng=np.random.default_rng(190712)
    pitch=4*step
    y,x=np.indices((1024,1024),dtype=float)
    xy=origin+(np.stack([x,y],axis=-1)+.375)*pitch
    h=height(xy.reshape(-1,2)).reshape(x.shape)
    def noise(m):
        spacing=m/pitch
        grid=rng.normal(size=(int(1024/spacing)+5,)*2)
        return map_coordinates(grid,[y/spacing+1,x/spacing+1],order=3)
    smooth=gaussian_filter(h,2)
    dy,dx=np.gradient(smooth,pitch)
    grade=np.hypot(dx,dy)
    hollow=np.tanh((gaussian_filter(smooth,6)-smooth)/2.2)
    density=np.zeros_like(h)
    u,v=np.floor((terrain.trees.data-origin)/pitch).astype(int).T
    ok=(u>=0)&(v>=0)&(u<1024)&(v<1024)
    np.add.at(density,(v[ok],u[ok]),1)
    shade=1-np.exp(-4.6*gaussian_filter(density,1.35)-2.8*gaussian_filter(density,4.6))
    moisture=.41+.26*hollow-.18*np.tanh(dy*2)+.19*noise(64)+.15*noise(21)
    soil=(1-ease((grade-.48)/.49))*ease((357-h+23*noise(78))/106)
    # Dense stands have litter interiors. Ferns prefer damp breaks at their rims.
    crown=soil*ease(.035+.84*shade+.19*noise(32)+.116*noise(10))
    fern=soil*ease((177-h)/175)*ease(moisture+.36*shade-.46*crown**3+.31*noise(12)-.16)
    grass=soil*ease(.85-.76*crown-.29*fern+.18*noise(49)+.22*noise(14)-.2*grade)
    out=[]
    for channel in (fern,grass,crown):
        plane=Image.fromarray(np.rint(channel*255).astype('u1'))
        out.append(plane.resize((4096,4096),Image.Resampling.BICUBIC))
    atlas=Image.merge('RGB',out)
    return np.asarray(atlas)


def sample(atlas,p):
    i,j=np.clip(np.rint((p-origin)/step).astype(int),0,4095).T
    return atlas[j,i,:3].T/255.


def scatter(atlas):
    dest.mkdir(parents=True,exist_ok=True)
    mask=np.asarray(Image.open(tex/'T_Shoulder_Masks.png'))
    tiles=terrain.tiles[terrain.tiles[:,0]<398]
    grove=terrain.trees.data
    grove=grove[(grove[:,0]<4440)&(grove[:,1]>-3070)]
    wood=terrain.trees
    # Windthrow glades extend up the slope from fallen trunks. Derive the
    # prevailing fall line from the surrounding ground, not the log azimuth.
    fallen=terrain.records[terrain.records[:,0]==5,1:3]*.01
    fallen=fallen[(centre_tree.query(fallen)[0]>45)&(fallen[:,0]<4470)]
    upslope=np.column_stack([height(fallen+a)-height(fallen-a) for a in ([16,0],[0,16])])
    upslope/=np.maximum(np.linalg.norm(upslope,axis=1,keepdims=True),.1)
    cross_slope=np.column_stack((-upslope[:,1],upslope[:,0]))
    # Candidate counts budget detail over the fine terrain and stand interiors.
    # All clusters start in XY, never at paired offsets from the centreline.
    def patch(key,fine,stands,broad,group,radius,gap,size,sink):
        nonlocal wood
        rng=np.random.default_rng(190500+int(key[1:]))
        tree=key.startswith('N0')
        parents=np.vstack((
            [7056,5292]-14*(tiles[rng.integers(len(tiles),size=fine)]+rng.random((fine,2)))+rng.normal(0,9,(fine,2)),
            grove[rng.integers(len(grove),size=stands)]+rng.normal(0,7,(stands,2)),
            rng.uniform([1320,-2890],[4460,190],(broad,2))))
        # Broken drifts of young growth in each gap. Keep mature trees out
        # of the opening, with young alders mainly on the perimeter.
        recovery={'N02':18,'N11':286,'N13':102,'N14':94,'N15':105}.get(key,0)
        zone=np.repeat(np.arange(len(fallen)),recovery)
        a,b=rng.normal(size=(2,len(zone),1))
        glades=fallen[zone]+upslope[zone]*(26+30*a)+cross_slope[zone]*(14*b)
        parents=np.vstack((parents,glades))
        fern,grass,cover=sample(atlas,parents)
        altitude=height(parents)
        chance={
            'N01':.06+.7*cover,
            'N02':.04+.4*fern+.45*cover*(1-cover),
            'N03':.015+.62*cover**2,
            'N11':.035+.86*grass**1.6+.12*fern,
            'N12':.89*grass**3*ease((altitude-55)/122),
            'N13':.95*fern**1.85,
            'N14':.03+.51*fern+.35*cover*(1-cover),
            'N15':.07+.66*cover
        }[key]
        if tree or key in ('N13','N15'):
            chance*=ease((168-altitude)/110)
        if key=='N14':
            chance*=ease((248-altitude)/125)
        if recovery:
            tail=slice(-len(zone),None)
            preference={'N02':.19*cover,'N11':.10+.74*grass,'N13':.86*fern,
                        'N14':.07+.39*fern+.18*cover,'N15':.13+.43*cover}[key]
            chance[tail]=preference[tail]*ease((160-altitude[tail])/160)
        parents=parents[rng.random(len(parents))<chance]
        # Each colony has a shared age range and irregular elliptical footprint.
        counts=rng.integers(1,2*group,len(parents))
        index=np.repeat(np.arange(len(parents)),counts)
        yaw=rng.uniform(0,2*np.pi,len(parents))[index]
        spread=radius*rng.uniform(.56,1.44,len(parents))[index]
        a,b=rng.normal(size=(2,len(index)))*spread
        p=parents[index]+np.column_stack((a*np.cos(yaw)-.64*b*np.sin(yaw),a*np.sin(yaw)+.64*b*np.cos(yaw)))
        scale=rng.uniform(*size,len(parents))[index]*rng.uniform(.72,1.17,len(index))
        inside=((p>origin+10)&(p<origin+step*4086)).all(1)
        p,scale=p[inside],scale[inside]
        dist,k=centre_tree.query(p)
        s=station[k]
        fine_z,h,dx,dy,pix=terrain.ground(p)
        off=~fine_z
        q=p[off]
        h[off]=height(q)
        dx[off]=(height(q+[.1,0])-height(q-[.1,0]))*5
        dy[off]=(height(q+[0,.1])-height(q-[0,.1]))*5
        ok=(h<(168 if tree else 345))&(np.hypot(dx,dy)<(.70 if tree else 1.04))
        ok&=(s<6850)|(s>7180)|(dist>46)
        ok&=(s<10195)|(dist>22)
        ok&=off|((pix[:,4]==0) if tree else (pix[:,18]<75))
        ok&=dist>(6.95 if tree else 2.6 if key=='N14' else 1.62)
        ok&=terrain.shortcut.query(p,distance_upper_bound=5)[0]>(3.5 if tree else 1.18)
        ok&=terrain.features.query(p,distance_upper_bound=5)[0]>(3.6 if tree else .73)
        ok&=wood.query(p,distance_upper_bound=5)[0]>(3.35 if tree else .35)
        keep=np.flatnonzero(ok)
        pairs=cKDTree(p[keep]).query_pairs(gap,output_type='ndarray')
        ok[keep[pairs[:,1]]]=False
        p,h,dx,dy,scale,dist=p[ok],h[ok],dx[ok],dy[ok],scale[ok],dist[ok]
        if tree:
            wood=cKDTree(np.vstack((wood.data,p)))
            if key=='N02':
                scale*=rng.uniform(.53,1.05,len(scale))
        else:
            near=(dist<3.7)&fine_z[ok]
            h[near]=surface(p[near],mask)[0]
            scale*=.44+.56*ease((dist-1.52)/2.16)
        yaw=rng.uniform(-np.pi,np.pi,len(p))
        phi=np.cos(yaw)*dx+np.sin(yaw)*dy
        cross=-np.sin(yaw)*dx+np.cos(yaw)*dy
        follow=.056 if tree else 1. if key in ('N11','N15') else .76
        pitch=np.arctan(phi)*follow
        roll=-np.arctan(cross/np.sqrt(1+phi**2))*follow
        sizes=scale[:,None]*rng.uniform([.90,.84,.81],[1.08,1.14,1.23],(len(p),3))
        rows=np.column_stack((p*100,(h-sink*scale)*100,np.degrees(roll),np.degrees(pitch),np.degrees(yaw),sizes))
        if not len(rows) or not np.isfinite(rows).all():
            raise ValueError(key)
        rows.astype('<f4').tofile(dest/(key+'.bin'))
        print(key,len(rows),'off-road',sum(dist>16),'wild',sum(np.linalg.norm(p-[3994,-2000],axis=1)<60))

    patch('N01',1950,1400,1800,3,4.9,4.1,(.60,1.24),.25)
    patch('N02',3300,1800,2600,3,3.2,3.5,(.48,1.09),.20)
    patch('N03',540,510,560,2,4.2,3.9,(.63,1.20),.21)
    patch('N11',20200,15600,7600,7,1.38,.37,(.49,1.26),.016)
    patch('N12',6600,0,4300,7,1.48,.46,(.46,1.02),.019)
    patch('N13',16500,16800,8000,6,1.65,.55,(.51,1.17),.028)
    patch('N14',8800,6900,5400,4,2.55,.92,(.44,1.16),.044)
    patch('N15',7200,9700,3500,4,1.46,.42,(.58,1.20),.009)

    # Keep the baked bank contact transforms. Roots and fallen debris survive
    # on bare soil where the green understory is thinned out.
    rng=np.random.default_rng(190534)
    for key in ('N31','N32','N33','N34'):
        rows=np.fromfile(stage/(key+'.bin'),'<f4').reshape(-1,9)
        fern,grass,cover=sample(atlas,rows[:,:2]*.01)
        chance={'N31':.16+.80*grass+.23*fern,'N32':.12+.73*fern+.31*grass,
                'N33':.48+.52*cover,'N34':.55+.44*cover}[key]
        rows=rows[rng.random(len(rows))<chance]
        print(key,len(rows))
        rows.tofile(dest/(key+'.bin'))


def imprint(atlas, replacements=None, filename='T_Habitat_Masks.png'):
    # Blend outward from the plants that passed clearance and grade tests.
    # Bilinear splats keep the mask centred on sub-texel colonies.
    roots=np.zeros((4096,4096),np.float32)
    for key,weight in (('N11',1.),('N12',.65),('N13',.76),('N14',.92)):
        source=(replacements or {}).get(key,dest)
        tr=np.fromfile(source/(key+'.bin'),'<f4').reshape(-1,9)
        uv=(tr[:,:2]*.01-origin)/step
        i,j=uv.astype(int).T
        u,v=uv.T-[i,j]
        w=tr[:,6]*weight
        if replacements and key in replacements:
            w=np.sqrt(tr[:,6]*tr[:,7])*weight
        for x,y,m in ((0,0,(1-u)*(1-v)),(0,1,(1-u)*v),(1,0,u*(1-v)),(1,1,u*v)):
            np.add.at(roots,(j+y,i+x),m*w)
    cover=3.5*gaussian_filter(roots,1.05)+2.8*gaussian_filter(roots,2.75)
    # Avoid fully transparent pixels. Image import can fill their RGB channels.
    alpha=np.rint(255.-254.*np.exp(-cover)).astype('u1')
    image=Image.fromarray(atlas[:,:,:3])
    image.putalpha(Image.fromarray(alpha))
    image.save(tex/filename,compress_level=3)


if __name__=='__main__':
    fields=habitat()
    scatter(fields)
    imprint(fields)
