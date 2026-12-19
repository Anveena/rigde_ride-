"""Install background Alpine relief using the existing single-slot renderers."""
from pathlib import Path
import runpy
import unreal as ue


def replace(key):
    src = root/f'Assets/Environment/Work/{key}/V02/Export/SM_{key}.glb'
    png,count = helpers['read_glb'](src)
    asset = ue.EditorAssetLibrary.load_asset(helpers['field']+f'/{key}/SM_{key}')
    slots = list(asset.get_editor_property('static_materials'))
    if len(slots)!=1 or editor.get_lod_count(asset)!=1:
        raise RuntimeError('Expected one level for '+key)
    mesh = helpers['temporary_mesh'](src,key,0)
    mesh.set_material(0,asset.get_material(0))
    before,after = asset.get_bounding_box(),mesh.get_bounding_box()
    for point in ('min','max'):
        if (getattr(before,point)-getattr(after,point)).length()>5000.:
            raise RuntimeError('Bounds changed on '+key)
    if editor.set_lod_from_static_mesh(asset,0,mesh,0,True)!=0:
        raise RuntimeError('Mesh replacement failed '+key)
    editor.set_lod_material_slot(asset,0,0,0)
    asset.set_editor_property('static_materials',slots)
    helpers['atlas'](key,png,'Massif')
    build_rock(key,massif=True)
    helpers['save'](asset)
    ue.log(f'Alpes Massif ready {key} source {count} triangles, rendered fallback {asset.get_num_triangles(0)}')


root = Path(ue.Paths.project_dir()).resolve()
helpers = runpy.run_path(str(root/'Scripts/Import/import_alpes_forest.py'))
editor = helpers['editor']
build_rock = runpy.run_path(str(root/'Scripts/Import/import_alpes_crags.py'))['build_rock']
keys = ['K07','K08','K09']
selected = [k for k in keys if ue.SystemLibrary.parse_param(ue.SystemLibrary.get_command_line(),'Massif'+k)]
for key in selected or keys:
    replace(key)
