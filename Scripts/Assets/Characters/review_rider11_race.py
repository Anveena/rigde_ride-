"""Roundtrip the actual GLB, sample all baked frames, photograph head and Bike01 fit."""
import argparse
import hashlib
import json
from math import tau, degrees
from pathlib import Path
import sys

import bpy
from mathutils import Vector as V, Quaternion

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"Scripts/Validation"))
from render_model_review import add_light

parser = argparse.ArgumentParser()
parser.add_argument("--asset",type=Path,required=True)
parser.add_argument("--out",type=Path,required=True)
parser.add_argument("--bike",type=Path,default=ROOT/"Assets/Vehicles/Bikes/Bike01/Export/Bike01.glb")
parser.add_argument("--draft",action="store_true")
options = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
out = options.out.resolve()
out.mkdir(parents=True,exist_ok=True)
bike = options.bike.resolve()
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 30
bpy.ops.import_scene.gltf(filepath=str(options.asset.resolve()))
rig = next(o for o in scene.objects if o.type=="ARMATURE")
bones = rig.pose.bones
scene.world = bpy.data.worlds.new("Studio")
scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (.24,.255,.28,1)
scene.view_settings.exposure = -1.65
scene.render.engine = "BLENDER_EEVEE"
scene.eevee.taa_render_samples = 5 if options.draft else 24
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
lens = bpy.data.cameras.new("Detail")
lens.type = "ORTHO"
cam = bpy.data.objects.new("Camera",lens)
scene.collection.objects.link(cam)
scene.camera = cam
for name,direction,power in [("Key",(.85,-1,1),145),("Fill",(-1,-1,.42),84),
                              ("Rim",(-.5,1,1),180),("Bounce",(0,-1,-1),46)]:
    add_light(scene,name,V((0,0,1.22)),V(direction),1.95,power)

record = {"blender":bpy.app.version_string,"sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest()
          for p in (options.asset,bike)},"views":{},"samples":[]}


def play(name,frame):
    rig.animation_data.action = bpy.data.actions[name]
    scene.frame_set(frame)


def shot(name,target,direction,width,wide=True):
    cam.location = V(target)+V(direction).normalized()*4
    cam.rotation_euler = (V(target)-cam.location).to_track_quat("-Z","Y").to_euler()
    lens.ortho_scale = width
    w,h = (3840,2160) if wide else (1800,2400)
    scene.render.resolution_x,scene.render.resolution_y = (w//3,h//3) if options.draft else (w,h)
    scene.render.filepath = str(out/(name+".png"))
    record["views"][name] = dict(target_m=target,direction=direction,scale_m=width,distance_m=4,
                                 action=rig.animation_data.action.name,frame=scene.frame_current)
    bpy.ops.render.render(write_still=True)


def joint(name):
    return (rig.matrix_world @ bones[name].head)*100


play("RaceIdle",1)
record["bind_cm"] = {b.name:list(joint(b.name)) for b in bones}
meshes = [o for o in scene.objects if o.type=="MESH" and o.parent==rig]
record["triangles"] = sum(len(o.data.loop_triangles) for o in meshes)
graph = bpy.context.evaluated_depsgraph_get()
zs = [(o.matrix_world@v.co).z*100 for o in meshes for v in o.evaluated_get(graph).data.vertices]
record["vertical_cm"] = [min(zs),max(zs)]
play("RaceIdle",1)
shot("back",(0,0,.9),(-.25,1,.1),2.04,False)
shot("portrait",(0,-.02,1.621),(0,-1,0),.629)
shot("standing",(0,0,.9),(.33,-1,.07),2.04,False)
for key,d in [("left",(1,0,0)),("right",(-1,0,0)),("front-left",(1,-1,0)),("front-right",(-1,-1,0))]:
    if not options.draft or key=="front-left":
        shot("head-"+key,(0,0,1.621),d,.629)
play("RaceLook",31)
shot("glance",(0,0,1.48),(.3,-1,.08),1.18)

bpy.ops.import_scene.gltf(filepath=str(bike))
nodes = bpy.data.objects


def crank(frame):
    play("RacePedal",frame)
    for name,sign in (("CrankPivot",1),("Pedal_L",-1),("Pedal_R",-1)):
        obj = nodes[name]
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = Quaternion((1,0,0),sign*tau*(frame-1)/30)
    bpy.context.view_layer.update()


def contact(tag,target):
    # Query real stud geometry against the evaluated skin, not the skeleton.
    sole = nodes["Rider11_Onyx"].evaluated_get(bpy.context.evaluated_depsgraph_get())
    inv = sole.matrix_world.inverted()
    steel = nodes["Pedal"+tag+" - Steel"]
    pins = [steel.matrix_world @ v.co for v in steel.data.vertices]
    pins = [p for p in pins if abs(p.z-target.z)<.0001]
    gaps = []
    for pin in pins:
        origin = inv @ (pin-V((0,0,.04)))
        hit,point,_,_ = sole.ray_cast(origin,inv.to_3x3() @ V((0,0,1)))
        if hit:
            gaps.append(((sole.matrix_world @ point).z-pin.z)*100)
    if not gaps or len(gaps)!=len(pins):
        raise RuntimeError(f"Missing shoe over Bike01 pins {tag}")
    return dict(vertices=len(pins),hits=len(gaps),gap_cm=[min(gaps),max(gaps)])


for name in ("RaceIdle","RaceLook","RacePedal"):
    action = bpy.data.actions[name]
    first,last = map(round,action.frame_range)
    for frame in range(first,last+1):
        if name=="RacePedal":
            crank(frame)
        else:
            play(name,frame)
        p = dict(action=action.name,frame=frame)
        for s,t in ((1,"_L"),(-1,"_R")):
            if action.name=="RacePedal":
                grip = nodes["Grip"+t]
                palm = grip.matrix_world.translation*100
                target = nodes["PedalContact"+t].matrix_world.translation
                sole = target*100
                p["pins"+t] = contact(t,target)
                axis = (rig.matrix_world.to_3x3() @ bones["Palm"+t].vector).normalized()
                p["bar_axis_deg"+t] = degrees(axis.angle(-V(grip["axis_blender"])))
                p["palm_cm"+t] = (joint("Palm"+t)-palm).length
            else:
                sole = V((s*14,-9,0))
            normal = (rig.matrix_world.to_3x3() @ bones["Sole"+t].vector).normalized()
            p["sole_deg"+t] = degrees(normal.angle(V((0,0,-1))))
            p["sole_cm"+t] = (joint("Sole"+t)-sole).length
            for group,names in [("arm",("UpperArm","LowerArm","Hand")),("leg",("Thigh","Calf","Foot"))]:
                a,b,c = [joint(n+t) for n in names]
                p[group+t] = [(a-b).length,(b-c).length,(a-c).length]
        record["samples"].append(p)
if not options.draft:
    for frame in (8,23):
        crank(frame)
        shot(f"pedal-motion-{frame}",(0,0,.96),(-1,-.25,0),3.76)
crank(1)
shot("fit",(0,0,.96),(-1,0,0),3.76)
shot("fit-angle",(0,0,.97),(-1,-.86,.2),3.75)
shot("bars",(0,-.22,1.17),(.7,-1,.4),1.43)
shot("pedal",(-.175,.036,.415),(-1,.25,.2),.78)
(out/"metrics.json").write_text(json.dumps(record,indent=2))
