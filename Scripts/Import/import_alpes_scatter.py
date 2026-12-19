"""Attach habitat groups to a map as serialized non-colliding HISM components."""
from pathlib import Path
import struct
import runpy
import unreal as ue

root=Path(ue.Paths.project_dir()).resolve()
src=root/'Saved/Maps/Alpes/Placement/Outcrop'
keys='N01 N02 N03 N11 N12 N13 N14 N15 N21 N22 N23 N24 N25'.split()
radius=[215,175,205,47,71,62,74,48,46,94,210,180,102]
cutbank=ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'CutbankImport')
glade=cutbank or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'GladeImport')
habitat=glade or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'HabitatImport')
banks=habitat or ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'BanksImport')
if banks:
    keys+=['N31','N32','N33','N34']
    radius+=[35,40,57,44]


def records_path(key):
    if cutbank and key in ('N11','N12','N13','N14','N15','N21','N22','N31','N32','N33','N34'):
        return root/'Saved/Temp/AlpesCutbank'/(key+'.bin')
    if glade and key in ('N11','N14'):
        return src.parent/'Glade'/(key+'.bin')
    # Retain the Banks gravel and Outcrop talus while replacing vegetation.
    if habitat and key in ('N01','N02','N03','N11','N12','N13','N14','N15','N31','N32','N33','N34'):
        return src.parent/'Habitat'/(key+'.bin')
    if banks and key in ('N11','N12','N13','N14','N15','N21','N31','N32','N33','N34'):
        return root/'Saved/Temp/AlpesBanks'/(key+'.bin')
    return src/(key+'.bin')


component_class=ue.HierarchicalInstancedStaticMeshComponent
prefix='Alpes habitat '
glade_overrides=('N11','N13','N14') if glade else ()


def verify(actors):
    groups={a.get_actor_label():a for a in actors.get_all_level_actors()}
    for key in keys:
        component=groups[prefix+key].get_component_by_class(component_class)
        n=component.get_instance_count()
        mesh=component.get_editor_property('static_mesh')
        if not n or n*36!=records_path(key).stat().st_size or mesh.get_name()!='SM_'+key:
            raise RuntimeError(key+' placement mismatch')
        if component.get_collision_enabled()!=ue.CollisionEnabled.NO_COLLISION:
            raise RuntimeError(key+' collision')
        if mesh.get_num_lods()!=2 or mesh.get_material(0).get_name()!='M_'+key:
            raise RuntimeError(key+' mesh slots')
        if key in glade_overrides and component.get_material(0).get_name()!='M_Glade_'+key:
            raise RuntimeError(key+' missing Glade material')
        ue.log(f'Alpes habitat verified {key} {n}')


def populate(actors):
    if glade:
        variants=runpy.run_path(str(Path(__file__).with_name('import_alpes_variants.py')))
    system=ue.get_engine_subsystem(ue.SubobjectDataSubsystem)
    lib=ue.SubobjectDataBlueprintFunctionLibrary
    for actor in actors.get_all_level_actors():
        if actor.get_actor_label() in {prefix+k for k in keys}:
            if not actors.destroy_actor(actor):
                raise RuntimeError(actor.get_actor_label())
    for key,cut in zip(keys,radius):
        mesh=ue.EditorAssetLibrary.load_asset('/Game/RidgeRide/Environment/Field/'+key+'/SM_'+key)
        if not mesh:
            raise RuntimeError(key)
        actor=actors.spawn_actor_from_class(ue.Actor,ue.Vector())
        actor.set_actor_label(prefix+key)
        actor.modify()
        parent=system.k2_gather_subobject_data_for_instance(actor)[0]
        handle,err=system.add_new_subobject(ue.AddNewSubobjectParams(parent_handle=parent,new_class=component_class))
        comp=lib.get_object(lib.get_data(handle))
        if not comp:
            raise RuntimeError(str(err))
        comp.modify()
        comp.set_static_mesh(mesh)
        if key in glade_overrides:
            folder=variants['field']+'/'+key
            tex=ue.EditorAssetLibrary.load_asset(folder+'/T_'+key+'_BaseColor')
            comp.set_material(0,variants['material'](key,folder,tex,glade=True))
        comp.set_collision_enabled(ue.CollisionEnabled.NO_COLLISION)
        comp.set_cast_shadow(key not in ('N11','N15','N21','N31','N32','N34'))
        comp.set_cull_distances(int(cut*74),cut*100)
        raw=records_path(key).read_bytes()
        records=struct.iter_unpack('<9f',raw)
        transforms=[ue.Transform(location=[x,y,z],rotation=ue.Rotator(roll=r,pitch=p,yaw=a),scale=[i,j,k])
                    for x,y,z,r,p,a,i,j,k in records]
        comp.add_instances(transforms,False,True,False)
        ue.log(f'Alpes habitat built {key} {len(transforms)}')
    verify(actors)


if __name__=='__main__':
    level='/Game/RidgeRide/Maps/Alpes/L_Alpes_'+('Cutbank' if cutbank else 'Glade' if glade else 'Habitat' if habitat else 'Banks' if banks else 'Outcrop')
    if not ue.get_editor_subsystem(ue.LevelEditorSubsystem).load_level(level):
        raise RuntimeError('Failed to load '+level)
    verify(ue.get_editor_subsystem(ue.EditorActorSubsystem))
    if banks:
        runpy.run_path(str(Path(__file__).with_name('import_alpes_banks.py')))['verify'](ue.get_editor_subsystem(ue.EditorActorSubsystem))
