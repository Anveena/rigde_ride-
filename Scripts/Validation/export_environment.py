"""Export UE environment mesh metadata and external dependencies from the live registry."""
import json
from pathlib import Path
import unreal as ue

root = Path(ue.Paths.project_dir()).resolve()
folder = root / "Saved/Reports/Assets/Environment"
folder.mkdir(parents=True, exist_ok=True)
reg = ue.AssetRegistryHelpers.get_asset_registry()
reg.search_all_assets(True)
opts = ue.AssetRegistryDependencyOptions(include_soft_package_references=True, include_hard_package_references=True)
library = "/Game/RidgeRide/Environment"
catalog = {}
for entry in reg.get_assets_by_path(library, True):
    path = str(entry.package_name)
    kind = str(entry.asset_class_path.asset_name)
    deps = sorted(str(d) for d in (reg.get_dependencies(path, opts) or []) if str(d).startswith("/Game/"))
    refs = sorted(str(d) for d in (reg.get_referencers(path, opts) or []) if str(d).startswith("/Game/"))
    info = dict(kind=kind, dependencies=deps, referencers=refs)
    if kind in {"StaticMesh","Texture2D"}:
        mesh = entry.get_asset()
        source = mesh.get_editor_property("asset_import_data")
        filename = source.get_first_filename() if source else ""
        if filename:
            location = Path(ue.Paths.convert_relative_path_to_full(filename)).resolve()
            info["importSource"] = location.relative_to(root).as_posix() if location.is_relative_to(root) else location.name
            info["sourceAvailable"] = location.is_file()
    if kind == "StaticMesh":
        box = mesh.get_bounds().box_extent
        info.update(sizeCm=[round(2*x, 2) for x in (box.x, box.y, box.z)],
                    triangles=[mesh.get_num_triangles(i) for i in range(mesh.get_num_lods())],
                    slots=len(mesh.get_editor_property("static_materials")),
                    nanite=mesh.get_editor_property("nanite_settings").enabled)
    catalog[path] = info
(folder / "registry.json").write_text(json.dumps(catalog, indent=2, sort_keys=True), encoding="utf8")
print("ENVIRONMENT", len(catalog))
