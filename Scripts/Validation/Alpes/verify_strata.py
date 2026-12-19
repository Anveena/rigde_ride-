"""Validate the Alpes visual-only surface pass, including runtime identity."""
import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

root = Path(__file__).resolve().parents[3]
import runpy
surface_path = runpy.run_path(str(root/'Scripts/Import/environment_paths.py'))['surface_path']


def terrain_asset(name):
    path = surface_path('/Game/RidgeRide/Maps/Alpes/Field/Traverse/'+name)
    return root/'Content'/(path[6:]+'.uasset')


textures = root/'Assets/Maps/Alpes/Traverse/Textures'
variant = 'Cutbank'
screens = root/'Saved/Reports/Tests/Alpes'/variant


def require(ok, message):
    if not ok:
        raise ValueError(message)


def surface(label, kinds=('BaseColor', 'Normal'), sizes=((1024,1024), (2048,2048))):
    maps = []
    for kind in kinds:
        path = textures / f'T_{label}_{kind}.png'
        with Image.open(path) as im:
            require(im.size in sizes, path)
            px = np.array(im.convert('RGB'), dtype=np.float32)
        maps.append(px.shape)
        # The border should vary by about as much as consecutive interior
        # samples. A copied row at the seam is not necessary for tiling.
        ratios = []
        for view in (px, px.transpose(1,0,2)):
            seam = np.abs(view[0] - view[-1]).mean()
            step = np.abs(view[1::8] - view[::8]).mean()
            ratios.append(float(seam / max(step, .01)))
        print(path.name, px.shape[:2], 'seam / typical step', np.round(ratios, 2))
        require(max(ratios) < 1.65, f'{label} {kind} discontinuous seam')
        if kind == 'Normal':
            mag = np.linalg.norm(px/127.5-1., axis=-1)
            require(np.abs(mag-1.).mean()<.015 and px[:,:,2].mean()>155, path)
    require(maps[0] == maps[1], label)


def verify_grove():
    for label, dims in [('Spur', (4096,4096)), ('Grounding', (8192,4096))]:
        with Image.open(textures/f'T_{label}_Masks.png') as im:
            require(im.size == dims and im.mode == 'RGB', label)
            require(all(hi > lo for lo,hi in im.getextrema()), f'Empty {label} channel')
            if label == 'Grounding':
                trail = root/'Saved/Maps/Alpes/Rush/Alpes.trails'
                tiles, count = map(int, np.fromfile(trail, '<u4', count=2, offset=8))
                records = np.fromfile(trail, '<i4', count=count*6,
                                      offset=24+tiles*(4+289*23)).reshape(-1,6)
                records = records[~np.isin(records[:,0], [1,11])]
                centres = (records[:,1:3]+records[:,3:5])*.005
                uv = np.floor((centres+[3584,3328])/[1.125,1.]).astype(int)
                require(len(uv) and (uv>=0).all() and (uv<dims).all(), 'Footprints outside map')
                for point in uv:
                    contact, _, apron = im.getpixel(tuple(point))
                    require(contact and apron, f'Missing footprint at {point}')
                print('Verified contact and disturbed soil at feature centres', len(uv))


def verify_daylight():
    field = root/'Content/RidgeRide/Environment/Field'
    # Each level contains its own lighting. Historical snapshots may be archived.
    require((root/'Content/RidgeRide/Maps/Alpes'/f'L_Alpes_{variant}.umap').is_file(), f'Missing lighting level for {variant}')
    work = root/'Assets/Environment/Work'
    surface('Weather', ('Masks','Normal'), ((2048,2048),))
    files = []
    for key in 'H01 H02 H06 J04 J05 J06 J10 J11'.split():
        for channel in ('BaseColor','Normal','ORM'):
            files.append(work/key/'V02/Textures'/f'T_{key}_Weathered_{channel}.png')
    for key in 'A01 A02 C01 C02 D01 D02 G01 G02 G06 J09 K04'.split():
        group_maps = list((work/key/'V02/Textures').glob(f'T_{key}_*_Weather.png'))
        require(len(group_maps) == (2 if key in ('A01','A02') else 1), key)
        files.extend(group_maps)
    charts = {}
    for path in files + [textures/f'T_Weather_{kind}.png' for kind in ('Masks','Normal')]:
        group = 'Traverse' if path.parent == textures else path.parents[2].name
        asset = terrain_asset(path.stem) if group=='Traverse' else field/group/(path.stem+'.uasset')
        require(asset.is_file() and asset.stat().st_size > 0, asset)
        with Image.open(path) as im:
            if group == 'Traverse':
                require(im.size == (2048,2048) and im.mode == 'RGB', path)
                require(all(hi > lo for lo,hi in im.getextrema()), path)
            else:
                require(im.mode == ('RGBA' if path.stem.endswith('_Weather') else 'RGB'), path)
                if im.mode == 'RGBA':
                    lo,hi = im.getextrema()[3]
                    require(hi > lo, f'Flat roughness {path}')
                else:
                    require(im.size == charts.setdefault(group, im.size), f'Mismatched atlas {path}')
                    if path.stem.endswith('_Normal'):
                        mag = np.linalg.norm(np.array(im, dtype='f')/127.5-1., axis=2)
                        require(np.abs(mag-1.).mean()<.015, path)
            im.load()
    print('Daylight level and 39 source and imported texture pairs checked')


def placement_path(key):
    # The current bake still shares the canopy and the four large rock groups.
    if key in ('N01','N02','N03'):
        source='Habitat'
    elif key in ('N23','N24','N25'):
        source='Outcrop'
    else:
        source='Cutbank'
    folder = root/'Saved/Temp/AlpesCutbank' if source == 'Cutbank' else root/'Saved/Maps/Alpes/Placement'/source
    return folder/(key+'.bin')


def verify_habitat(package):
    name='T_Glade_Masks'
    with Image.open(textures/(name+'.png')) as image:
        require(image.size==(4096,4096) and image.mode=='RGBA',variant+' atlas format')
        ranges=image.getextrema()
        require(all(hi>lo for lo,hi in ranges),'Empty '+variant+' channel')
    asset=terrain_asset(name)
    require(asset.is_file() and asset.stat().st_size>0,asset)
    print(variant,'brush, meadow, canopy and ground cover ranges',ranges)
    sys.path.insert(0,str(root/'Scripts/Maps/Alpes'))
    import habitat
    import road_banks as banks
    from cutbank import surface as sample
    from scipy.spatial import cKDTree
    guide=cKDTree(banks.main)
    with Image.open(textures/'T_Shoulder_Masks.png') as image:
        shoulder=np.array(image)
    for key in ('N01','N02','N03','N11','N12','N13','N14','N15'):
        tr=np.fromfile(placement_path(key),'<f4').reshape(-1,9)
        p=tr[:,:2].astype(float)*.01
        tree=key.startswith('N0')
        main=banks.centre_tree.query(p)[0]
        fork=banks.shortcut.query(p,distance_upper_bound=5)[0]
        feature=banks.features.query(p,distance_upper_bound=5)[0]
        require(main.min()>(6.6 if tree else 1.61),key+' tread clearance')
        require(fork.min()>(3.5 if tree else 1.17),key+' shortcut clearance')
        require(feature.min()>(3.6 if tree else .72),key+' feature clearance')
        if tree:
            require(guide.query(p)[0].min()>6.6,key+' guide clearance')
        valid,h,*_=banks.ground(p)
        h[~valid]=habitat.height(p[~valid])
        near=valid&(main<3.7)
        if near.any():
            h[near]=sample(p[near],shoulder)[0]
        buried=h-tr[:,2]*.01
        if key=='N11':
            require(buried.min()>-.01 and buried.max()<=.08,key+' ground contact')
            print('N11 maximum burial (cm)',round(100*buried.max(),3))
        else:
            require(buried.min()>-.01 and buried.max()<(.41 if tree else .08),key+' ground contact')
        print(key,'centres outside 16 m',int((main>16).sum()),'of',len(p),
              'closest tread, fork, feature (m)',*(round(a.min(),2) for a in (main,fork,feature)))
    if package:
        # Inspect the actual package. The shared Saved/Cooked tree may already
        # have been replaced by a parallel build for another level.
        toc=(package/'RidgeRide/Content/Paks/RidgeRide-Windows.utoc').read_bytes()
        entries=[asset.name,'M_Traverse.uasset',f'L_Alpes_{variant}.umap']
        entries.append('T_Shoulder_Masks.uasset')
        for entry in entries:
            require(entry.encode('ascii')+b'\0' in toc,'Missing cooked entry '+entry)
        print(variant,'atlas, terrain material and level present in cooked IoStore index')


def verify_outcrop():
    from verify_forest import read
    surface('Fissure', ('Masks','Normal'), ((2048,2048),))
    field = root/'Content/RidgeRide/Environment/Field'
    require((root/'Content/RidgeRide/Maps/Alpes'/f'L_Alpes_{variant}.umap').is_file(), 'Missing terrain level')
    loaded = (screens/'reopen.log').read_text(encoding='utf-8',errors='replace')
    total = 0
    keys = 'N01 N02 N03 N11 N12 N13 N14 N15 N21 N22 N23 N24 N25'.split()
    keys.extend(('N31','N32','N33','N34'))
    for key in keys:
        src = root/'Assets/Environment/Work'/key/'V01'
        near,far = sorted((src/'Export').glob('*.glb'))
        stone = key.startswith('N2')
        image,n,low,high = read(near,stone)
        other,m,_,_ = read(far,stone)
        require(image==other and m<n and low[1]<high[1],key)
        names = ['SM_'+key,'M_'+key,f'T_{key}_BaseColor']
        if stone:
            names.extend([f'T_{key}_Normal',f'T_{key}_ORM'])
        for name in names:
            require((field/key/(name+'.uasset')).is_file(),name)
        data = np.fromfile(placement_path(key),'<f4').reshape(-1,9)
        require(len(data)>0 and np.isfinite(data).all() and (data[:,6:]>0).all(), key)
        require(re.search(rf'Alpes habitat verified {key} {len(data)}\b',loaded), 'Missing instances '+key)
        print(key, n, m, 'triangles, instances reloaded',len(data))
        total += len(data)
    print(variant,'total instances',total)


def verify_banks():
    sys.path.insert(0,str(root/'Scripts/Maps/Alpes'))
    import road_banks as banks
    from cutbank import surface as sample
    bank_set=variant
    stage=root/'Saved/Temp'/('Alpes'+bank_set)
    segments=json.loads((stage/'banks.json').read_text(encoding='utf8'))
    log=(screens/'reopen.log').read_text(encoding='utf-8',errors='replace')
    require(len(segments)==15 and 'Alpes banks verified 15' in log, 'Missing bank actor')
    cooked=root/'Content/RidgeRide/Maps/Alpes/Field/Traverse'/bank_set
    names={seg['name'] for seg in segments}
    require(len(names)==15 and all(re.fullmatch(r'SM_Bank\d{2}',n) for n in names),'Cutbank segment names')
    require(any(cooked.glob('M_Bank*.uasset')), 'Missing Cutbank material')
    for seg in segments:
        require((cooked/(seg['name']+'.uasset')).is_file(),seg['name'])
    print('Bank sections and source triangles',len(segments),sum(s['triangles'] for s in segments))
    surface('Humus',('BaseColor','Normal','Masks'),((2048,2048),))
    with Image.open(textures/'T_Shoulder_Masks.png') as image:
        require(image.size==(4096,4096) and image.mode=='L', 'Shoulder atlas')
        mask=np.array(image)
    require(not mask[[0,-1]].any() and not mask[:,[0,-1]].any(), 'Shoulder border')
    # Cross-sections sample the authored profile before rasterization.
    for zone,start,end in [('Meadow',5700,6800),('Forest',7300,10130)]:
        k=np.flatnonzero((banks.station>start)&(banks.station<end))[::3]
        span=np.linspace(-2.5,2.5,101)
        p=(banks.centre[k,None]+banks.normal(banks.direction[k])[:,None]*span[None,:,None]).reshape(-1,2)
        h,ok,s,d,active,*_=sample(p,mask)
        delta=((h-banks.ground(p)[1])*100).reshape(len(k),-1)
        clear=delta[active.reshape(delta.shape)[:,50]>.95]
        require(ok.all() and len(clear)>0 and np.isfinite(delta).all(),zone)
        ranges=np.ptp(clear,axis=1)
        relief=np.median(ranges)
        print(zone,'active relief cm p10 / p50 / p90',np.percentile(ranges,[10,50,90]).round(2))
        original=banks.surface(p,mask)[0]
        change=(h-original).reshape(len(k),-1)
        require(np.abs(change[:,np.abs(span)<=.4]).max()<.001,zone+' changed central tread')
        require(delta.min()>=-4.71 and delta.max()<=45.51,zone+' unexpected offset')
        left=clear[:,:50].max(1)
        right=clear[:,51:].max(1)
        old=((original-banks.ground(p)[1])*100).reshape(len(k),-1)[active.reshape(len(k),-1)[:,50]>.95]
        print(zone,'Glade relief cm',round(np.median(np.ptp(old,axis=1)),2),
              'median difference between side peaks cm',round(np.median(abs(left-right)),2),
              'sections with both peaks over 20 cm',np.count_nonzero((left>20)&(right>20)))
        print(zone,len(clear),'active sections, median relief cm',round(relief,2),
              'min / max cm',round(delta.min(),2),round(delta.max(),2))
    for key in ('N31','N32','N33','N34'):
        tr=np.fromfile(placement_path(key),'<f4').reshape(-1,9)
        h,ok,s,d,active,*_=sample(tr[:,:2].astype(float)*.01,mask)
        require(ok.all() and d.min()>.08 and (active>.40).all(),key+' intrusion')
        error=np.abs(h*100-tr[:,2])
        print(key,'contact checked',len(tr),'max offset cm',round(error.max(),3))
        require(error.max()<1.,key+' contact')


def verify(package):
    verify_habitat(package)
    verify_banks()
    verify_outcrop()
    verify_daylight()
    for name in ('Sward','Duff'):
        surface(name)
    with Image.open(textures/'T_Valley_BaseColor.png') as im:
        require(im.size == (4096,4096) and im.mode=='RGB','Valley coverage')
        im.verify()
    from verify_forest import verify_meshes
    verify_meshes()
    verify_grove()
    for label in ('Firn', 'Shale', 'Loam'):
        surface(label)
    with Image.open(textures/'T_RidgeBasin_BaseColor.png') as basin:
        require(basin.size == (4096,4096), 'Basin size')
    with Image.open(textures/'T_RidgeShape_Masks.png') as shape:
        require(shape.size == (1009,757), 'DEM grid')
        relief = np.array(shape)[:,:,0].astype(float)
    # Check displacement throughout the whole approach, not just at the start.
    line = np.fromfile(root/'Saved/Maps/Alpes/Rush/Alpes.bin', '<i4', count=4166,
                       offset=16+8*(757*1009+513*769)).reshape(-1,2)
    x,y = np.rint(([705600,529200]-line)/1400.).astype(int).T
    for i in range(-2,3):
        for j in range(-2,3):
            require((relief[y+j,x+i] == 128).all(), 'Unexpected displacement on route')
    print('Maximum absolute offset at full distance, m', round(np.abs(relief-128).max()*15.8/255, 2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument('--assets-only', action='store_true')
    target.add_argument('--package', type=Path, help='Unified package to inspect alongside the source assets')
    verify(parser.parse_args().package)
