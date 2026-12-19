"""Upgrade the seven existing Alpes vegetation meshes without moving their anchors."""
import json
import struct
import runpy
from pathlib import Path

import unreal as ue

surface_path = runpy.run_path(str(Path(ue.Paths.project_dir()).resolve() / "Scripts/Import/environment_paths.py"))["surface_path"]

root = Path(ue.Paths.project_dir()).resolve()
field = '/Game/RidgeRide/Environment/Field'
lib = ue.EditorAssetLibrary
editor = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
manager = ue.InterchangeManager.get_interchange_manager_scripted()
scripts = root/'Scripts/Import'
canopy = runpy.run_path(str(scripts/'import_alpes_canopy.py'))['build_canopy']
verge = runpy.run_path(str(scripts/'import_alpes_verge.py'))['rebuild']
names = ('H03','K01','K02','K03','J01','J02','J03')


def save(asset):
    if not lib.save_loaded_asset(asset, only_if_is_dirty=False):
        raise RuntimeError('Could not save '+asset.get_path_name())


def read_glb(src):
    data = src.read_bytes()
    size, = struct.unpack_from('<I',data,12)
    doc = json.loads(data[20:20+size])
    view = doc['bufferViews'][doc['images'][0]['bufferView']]
    start = 28+size+view.get('byteOffset',0)
    png = data[start:start+view['byteLength']]
    count = sum(doc['accessors'][p['indices']]['count']//3
                for mesh in doc['meshes'] for p in mesh['primitives'])
    if not png.startswith(b'\x89PNG') or len(doc['materials'])!=1:
        raise ValueError(str(src))
    return png,count


def temporary_mesh(src, key, level):
    # Import into a fresh in-memory package. Never save the staging material
    # or imported LOD packages. The packaged mesh keeps its original path.
    pipe = ue.InterchangeGenericAssetsPipeline()
    name = f'SM_{key}Forest{level}'
    pipe.set_editor_property('asset_name',name)
    pipe.set_editor_property('use_source_name_for_asset',True)
    mesh = pipe.get_editor_property('mesh_pipeline')
    mesh.set_editor_property('combine_static_meshes_behavior',ue.InterchangeCombineStaticMeshesBehavior.ALL)
    mesh.set_editor_property('import_skeletal_meshes',False)
    mesh.set_editor_property('collision',False)
    pipe.get_editor_property('material_pipeline').set_editor_property('import_materials',False)
    args = ue.ImportAssetParameters()
    args.set_editor_property('is_automated',True)
    args.set_editor_property('destination_name',name)
    args.set_editor_property('override_pipelines',[ue.SoftObjectPath(pipe.get_path_name())])
    dest = '/Game/Developers/AlpesForest/'+name
    if not manager.import_asset(dest,manager.create_source_data(str(src)),args):
        raise RuntimeError(str(src))
    item = lib.load_asset(dest+'/'+name)
    if not isinstance(item,ue.StaticMesh) or item.get_num_sections(0)!=1:
        raise RuntimeError(name)
    return item


def atlas(key, png, label='Foliage'):
    # Preserve the asset name on import and link back to the stable production texture.
    catalog = json.loads((root/'Assets/Environment/Catalog/Assets.json').read_text(encoding='utf8'))
    item = catalog[key]
    master = root/'Assets/Environment'/item['source']/item['atlas']
    if master.read_bytes()!=png:
        raise ValueError(f'Atlas differs from {master}. Synchronize the embedded and exported texture first.')
    source = root/'Saved/Temp/AlpesForest'/f'T_{key}_{label}.png'
    source.parent.mkdir(parents=True,exist_ok=True)
    source.write_bytes(png)
    job = ue.AssetImportTask()
    job.set_editor_property('replace_existing',True)
    job.set_editor_property('filename',str(source))
    job.set_editor_property('destination_path',field+'/'+key)
    job.set_editor_property('automated',True)
    job.set_editor_property('save',False)
    ue.AssetToolsHelpers.get_asset_tools().import_asset_tasks([job])
    tex = lib.load_asset(field+'/'+key+'/'+source.stem)
    if not isinstance(tex,ue.Texture2D) or not job.get_objects():
        raise RuntimeError('Atlas import failed '+key)
    tex.get_editor_property('asset_import_data').scripted_add_filename(master.as_posix(),0,'')
    tex.set_editor_property('srgb',True)
    save(tex)
    return tex


def upgrade(key):
    files = sorted((root/'Assets/Environment/Work'/key/'V02/Export').glob('*.glb'))
    if len(files)!=2:
        raise ValueError(f'Expected LOD0 and LOD1 for {key}')
    (png,near),(other,far) = map(read_glb,files)
    if png!=other or far>=near:
        raise ValueError(f'Unmatched LODs for {key}')
    target = lib.load_asset(f'{field}/{key}/SM_{key}')
    slots = list(target.get_editor_property('static_materials'))
    if len(slots)!=1 or editor.get_lod_count(target) not in (1,2):
        raise RuntimeError(f'Unexpected mesh layout for {key}')
    base = target.get_material(0)
    settings = target.get_editor_property('nanite_settings')
    ue.log(f'Alpes old {key} {target.get_num_triangles(0)} nanite {settings.enabled}')
    settings.set_editor_property('enabled',False)
    target.set_editor_property('nanite_settings',settings)
    for level,src in enumerate(files):
        lod = temporary_mesh(src,key,level)
        ue.log(f'Alpes source {key} {level} {lod.get_num_triangles(0)}')
        lod.set_material(0,base)
        if editor.set_lod_from_static_mesh(target,level,lod,0,True)!=level:
            raise RuntimeError(str(src))
        editor.set_lod_material_slot(target,0,level,0)
        reduction = editor.get_lod_reduction_settings(target,level)
        reduction.set_editor_property('percent_triangles',1.)
        reduction.set_editor_property('percent_vertices',1.)
        editor.set_lod_reduction_settings(target,level,reduction)
    target.set_editor_property('static_materials',slots)
    editor.set_lod_screen_sizes(target,[1.,.158])
    mesh_only = ue.SystemLibrary.parse_param(command,'ForestMeshOnly')
    if mesh_only:
        cached = root/'Saved/Temp/AlpesForest'/f'T_{key}_Foliage.png'
        if cached.read_bytes()!=png or not lib.does_asset_exist(f'{field}/{key}/T_{key}_Foliage'):
            raise RuntimeError('Need full import for '+key)
    else:
        tex = atlas(key,png)
    if not mesh_only and key.startswith('J'):
        mat = lib.load_asset(surface_path('/Game/RidgeRide/Maps/Alpes/Field/Traverse/M_TraverseGrass')) if key=='J01' else base
        verge(mat,tex,lib.load_asset(surface_path('/Game/RidgeRide/Maps/Alpes/Field/Traverse/T_RidgeBasin_BaseColor')),key)
    elif not mesh_only:
        canopy(base,tex,key)
        save(base)
    for i,expected in enumerate((near,far)):
        n = target.get_num_triangles(i)
        if not .98*expected<=n<=expected or editor.get_lod_material_slot(target,i,0)!=0:
            raise RuntimeError(f'Bad LOD {key} {i}: {n}/{expected}')
    save(target)
    ue.log(f'Alpes Forest saved {key} triangles {near} {far} bounds {target.get_bounding_box()}')


if __name__ == '__main__':
    command = ue.SystemLibrary.get_command_line()
    subset = [key for key in names if ue.SystemLibrary.parse_param(command,'Forest'+key)]
    for ident in subset or names:
        upgrade(ident)
    ue.log('Alpes Forest imported '+','.join(subset or names))
