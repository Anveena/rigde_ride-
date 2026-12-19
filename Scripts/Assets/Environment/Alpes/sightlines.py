"""Additional offline perspective views for relative obstacle readability."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import review as r
from mathutils import Vector
from math import radians
import json

r.shots, r.hashes={},{}
r.reset()
for j in range(4):
    ob, r.hashes[str(j)] = r.load('B01','Race',j)
    ob.location.x=(j-1.5)*5.2
r.dest=r.WORK/'B01'/'V01'/'Review'/'Race'
r.shoot('Levels',(0,-1,.12),wide=3200,height=1600)


def update():
    manifest=r.dest/'render.json'
    old=json.loads(manifest.read_text())
    old.update(r.shots)
    manifest.write_text(json.dumps(old,indent=2))


update()
for key,variant in [('C01','Shelf'),('A02','Loam'),('B01','Race'),('D01','Ribbon')]:
    r.dest=r.WORK/key/'V01'/'Review'/variant
    r.shots, r.hashes={},{}
    r.reset()
    if key=='D01':
        r.bpy.ops.wm.open_mainfile(filepath=str(r.WORK/key/'V01'/'Source'/'T01.blend'))
        r.scene=r.bpy.context.scene
        r.camera=r.scene.camera
        r.hashes=json.loads((r.dest/'render.json').read_text())['Assembly']['inputs']
        for ob in r.scene.objects:
            if ob.type=='MESH':
                ob.location.x-=4
                ob.location.z+=.9
    else:
        obj,r.hashes[key]=r.load(key,variant)
    if key=='C01':
        obj.location=(-2.35,0,.19)
        fin,r.hashes['C02']=r.load('C02','Pinnacle')
        fin.location.x=1.5
    if key=='A02':
        log,r.hashes['A01']=r.load('A01','Bark')
        obj.location.x=-2
        log.location=obj.location+next(c for c in obj.children if c.name=='LogGround').location
        log.rotation_euler.z=radians(-.019)
    cam=r.camera
    cam.data.type='PERSP'
    cam.data.angle=radians(84)
    r.scene.render.resolution_x=1440
    r.scene.render.resolution_y=1080
    for d in (5,20,50):
        name=f'View{d}m'
        cam.location=(0,-d,1.55)
        cam.rotation_euler=(Vector((0,0,1.25))-cam.location).to_track_quat('-Z','Y').to_euler()
        r.scene.render.filepath=str(r.dest/(name+'.png'))
        r.bpy.ops.render.render(write_still=True)
        r.shots[name]=dict(camera_m=list(cam.location),horizontal_fov=84,resolution=[1440,1080],inputs=r.hashes)
    update()
