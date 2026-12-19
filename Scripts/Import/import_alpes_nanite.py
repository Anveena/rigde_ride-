"""Ensure runtime-loaded field meshes have Nanite shaders before commandlet cook."""
from pathlib import Path
import unreal as ue

lib=ue.EditorAssetLibrary
graph=ue.MaterialEditingLibrary
root=Path(ue.Paths.project_dir()).resolve()
folder='/Game/RidgeRide/Environment/Field'
usage=ue.MaterialUsage.MATUSAGE_NANITE
seen=set()
for path in sorted((root/'Content/RidgeRide/Environment/Field').glob('*/SM_*.uasset')):
    key=path.parent.name
    if path.stem!='SM_'+key:
        continue
    mesh=lib.load_asset(folder+'/'+key+'/'+path.stem)
    if not mesh.get_editor_property('nanite_settings').enabled:
        continue
    for slot in mesh.get_editor_property('static_materials'):
        mat=slot.get_editor_property('material_interface')
        if not isinstance(mat,ue.Material) or mat in seen:
            continue
        seen.add(mat)
        mat.modify()
        graph.set_material_usage(mat,usage)
        graph.recompile_material(mat)
        for _ in range(3):
            if lib.save_loaded_asset(mat,only_if_is_dirty=False):
                break
        else:
            raise RuntimeError(mat.get_path_name())
        ue.log('Alpes Nanite saved '+mat.get_path_name())
ue.log('Alpes Nanite checked '+str(len(seen)))
