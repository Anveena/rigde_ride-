"""Blender background task. Pass asset IDs after --. Renders the delivered files."""
import bpy
import json
from pathlib import Path
import sys
from math import radians
from mathutils import Vector
from hashlib import sha256

WORK = Path('Assets/Environment/Work').resolve()
args = sys.argv[sys.argv.index('--')+1:]
draft = 'draft' in args
def reset():
    global scene, camera
    bpy.ops.wm.read_homefile(use_empty=True, use_factory_startup=True, use_splash=False)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    prefs_now = bpy.context.preferences.addons['cycles'].preferences
    prefs_now.compute_device_type = 'OPTIX'
    prefs_now.refresh_devices()
    for device in prefs_now.devices:
        device.use = device.type == 'OPTIX'
    if any(d.use for d in prefs_now.devices):
        import _cycles
        _cycles.set_device_override('OPTIX')
        scene.cycles.device = 'GPU'
    scene.cycles.samples = 4 if draft else 7
    scene.render.use_persistent_data = True
    scene.cycles.max_bounces = 3
    scene.cycles.transparent_max_bounces = 24
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = 'OPTIX'
    scene.cycles.use_adaptive_sampling = True
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.compression = 45
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.world = bpy.data.worlds.new('Overcast sky')
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get('Background')
    bg.inputs[0].default_value = (.64,.69,.75,1)
    bg.inputs[1].default_value = .9
    bpy.ops.object.camera_add()
    camera = scene.camera = bpy.context.object
    camera.data.type = 'ORTHO'
    bpy.ops.object.light_add(type='SUN')
    sun = bpy.context.object
    sun.rotation_euler = (radians(26), radians(38), radians(-36))
    sun.data.energy = 2.3
    sun.data.angle = .15


def load(key, variant, lod=0):
    file = WORK/key/'V01'/'Export'/f'SM_{key}_{variant}_LOD{lod}.glb'
    previous = set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(file))
    root = next(o for o in scene.objects if o not in previous and o.type=="MESH")
    assert all(abs(x-1)<1e-5 for x in root.scale)
    return root, sha256(file.read_bytes()).hexdigest()


def shoot(name, direction, size=None, center=None, wide=3840, height=2160, transparent=False):
    scene.render.film_transparent = transparent
    scene.render.image_settings.color_mode = 'RGBA' if transparent else 'RGB'
    if draft:
        wide, height = wide//3, height//3
    scene.render.resolution_x, scene.render.resolution_y = wide, height
    bpy.context.view_layer.update()
    pts = [o.matrix_world@v.co for o in scene.objects if o.type=='MESH' for v in o.data.vertices]
    vec = Vector(direction).normalized()
    quat = (-vec).to_track_quat('-Z','Y')
    screen = [quat.inverted()@p for p in pts]
    lo = Vector(map(min, zip(*screen)))
    hi = Vector(map(max, zip(*screen)))
    target = Vector(center) if center else quat@((lo+hi)*.5)
    camera.rotation_euler = quat.to_euler()
    camera.location = target+vec*35
    camera.data.ortho_scale = size or max((hi-lo).x,(hi-lo).y*wide/height)*1.17
    scene.render.filepath = str(dest/(name+'.png'))
    bpy.ops.render.render(write_still=True)
    shots[name] = dict(camera_m=list(camera.location), center_m=list(target), width_m=camera.data.ortho_scale,
                       resolution=[wide,height], inputs=hashes.copy())


def save_source(root, name):
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(root/'Source'/(name+'.blend')), compress=True)


def stills(key, variant):
    global dest, shots, hashes
    root = WORK/key/'V01'
    dest = Path('Saved/Work/Assets/Alpes').resolve()/key/variant if draft else root/'Review'/variant
    dest.mkdir(parents=True, exist_ok=True)
    shots, hashes = {}, {}
    reset()
    obj, hashes[key] = load(key,variant)
    if not draft:
        (root/'Source').mkdir(exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0

    if key=='E01':
        directions = [(0,-1,.65), (.65,-1,.16), (1,0,1), (0,0,1)]
    elif key=='D01':
        directions = [(0,-1,.02),(.6,-1,.33),(0,1,.2),(-1,-1,-.12)]
    else:
        directions = [(0,-1,.13),(.65,-1,.44),(-1,.3,.13),(0,0,1)]
    for name,d in zip(['Side','Quarter','Rear','Crown'],directions):
        shoot(name,d)
        if name=='Quarter' and not draft:
            save_source(root,variant)
        if draft and name=='Quarter':
            break
    if key=='B01' and not draft:
        scene.view_settings.view_transform = 'Standard'
        scene.cycles.samples = 24
        shoot('Silhouette',(0,-1,0),14,(0,0,6),1024,2048,True)
        scene.view_settings.view_transform = 'AgX'
    details = {'A01': ((1,-.56,.39),1.53,(4.86,0,.43)),
               'A02': ((-1,-.36,.2),2.65,(-.4,0,1.4)),
               'B01': ((.42,-1,.2),5,(0,0,2.23)),
               'C01': ((.5,-1,.38),1,(.84,0,.43)),
               'C02': ((-.35,-1,.15),1.8,(0,0,2.51)),
               'D01': ((0,-1,.02),.41,(.50,0,.68)),
               'D02': ((.3,-1,.1),.61,(0,0,.7)),
               'E01': ((.2,-1,.38),.85,(0,0,0))}
    shoot('Detail', *details[key], 1920,1080)
    if key=='A02':
        log, hashes['A01'] = load('A01','Bark')
        log.location = next(c for c in obj.children if c.name=='LogGround').location
        log.rotation_euler.z = radians(-.019)
        shoot('Approach',(.33,-1,.25))
        if not draft:
            save_source(root,'L272')
        shoot('AroundTip',(1,-.32,.22))
        shoot('Joint',(.67,-1,.07),2.4,(.72,0,.52),1920,1080)
    if key=='D01':
        data = json.loads((root/'anchors.json').read_text())[variant]['T01']
        template = obj.data.copy()
        original = [(c, c.location.copy()) for c in obj.children]
        for j,seg in enumerate(data):
            pole = obj if not j else obj.copy()
            if j:
                pole.data=template.copy()
                scene.collection.objects.link(pole)
            for child, pos in original:
                marker = child if not j else child.copy()
                if j:
                    scene.collection.objects.link(marker)
                    marker.parent = pole
                marker.location = (pos.x*seg['span']/100, pos.y, pos.z+pos.x*seg['rise']/100)
            for p in pole.data.vertices:
                t = p.co.x
                p.co.z += t*seg['rise']/100
                p.co.x *= seg['span']/100
            pole.location = Vector(seg['start'])*.01
            pole.location.y *= -1
            pole.rotation_euler.z=radians(-seg['yaw'])
        for foot in (data[0]['start'], data[-1]['end']):
            post, hashes['D02'] = load('D02','Flex')
            post.location = Vector(foot)*.01
            post.location.y *= -1
        shoot('Assembly',(0,-1,.15))
        if not draft:
            save_source(root,'T01')
        shoot('Tie',(.3,-1,.1),.86,(.08,0,.68),1920,1080)
    if not draft and key not in ('B01','E01'):
        reset()
        hashes={}
        for j in range(3):
            ob, hashes[str(j)] = load(key,variant,j)
            ob.location.x = (j-1)*dict(A01=5.6,A02=3,B01=5,C01=2,C02=2.4,D01=1.1,D02=.55)[key]
        shoot('Levels',(0,-1,.15),wide=2400,height=1200)
    if key=='E01':
        for i in (-1,0,1):
            for j in (-1,0,1):
                if i or j:
                    tile=obj.copy()
                    scene.collection.objects.link(tile)
                    tile.location=(i*obj.dimensions.x,j*obj.dimensions.y,0)
        shoot('Repeat',(.15,-1,.45),wide=2400,height=1200)
    (dest/'render.json').write_text(json.dumps(shots,indent=2))


if __name__=='__main__':
    for key in args:
        if key=='draft':
            continue
        for variant in json.loads((WORK/key/'V01'/'anchors.json').read_text(encoding='utf8')):
            stills(key,variant)
